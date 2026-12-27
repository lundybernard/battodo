"""The form of the terminal UI: a widget module, as `screens.py` is."""

from asyncio import TimerHandle, get_running_loop
from collections.abc import Callable
from itertools import accumulate
from math import inf
from typing import Any, ClassVar

from rich.highlighter import Highlighter
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.events import Key, Paste
from textual.geometry import Size
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Footer, Input, Static

from .form_box import FormBox
from .form_page import Field, FormPage
from .key_table import names, said, shown_key
from .keys import FormKeys, Role
from .models import with_notices
from .outcome import Outcome
from .page_screen import (
    Banner,
    FreshScreen,
    PageScreen,
    bound,
    titled_lines,
)
from .session import Session
from .task_page import Block, Entry
from .text import in_place

# The role of a key shows that the save before it was a part of a paste.
_TEXT_ROLES = (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE)
# A paste stands in the row of the keys under this name.
_PASTE = 'paste'
_AGAIN = 'press {leave} again to drop what you typed'
# These two name the key that the user pressed.
_QUIT_AGAIN = 'a change is not saved: press {key} again to quit without it'
_WAIT = 'wait a moment, then press {key} again'
_REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class FormScreen(FreshScreen[None]):
    """The form of `page`, for a change to what the screen `below` shows."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('leave', 'leave'),
        bound('form_banner_down', 'scroll_banner(1)', show=False),
        bound('form_banner_up', 'scroll_banner(-1)', show=False),
    ]
    # What the form says of the last key, below the notices of a write.
    _hint = ''
    # The save that waits for the text of a paste.
    _held: TimerHandle | None = None
    # Whether the last key can be a line break: a key of `save` is none.
    _ends = False
    # The place where a line break of a paste waits for the text after it.
    _broken: 'tuple[_AnyField, object] | None' = None
    # Whether the last key asked to go back or to quit, and needs a second one.
    _leaving = False
    # The last key that came through a field. A key can come to the form alone,
    # also while a field has the focus: the key before it can give the focus.
    _received: Key | None = None

    class Sent(Message):
        """The user sends the form on `screen`: `work` writes its change."""

        def __init__(
            self, screen: 'FormScreen', work: Callable[[], Outcome]
        ) -> None:
            super().__init__()
            self.screen = screen
            self.work = work

    def __init__(
        self,
        page: FormPage[Any],
        session: Session,
        below: PageScreen,
        note: Callable[[Key], object],
    ) -> None:
        super().__init__()
        self._page = page
        self._session = session
        self._below = below
        # The program keeps each key by this call.
        self._note = note
        self._banner = Banner()
        self._target = BlockText(page.target, id='target')
        self._rows = [FormRow(field, self._receive) for field in page.fields]
        self._replaced = Static(Content(page.replaced), id='replaced')
        self._replaced.display = False
        self._reduced = Static(Content(_REDUCED), id='reduced')
        self._reduced.display = False
        self._keys = FormKeys()

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A form that is too high scrolls."""
        yield self._banner
        with FormScroll():
            yield self._target
            yield from self._rows
            yield self._replaced
            yield BlockText(self._page.writer, id='writer')
        # A save leaves out what this line names, so it never scrolls away.
        yield self._reduced
        yield Footer()

    def on_input_changed(self) -> None:
        """Say how a field, or its list, differs from what the user typed."""
        self._replaced.display = any(row.is_replaced for row in self._rows)
        self._reduced.display = any(
            row.field.reduces(row.text) for row in self._rows
        )

    def on_screen_resume(self) -> None:
        """Show the banner, which has no text at first."""
        self.show()

    def show(self) -> None:
        """Show what a write says, and the hint of the form."""
        self._banner.show(with_notices(self._session.notices, self._hint))

    def on_key(self, event: Key) -> None:
        """Give the focus back to a field: without it, a letter could quit.

        The key only does that, and takes the question back. After a focus
        report of the terminal, Textual gives the focus back itself, and the
        first key counts. A key that quits does the same as in a field.
        """
        if event is self._received:
            return
        if _quits(event):
            if not self._rows[0].takes(event):
                event.stop()
        elif self.focused is None:
            event.stop()
            if self.is_fresh(event):
                self._take_back()
                self.focus_next()

    def on_text_area_changed(self) -> None:
        """Say the same of a field with several lines."""
        self.on_input_changed()

    def _receive(self, field: '_AnyField', event: Key | Paste) -> bool:
        """Do what a key or a paste in `field` stands for.

        The answer says whether the field, or the program, goes on with a
        key. A key can still wait for the field after the form is gone.
        """
        if isinstance(event, Key):
            self._received = event
            self._note(event)
        if not (self.is_active and self.is_fresh(event)):
            return False
        name = event.key if isinstance(event, Key) else _PASTE
        pressed = shown_key(name)
        copied = _quits(event) and self._copy(name, field)
        quits = _quits(event) and not copied
        if not (quits or name in names('leave')):
            self._take_back()
        role = self._keys.role(
            name,
            event.time,
            lines=field.has_lines,
            once=quits and self._leaving,
        )
        if self._held and role in _TEXT_ROLES:
            self._held.cancel()
            self._held = None
            self._broken = (field, field.selection) if self._ends else None
        elif role is not Role.DROP and self._held:
            self._send()
        if self._session.writes:
            return quits
        if role is Role.DROP:
            if self._leaving:
                self._say(_WAIT.format(key=pressed))
            return False
        self._ends = name not in names('save')
        self._end_line(field, event, role)
        # The bindings would run after the keys that wait for the field.
        if name in names('leave'):
            self.action_leave()
            return False
        if quits:
            return self._gives_up(_QUIT_AGAIN.format(key=pressed))
        key = said('{save}' if field.has_lines else '{save_line}')
        self._say(self._page.save_again(key) if role is Role.BREAK else '')
        if role is Role.SEND:
            self.action_send()
            return False
        if isinstance(event, Paste):
            field.put(event.text)
        if role is Role.LINE:
            field.put('\n')
        return not copied and role not in (Role.BREAK, Role.LINE)

    def _copy(self, name: str, field: '_AnyField') -> bool:
        """Copy the selected text, if the key `name` does so before it quits.

        The binding would run after the keys that wait for the field. One of
        them can end the selection, and the key would then quit.
        """
        if self.active_bindings[name].binding.action == 'quit':
            return False
        selected = field.selected_text if field is self.focused else ''
        text = selected or self.get_selected_text()
        if text is None:
            return False
        self.app.copy_to_clipboard(text)
        return True

    def _end_line(
        self, field: '_AnyField', event: Key | Paste, role: Role
    ) -> None:
        """Put a space for the last line break, if `event` is more text.

        A click can move the cursor away from the line break, and no space
        follows then. Every key but a tab drops the line break: the text after
        a tab of a paste still comes to the same field. In a field with several
        lines, a line break never waits.
        """
        here = (field, field.selection)
        is_text = isinstance(event, Paste) or event.is_printable
        if is_text and self._broken == here and not field.has_lines:
            field.put(' ')
        if not (isinstance(event, Key) and event.key == 'tab'):
            is_break = role is Role.BREAK and self._ends
            self._broken = here if is_break else None

    def _say(self, hint: str) -> None:
        """Show `hint`, or none if it is empty, in place of the last one."""
        if hint != self._hint:
            self._hint = hint
            self.show()

    def action_leave(self) -> None:
        """Go back, or ask for a second key before a typed text goes."""
        if self._gives_up(said(_AGAIN)):
            self.dismiss()

    def _gives_up(self, hint: str) -> bool:
        """Whether a typed text can go. The first key only shows `hint`."""
        if self._leaving or not self._filled.is_touched:
            return True
        self._leaving = True
        self._say(hint)
        return False

    def _take_back(self) -> None:
        """Take the question back: the last key was no answer to it."""
        if self._leaving:
            self._leaving = False
            self._say('')

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen."""
        self._banner.scroll_relative(y=lines)

    def action_send(self) -> None:
        """Send the form, unless the next key shows that this one was text."""
        # A timer of Textual can skip its only call on a busy machine.
        self._held = get_running_loop().call_later(self._keys.wait, self._send)

    def _send(self) -> None:
        """Send the form, or say what it needs first."""
        if self._held:
            self._held.cancel()
            self._held = None
        if self._filled.lack is None:
            self._mark(None)
            # The form takes no text from here on.
            self._session.begin(self._filled.change)
            self.post_message(self.Sent(self, self._filled.write))
        else:
            self._mark(self._filled.lack.field)
            self._say(self._filled.lack.hint)

    @property
    def _filled(self) -> FormPage[Any]:
        """The page with the texts of the fields."""
        return self._page.filled(
            {row.field.name: row.text for row in self._rows}
        )

    def _mark(self, name: str | None) -> None:
        """Mark the field with this name alone, and put the focus on it."""
        for row in self._rows:
            row.mark(refused=row.field.name == name)

    def follow(self, outcome: Outcome) -> None:
        """Show the change of the next send, and mark the field of a refusal.

        The screen below follows the outcome too.
        """
        self._page = self._filled.after(outcome)
        self._target.show(self._page.target)
        for row, field in zip(self._rows, self._page.fields):
            row.field = field
            row.fill(field.text)
        self._below.follow(outcome)
        if not outcome.written:
            self._mark(outcome.field)
        if outcome.asks:
            # The user has not seen the new target yet.
            self._shown_at = inf
            self.call_after_refresh(self._ask_again)

    def _ask_again(self) -> None:
        """Take keys again, and a save only after a time to read."""
        self._take_keys()
        self._keys.ask(self._shown_at)


def _quits(event: Key | Paste) -> bool:
    """Whether `event` is a key that quits: a field types a letter."""
    return (
        isinstance(event, Key)
        and event.key in names('quit')
        and not event.is_printable
    )


class FormScroll(VerticalScroll, can_focus=False):
    """The part of a form that scrolls. The focus stays on the fields."""

    def on_resize(self) -> None:
        """Keep the cursor of a box on the screen: a note can take lines."""
        for box in self.query(FormBox):
            box.reveal_cursor()


class FormRow(Horizontal):
    """One field of a form, after its label."""

    def __init__(self, field: Field, receive: 'Receive') -> None:
        super().__init__()
        self.field = field
        self._label = Static(Content(field.label))
        kind = FormBox if field.has_lines else FormField
        self._input: _AnyField = kind(field, receive)
        self._receive = receive

    def compose(self) -> ComposeResult:
        """The widgets of the row."""
        yield self._label
        yield self._input

    @property
    def text(self) -> str:
        """The text of the field, as the user typed it."""
        return self._input.raw_text

    @property
    def is_replaced(self) -> bool:
        """Whether the field shows another character than the user typed."""
        return self._input.is_replaced

    def takes(self, key: Key) -> bool:
        """Whether a key goes on after the form gets it from this field."""
        return self._receive(self._input, key)

    def fill(self, text: str) -> None:
        """Put a raw text in the field. The same text moves no cursor."""
        self._input.fill(text)

    def mark(self, *, refused: bool) -> None:
        """Mark a refused field and go to it, or take the mark away."""
        self._label.update(Content(f'{self.field.label}{" !" * refused}'))
        if refused:
            self._input.focus()


class FormField(Input):
    """One line of text. It gives each key to `receive` before it types."""

    BINDINGS: ClassVar[list[BindingType]] = [
        # The form takes each key of `save` too.
        bound('save_line', 'screen.send'),
        Binding('up', 'app.focus_previous', show=False),
        Binding('down', 'app.focus_next', show=False),
    ]
    has_lines = False

    def __init__(self, field: Field, receive: 'Receive') -> None:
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

    def on_key(self, event: Key) -> None:
        """Drop a key that the form does not take."""
        if not self._receive(self, event):
            event.stop()
            event.prevent_default()

    def on_paste(self, event: Paste) -> None:
        """Give a paste to the form: the base would take its first line."""
        event.prevent_default()
        self._receive(self, event)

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


_AnyField = FormField | FormBox
Receive = Callable[[_AnyField, Key | Paste], bool]


class ShownText(Highlighter):
    """The filter for the text that `field` draws."""

    def __init__(self, field: Input) -> None:
        self._field = field

    def highlight(self, text: Text) -> None:
        """Put the filtered text in `text`.

        Rich drops some control characters, so `text` can miss them.
        """
        text.plain = in_place(self._field.value)


class BlockText(Widget):
    """The title of a block, and its entries.

    A long text goes on below its own start, so no part of it can read as a
    label. This needs a screen of 19 columns: on a smaller one, Textual wraps
    the lines again.
    """

    def __init__(self, block: Block, id: str) -> None:
        super().__init__(id=id)
        self._block = block

    def show(self, block: Block) -> None:
        """Show another block, which can take another count of lines."""
        self._block = block
        self.refresh(layout=True)

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """The count of the lines on a screen of this width."""
        return self._text(width).get_height({}, max(width, 1))

    def render(self) -> Content:
        """The lines at the width of the widget."""
        return self._text(self.content_size.width)

    def _text(self, width: int) -> Content:
        """The title, then each entry on lines of at most `width` cells."""
        return titled_lines(self._block.title, self._entries(width))

    def _entries(self, width: int) -> list[Entry]:
        """An entry for each line below the title."""
        return [
            line
            for entry in self._block.entries
            for line in _wrapped(entry, width)
        ]


def _wrapped(entry: Entry, width: int) -> list[Entry]:
    """An entry as one entry per line, with an indent for its later lines."""
    size = len(entry.mark)
    # A character can take two cells.
    room = max(width - size, 2)
    text = Content(entry.text)
    if entry.is_cut:
        return [Entry(entry.mark, text.truncate(room, ellipsis=True).plain)]
    first, *later = text.wrap(room)
    indented = (Entry(' ' * size, line.plain) for line in later)
    return [Entry(entry.mark, first.plain), *indented]
