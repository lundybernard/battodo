"""One field of a form, with its label: a widget module, as `screens.py` is."""

from collections.abc import Callable
from itertools import accumulate
from textwrap import fill as wrapped
from typing import ClassVar

from rich.highlighter import Highlighter
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal
from textual.content import Content
from textual.events import Key, Paste
from textual.geometry import Region
from textual.widgets import Input, Static

from .form_box import FormBox
from .form_page import Field
from .fresh_screen import bound
from .key_table import said
from .labels import HEADINGS
from .page_screen import keep_target
from .text import in_place


class FormRow(Horizontal):
    """One row of a form: a label, and the field after it.

    The form screen asks the row for all that it needs, and calls none of its
    widgets.
    """

    # Whether a letter of the line goes into the field: the last move of the
    # focus started an edit of this row by `edit`, and not by a click, and only
    # letters came after it.
    _is_started = False

    def __init__(
        self, field: Field, receive: Callable[['FormRow', Key | Paste], bool]
    ) -> None:
        super().__init__()
        self.field = field
        label = ChoiceLabel if field.choices else LineLabel
        self._label = label(field.label, self._takes_on_line)
        self._input: FormBox | FormField | FormChoice
        if field.choices:
            self._input = FormChoice(field)
        else:
            kind = FormBox if field.has_lines else FormField
            self._input = kind(field, self.takes)
        self._receive = receive

    def compose(self) -> ComposeResult:
        """The widgets of the row."""
        yield self._label
        yield self._input

    def takes(self, event: Key | Paste) -> bool:
        """Give a key or a paste of this row to the form.

        The answer says whether a key goes on. The row stops a key that does
        not.
        """
        goes_on = self._receive(self, event)
        if isinstance(event, Key) and not goes_on:
            event.stop()
            event.prevent_default()
        return goes_on

    def _takes_on_line(self, event: Key | Paste) -> None:
        """Give a key or a paste of the line to the form, as `takes` does.

        The form lets a letter of a line go on only while the row is edited. A
        line types nothing, so the row puts the letter in the field, if a key
        of the line started that edit.
        """
        goes_on = self.takes(event) and self._is_started
        if not (goes_on and isinstance(event, Key)):
            return
        if event.is_printable:
            self.put(event.character or '')
            event.stop()
            event.prevent_default()
        else:
            # The program does this key after the letters that wait here, and
            # it can move the cursor or the focus. So the row types none of
            # them.
            self._is_started = False

    @property
    def text(self) -> str:
        """The text of the field, as the user typed it."""
        return self._input.raw_text

    @property
    def is_changed(self) -> bool:
        """Whether the user would lose a text of this row with the form."""
        return self.field.is_changed(self.text)

    @property
    def not_saved(self) -> str:
        """What the form says of a changed field that a key leaves."""
        return HEADINGS['field_not_saved'].format(
            label=self.field.label, save=said('{save}')
        )

    @property
    def is_reduced(self) -> bool:
        """Whether a save changes the lines or the spaces of the text."""
        return self.field.reduces(self.text)

    @property
    def is_replaced(self) -> bool:
        """Whether the field shows another character than the user typed."""
        return self._input.is_replaced

    @property
    def has_lines(self) -> bool:
        """Whether an Enter starts a line in the field."""
        return self.field.has_lines

    @property
    def has_choices(self) -> bool:
        """Whether the row has a choice in place of a field to edit."""
        return bool(self.field.choices)

    @property
    def field_bindings(self) -> list[str | None]:
        """The id of each binding of the field. A choice has none."""
        return [
            each.id
            for each in self._input.BINDINGS
                if isinstance(each, Binding)
        ]  # fmt: skip

    @property
    def selection(self) -> object:
        """The place of the cursor, and of the other end of what is selected."""
        return self._input.selection

    @property
    def selected_text(self) -> str:
        """What a copy takes, while the focus is in the row."""
        return self._input.selected_text if self.is_edited else ''

    @property
    def is_edited(self) -> bool:
        """Whether the focus is in the field, and not on the label."""
        return self.screen.focused is self._input

    @property
    def takes_letters(self) -> bool:
        """Whether a letter that came to a line belongs in this field.

        A key, and not a click, started the edit, and no line lost a key after
        that.
        """
        return self._is_started

    def refuse_letters(self) -> None:
        """Take no more letters of a line: a key before them did nothing."""
        self._is_started = False

    # `focus` of a widget waits in a queue, and a key could come before it.
    def edit(self) -> None:
        """Put the focus in the field. A choice never takes it."""
        if not self.has_choices:
            self.screen.set_focus(self._input)
            self._is_started = True

    def note_focus(self) -> None:
        """Forget how the last edit started: the focus moved."""
        self._is_started = False

    def choose(self, count: int) -> None:
        """Move the choice by `count` places."""
        self.fill(self.field.chosen(self.text, count))

    def rest(self) -> None:
        """Put the focus on the label."""
        self.screen.set_focus(self._label)

    def put(self, text: str) -> None:
        """Put `text` at the cursor, in place of what is selected."""
        self._input.put(text)

    def show(self, field: Field) -> None:
        """Show the text of the next send."""
        self.field = field
        self.fill(field.text)

    def show_written(self) -> None:
        """Show the text as its list keeps it.

        `show` leaves the blank lines and the indents of a description.
        """
        if self.text != self.field.text:
            self._input.restore(self.field.text)

    def fill(self, text: str) -> None:
        """Put a raw text in the field. The same text moves no cursor."""
        self._input.fill(text)

    def restore(self, text: str) -> None:
        """Put a raw text back in the field, and show and focus the label."""
        self._input.restore(text)
        self.rest()
        # Textual scrolls to no widget that has the focus already.
        self.screen.scroll_to_widget(self._label, animate=False)

    def forget(self) -> None:
        """Drop each edit that the field keeps for an undo of its own."""
        self._input.forget()

    def mark(self, *, refused: bool) -> None:
        """Mark a refused field and go to its line, or take the mark away."""
        self._label.update(Content(f'{self.field.label}{" !" * refused}'))
        if refused:
            self.rest()


# The bindings of every line. No press runs these: the bottom row reads them,
# and a test finds a key with two actions by them.
_MOVES: list[BindingType] = [
    bound('down', 'screen.next_field'),
    bound('up', 'screen.previous_field'),
    bound('first', 'screen.first_line'),
    bound('last', 'screen.last_line'),
    bound('leave_unchanged', 'screen.leave_unchanged'),
    bound('undo', 'screen.undo'),
    bound('redo', 'screen.redo'),
    # Not on the form itself: in a field, this key is a letter of the text.
    bound('help', 'screen.help'),
]


class LineLabel(Static, can_focus=True):
    """The label of a field. With the focus, it is the line of the keys.

    It gives each key and each paste to `receive`.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('edit_line', 'screen.edit_line'),
        bound('save', 'screen.send'),
        bound('leave', 'screen.leave'),
        bound('edit_line_key', 'screen.edit_line'),
        *_MOVES,
    ]

    def __init__(
        self, label: str, receive: Callable[[Key | Paste], object]
    ) -> None:
        super().__init__(Content(label))
        self._receive = receive

    def on_key(self, event: Key) -> None:
        """Give the key to the form."""
        self._receive(event)

    def on_paste(self, event: Paste) -> None:
        """Give the paste to the form."""
        self._receive(event)


class ChoiceLabel(LineLabel, inherit_bindings=False):
    """The label of a choice: its line has no field to edit."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('next_choice', 'screen.next_choice'),
        bound('previous_choice', 'screen.previous_choice'),
        bound('save', 'screen.send'),
        bound('leave', 'screen.leave'),
        *_MOVES,
    ]


class FormChoice(Static):
    """The choices of a line, with a mark at the chosen one.

    It never has the focus: the line takes the keys.
    """

    is_replaced = False
    selection = None
    selected_text = ''

    def __init__(self, field: Field) -> None:
        super().__init__()
        self._choices = field.choices
        self.fill(field.text)

    def fill(self, text: str) -> None:
        """Mark the choice with this text."""
        self.raw_text = text
        self._draw()

    def _draw(self) -> None:
        """Show the choices, as many on each line as it has room for."""
        self.update(Content(self._wrapped_words))

    @property
    def _wrapped_words(self) -> str:
        """The choices, with no line break between a mark and its word.

        The wrap of Textual can break a line there.
        """
        return wrapped(
            self._joined_words, self._room, break_long_words=False
        ).replace('\N{NO-BREAK SPACE}', ' ')

    @property
    def _joined_words(self) -> str:
        """The choices on one line."""
        return '  '.join(self._words)

    @property
    def _room(self) -> int:
        """The width of a line. The first layout gives the real one."""
        return self.size.width or len(self._joined_words)

    @property
    def _words(self) -> list[str]:
        """The word of each choice, after its mark.

        `textwrap` breaks no line at a no-break space.
        """
        return [
            f'({"x" if text == self.raw_text else " "}) {word}'.replace(
                ' ', '\N{NO-BREAK SPACE}'
            )
            for text, word in self._choices
        ]

    def on_resize(self) -> None:
        """Show the choices in the new width."""
        self._draw()

    def restore(self, text: str) -> None:
        """Mark the choice of before an edit, or of after it."""
        self.fill(text)

    def forget(self) -> None:
        """Do nothing: a choice has no undo of its own."""

    def put(self, text: str) -> None:
        """Do nothing: a choice takes no text."""


class FormField(Input):
    """One line of text. It gives each key to `receive` before it types."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('end_line', 'screen.end_after_wait'),
        bound('save', 'screen.send'),
        bound('end_edit', 'screen.end_edit'),
        Binding('up', 'screen.previous_field'),
        Binding('down', 'screen.next_field'),
    ]

    def __init__(
        self, field: Field, receive: Callable[[Key | Paste], bool]
    ) -> None:
        super().__init__(
            value=field.text,
            placeholder=field.hint,
            highlighter=ShownText(self),
            compact=True,
        )
        # A selected text would go at the first letter that the user types.
        self.select_on_focus = False  # pragma: no mutate
        self._receive = receive

    @property
    def raw_text(self) -> str:
        """The text as the user typed it."""
        return self.value

    @property
    def is_replaced(self) -> bool:
        """Whether the field shows another character than the text holds."""
        return in_place(self.value) != self.value

    def fill(self, text: str) -> None:
        """Put a raw text in the field."""
        self.value = text

    def restore(self, text: str) -> None:
        """Put a raw text back in the field, with the cursor at its end."""
        self.value = text
        self.cursor_position = len(text)

    def forget(self) -> None:
        """Do nothing: a field of one line has no undo of its own."""

    def on_key(self, event: Key) -> None:
        """Give the key to the form before the field types it."""
        self._receive(event)

    def on_paste(self, event: Paste) -> None:
        """Give a paste to the form: the base would take its first line."""
        event.prevent_default()
        self._receive(event)

    def put(self, text: str) -> None:
        """Put `text` at the cursor, in place of what is selected."""
        self.replace(text, *self.selection)

    def replace(self, text: str, start: int, end: int) -> None:
        """Put `text` in a range: what the user types or pastes passes here."""
        super().replace(' '.join(text.splitlines()), start, end)

    @property
    def selected_text(self) -> str:
        """What a copy or a cut takes: the text that the field shows."""
        start, end = sorted(self.selection)
        return in_place(self.value)[start:end]

    # Workaround for a fault of Textual:
    # Textual shows the cursor after a move, but not after a new size of the
    # field, nor when the first text of the field moves the cursor, nor when
    # the field gets the focus.
    # Each guard test in `PlainFieldTests` names what goes when it fails.
    # `on_resize` and `watch_selection` also place the cursor of the terminal,
    # so they stay until `test_terminal_cursor` fails too. `_show_cursor` and
    # `_cursor_cell` go with the last one.
    def on_resize(self) -> None:
        """Show the cursor after each new size, the first one too."""
        self._show_cursor()

    def _show_cursor(self) -> None:
        """Scroll no further than the cursor, in the field with the focus."""
        if self.has_focus:
            self.scroll_to_region(self._cursor_cell, force=True, animate=False)
            # Textual places the cursor of the terminal before a scroll.
            self.app.cursor_position = self.cursor_screen_offset

    @property
    def _cursor_cell(self) -> Region:
        """The place of the cursor in the text."""
        cells = self._position_to_cell(self.cursor_position)
        return Region(cells, 0, width=1, height=1)

    def watch_selection(self) -> None:
        """Show the cursor, which has moved."""
        self._show_cursor()

    def on_focus(self) -> None:
        """Show the cursor, once a click has put it in its new place."""
        self.call_after_refresh(self._show_cursor)

    def watch_scroll_x(self, old_value: float, new_value: float) -> None:
        """Keep the target of the scroll with the view."""
        super().watch_scroll_x(old_value, new_value)
        keep_target(self)

    # Textual has no public hook for this: a click and a drag of the mouse
    # each call this method.
    def _cell_offset_to_index(self, offset: int) -> int:
        """The position under a click: the base measures the typed text."""
        shown = in_place(self.value)
        ends = accumulate(Content(each).cell_length for each in shown)
        for position, end in enumerate(ends):
            if offset + self.scroll_offset.x < end:
                return position
        return len(self.value)

    # Textual has no public hook for this: the place of the cursor and the
    # scroll of the field both come from this method.
    def _position_to_cell(self, position: int) -> int:
        """The cells before a position: the base counts the typed text."""
        return Content(in_place(self.value)[:position]).cell_length


class ShownText(Highlighter):
    """The filter for the text that `field` draws."""

    def __init__(self, field: Input) -> None:
        self._field = field

    def highlight(self, text: Text) -> None:
        """Put the filtered text in `text`.

        Rich drops some control characters, so `text` can miss them.
        """
        text.plain = in_place(self._field.value)
