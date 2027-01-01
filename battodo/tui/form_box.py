"""The field of a form for several lines: a widget module, as `forms.py` is."""

from collections.abc import Callable
from typing import Any, ClassVar

from textual.binding import BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.events import Key, Paste
from textual.geometry import Offset, Region, Size
from textual.widgets import TextArea
from textual.widgets.text_area import (
    Document,
    DocumentNavigator,
    WrappedDocument,
)

from .form_page import Field, written_lines
from .fresh_screen import bound
from .page_screen import ScrollArea, keep_target
from .text import in_place_lines

# The two widgets that hold the text of a field, for a move among them.
FIELDS = 'FormField, FormBox'


class FormScroll(ScrollArea, can_focus=False):
    """The part of a form that scrolls. The focus stays on its lines."""

    def on_resize(self) -> None:
        """Keep a box or a row in view: a note can make the form smaller."""
        for box in self.query(FormBox):
            box.reveal_cursor()
        for line in self.query('LineLabel:focus'):
            row = line.query_ancestor(Horizontal).virtual_region
            # Textual does not scroll a view that stands inside a higher row,
            # so the line of that row can stay above the view.
            shown = row.crop_size(self.scrollable_content_region.size)
            self.scroll_to_region(shown, animate=False)


class FormBox(TextArea):
    """A text of several lines. It gives each key to `receive` first."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('save', 'screen.send'),
        bound('end_edit', 'screen.end_edit'),
    ]
    document: '_ShownDocument'

    def __init__(
        self, field: Field, receive: Callable[[Key | Paste], bool]
    ) -> None:
        super().__init__(field.text, placeholder=field.hint, compact=True)
        self._receive = receive
        self._filled = field.text

    def on_mount(self) -> None:
        """Put the cursor at the end of the text, as in a field of one line.

        A text wraps by the size of the box, so this waits for the first
        layout.
        """
        self.call_after_refresh(self._go_to_end)

    def _go_to_end(self) -> None:
        """Move the cursor of the box, and leave that of the terminal.

        Textual moves both, also while another field has the focus.
        """
        place = self.app.cursor_position
        self.move_cursor(self.document.end)
        self.app.cursor_position = place

    def on_focus(self) -> None:
        """Show the cursor, after the screen has scrolled to the box.

        That scroll shows only the start of a box that is higher than the form.
        """
        self.screen.call_later(self.reveal_cursor)

    def on_text_area_selection_changed(self) -> None:
        """Show the cursor, which has moved."""
        self.reveal_cursor()

    def reveal_cursor(self) -> None:
        """Scroll to the cursor, once each widget has its new place."""
        self.call_after_refresh(self._show_cursor)

    def _show_cursor(self) -> None:
        """Scroll the box, and then the form, no further than the cursor.

        Textual scrolls the box alone, and before it has its new height. This
        call can come after another field, or the page below, has the focus.
        """
        if self.app.focused is self:
            self.scroll_cursor_visible()
            # The next call would measure from the middle of a running scroll.
            self.app.animator.force_stop_animation(self._form, 'scroll_y')
            self._form.scroll_to_region(
                self._cursor_line, animate=False, immediate=True
            )
            self.app.cursor_position = self._cursor_place

    @property
    def _form(self) -> VerticalScroll:
        """The part of the form that scrolls, with the box in it."""
        return self.query_ancestor(VerticalScroll)

    @property
    def _cursor_line(self) -> Region:
        """The line of the cursor, by its place in the form."""
        return self._row._replace(y=self._row.y + self._cursor_y, height=1)

    @property
    def _row(self) -> Region:
        """The place of the box and its label in the form."""
        return self.query_ancestor(Horizontal).virtual_region

    @property
    def _cursor_y(self) -> int:
        """The count of the lines that the box shows above the cursor."""
        return self.cursor_screen_offset.y - self.region.y

    # Workaround for a fault of Textual:
    # A box puts the terminal cursor on its own cursor, but not again when a
    # widget around the box scrolls. When the locked Textual does so, remove
    # this property and its undriven tests, its use in `_show_cursor`, and the
    # guard test.
    @property
    def _cursor_place(self) -> Offset:
        """The place of the cursor on the screen, after a scroll of the form.

        The box has its new place on the screen only at the next layout.
        """
        return Offset(
            self.cursor_screen_offset.x,
            self._cursor_line.y
            - self._form.scroll_offset.y
            + self._form.content_region.y,
        )

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        """Keep the target of the scroll with the view."""
        super().watch_scroll_y(old_value, new_value)
        keep_target(self)

    @property
    def raw_text(self) -> str:
        """The text as the user typed it, or as the task holds it.

        The box also starts a line at a character such as a form feed, which a
        list can hold inside a line.
        """
        if self.document.raw_lines == Document(self._filled).lines:
            return self._filled
        return '\n'.join(self.document.raw_lines)

    @property
    def is_replaced(self) -> bool:
        """Whether the box shows another character, or a line break for one."""
        return '\n'.join(self.document.lines) != self.raw_text

    def fill(self, text: str) -> None:
        """Put a raw text in the box, unless a save of the box gives it."""
        before = self.raw_text
        if text != before:
            self._filled = text
            if text != written_lines(before):
                self.load_text(text)

    def restore(self, text: str) -> None:
        """Put a raw text back in the box, with the cursor at its end.

        `fill` would keep a text that a save makes equal, such as a space more.
        """
        # `_filled` stays, so that `raw_text` still gives the stored text back.
        self.load_text(text)
        self._go_to_end()

    def forget(self) -> None:
        """Drop each edit that the undo of the box would take back."""
        self.history.clear()

    def _set_document(self, text: str, language: str | None) -> None:
        """Hold the text in a `_ShownDocument`: the base takes a plain one.

        The text of a box has no language.
        """
        super()._set_document(text, None)
        self.document = _ShownDocument(text)
        self.wrapped_document = WrappedDocument(self.document)
        self.navigator = DocumentNavigator(self.wrapped_document)
        self._rewrap_and_refresh_virtual_size()

    def on_key(self, event: Key) -> None:
        """Give the key to the form before the box types it."""
        if self._receive(event):
            # The user can scroll away, and press a key that moves no cursor.
            self.reveal_cursor()

    def on_paste(self, event: Paste) -> None:
        """Give a paste to the form."""
        event.prevent_default()
        self._receive(event)

    def put(self, text: str) -> None:
        """Put `text` at the cursor, in place of what is selected."""
        lines = _with_line_feeds(text)
        self.replace(lines, *self.selection, maintain_selection_offset=False)

    def action_cursor_up(self, select: bool = False) -> None:
        """Go up, and from the first line to the field above."""
        if self._is_at_top and not select:
            # The form also names a change that is not saved.
            form: Any = self.screen
            form.action_previous_field()
        else:
            super().action_cursor_up(select)

    @property
    def _is_at_top(self) -> bool:
        """Whether the cursor stands on the first line that the box draws."""
        return self.navigator.is_first_wrapped_line(self.cursor_location)

    # Workaround for a fault of Textual:
    # https://github.com/Textualize/textual/issues/6785
    # Textual gives the height of the text at its last width, so the scroll bar
    # of the form can come and go without end. Remove this override, and its
    # guard test, when the locked Textual holds the fix.
    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """Count the lines of the text in a box of `width` columns."""
        # The cursor and the scroll bar of the box take columns from the text.
        # Textual does not wrap again when the bar leaves the text no column.
        room = max(width - 1, 0)
        text_width = max(room - self.scrollbar_size_vertical, 0) or room
        return WrappedDocument(self.document, text_width).height

    # Workaround for a fault of Textual:
    # https://github.com/Textualize/textual/issues/6686
    # Textual measures the cursor before an undo or a redo puts it back, so
    # its line can be past the end of the text. Remove this override, and its
    # guard test, when the locked Textual holds the fix.
    def _recompute_cursor_offset(self) -> None:
        """Measure the cursor from a place that the text has."""
        self._cursor_offset = self.wrapped_document.location_to_offset(
            self.clamp_visitable(self.cursor_location)
        )


class _ShownDocument(Document):
    """A document that gives its lines as the box draws them.

    The box wraps and places the cursor by these lines. They hold one character
    for each character of the raw lines, so each position is the same in both.
    """

    @property
    def raw_lines(self) -> list[str]:
        """The lines as the text holds them."""
        return super().lines

    @property
    def lines(self) -> list[str]:
        """The lines as the box draws them."""
        return [in_place_lines(line) for line in self.raw_lines]

    def __getitem__(self, line_index: Any) -> Any:
        """One line, or some, as the box draws them."""
        if isinstance(line_index, slice):
            return self.lines[line_index]
        return in_place_lines(self.raw_lines[line_index])


def _with_line_feeds(text: str) -> str:
    """The text with a line feed for each line break that Python knows."""
    # Textual drops a last line break such as U+000C. The `|` keeps it.
    return '\n'.join(f'{text}|'.splitlines())[:-1]
