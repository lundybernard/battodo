"""The question and the form of the terminal UI.

This is a widget module, as `screens.py` is.
"""

from asyncio import TimerHandle, get_running_loop
from collections.abc import Callable
from itertools import accumulate
from math import inf
from time import monotonic
from typing import ClassVar, TypeVar

from rich.highlighter import Highlighter
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.events import Event, Key, Paste
from textual.geometry import Size
from textual.message import Message
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Input, Static
from textual.widgets.input import Selection

from .form_page import Field, FormChange, FormPage
from .keys import FormKeys, Role
from .models import with_notices
from .outcome import Outcome
from .page_screen import Banner, TextScroll, titled_lines
from .screens import LineScreen
from .session import Session
from .task_page import Block, Entry, QuestionPage
from .text import in_place

T = TypeVar('T')
# The keys that a form takes while its write runs.
_QUIT_KEYS = ('ctrl+c', 'ctrl+q')
# A paste stands in the row of the keys under this name.
_PASTE = 'paste'
_NO_TITLE = 'a title is needed: type one, then press enter'
_ENTER_AGAIN = 'press enter again to add the task'
_AGAIN = 'press escape again to drop what you typed'
_WAIT = 'wait a moment, then press escape again'
_REPLACED = (
    'A field shows \N{REPLACEMENT CHARACTER} for each character that a '
    'screen cannot show. The task gets the character that you typed.'
)


class FreshScreen(Screen[T]):
    """A screen that knows the keys from before it showed."""

    _shown_at = inf

    def on_mount(self) -> None:
        """Take keys from the time at which the screen stands painted."""
        self.call_after_refresh(self._take_keys)

    def _take_keys(self) -> None:
        self._shown_at = monotonic()

    def is_fresh(self, event: Event) -> bool:
        """Whether the user saw the screen before the event."""
        return event.time > self._shown_at


class QuestionScreen(FreshScreen[str]):
    """The question of a page. Its answer is the key that confirms, if any."""

    DEFAULT_CSS = """
    QuestionScreen > #keys {
        height: 1;
        padding: 0 1;
        text-style: bold;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('n,escape', 'dismiss', 'No'),
    ]

    def __init__(self, page: QuestionPage) -> None:
        super().__init__()
        self._page = page
        self._block = Block(page.heading, page.entries)
        self._keys = Static(Content(page.prompt), id='keys')
        # Textual has no public hook for the keys of one screen object.
        for key in page.keys:
            # A click on a key of the footer presses the key. A `y` there
            # could stand where the click that opened the question was, so
            # the binding has no description, and the footer leaves it out.
            self._bindings.bind(key, f"dismiss('{key}')")

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A long title scrolls."""
        with TextScroll():
            yield BlockText(self._block, id='question')
        yield self._keys
        yield Footer()

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the question takes `key`.

        A key from before the question showed answers something else, and so
        can a key that confirms, soon after another key.
        """
        return self.is_fresh(key) and not (
            hurried and key.key in self._page.keys
        )

    def refuse(self, key: Key) -> None:
        """Say how a key that the question did not take can confirm."""
        if key.key in self._page.keys:
            hint = f'Wait a moment, then press {key.key} again.'
            self._keys.update(Content(hint))


class FormScreen(FreshScreen[None]):
    """The form of `page`, for a change to what the screen `below` shows."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('escape', 'leave', 'Back'),
    ]
    # What the form says of the last key, below the notices of a write.
    _hint = ''
    # The Enter that waits for the text of a paste.
    _held: TimerHandle | None = None
    # The place where a line break of a paste waits for the text after it.
    _broken: 'tuple[FormField, Selection] | None' = None
    # Whether the last key was an Escape that asked for a second one.
    _leaving = False

    class Sent(Message):
        """The user sends the form, on `screen`."""

        def __init__(self, screen: 'FormScreen', change: FormChange) -> None:
            super().__init__()
            self.screen = screen
            self.change = change

    def __init__(
        self,
        page: FormPage,
        session: Session,
        below: LineScreen,
        note: Callable[[Key], object],
    ) -> None:
        super().__init__()
        self._page = page
        self._session = session
        self._below = below
        # The program keeps each key by this call.
        self._note = note
        self._banner = Banner()
        self._rows = [FormRow(field, self._receive) for field in page.fields]
        self._replaced = Static(Content(_REPLACED), id='replaced')
        self._replaced.display = False
        self._keys = FormKeys()

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A form that is too high scrolls."""
        yield self._banner
        with FormScroll():
            yield BlockText(self._page.target, id='target')
            yield from self._rows
            yield self._replaced
            yield BlockText(self._page.writer, id='writer')
        yield Footer()

    def on_input_changed(self) -> None:
        """Say that a field shows another character than the user typed."""
        self._replaced.display = any(
            in_place(row.text) != row.text for row in self._rows
        )

    def on_screen_resume(self) -> None:
        """Show the banner, which has no text at first."""
        self.show()

    def show(self) -> None:
        """Show what a write says, and the hint of the form."""
        self._banner.show(with_notices(self._session.notices, self._hint))

    def on_key(self, event: Key) -> None:
        """Give the focus back to a field: without it, a `q` would quit.

        The key does no more than that. After a focus report of the terminal,
        Textual gives the focus back itself, and the first key counts.
        """
        if self.focused is None and event.key not in _QUIT_KEYS:
            event.stop()
            if self.is_fresh(event):
                self.focus_next()

    def _receive(self, field: 'FormField', event: Key | Paste) -> bool:
        """Do what a key or a paste in `field` stands for.

        The answer says whether the field, or the program, goes on with a
        key. A key can still wait for the field after the form is gone.
        """
        if isinstance(event, Key):
            self._note(event)
        if not (self.is_active and self.is_fresh(event)):
            return False
        name = event.key if isinstance(event, Key) else _PASTE
        role = self._keys.role(name, event.time)
        if self._held and role in (Role.PASS_AFTER_BREAK, Role.BREAK):
            self._held.cancel()
            self._held = None
            self._broken = (field, field.selection)
            if name in _QUIT_KEYS:
                # A quit would drop a form that the user can mean to send.
                return False
        elif role is not Role.DROP and self._held:
            self._send()
        if self._session.writes:
            return name in _QUIT_KEYS
        if role is Role.DROP:
            if self._leaving:
                self._say(_WAIT)
            return False
        self._end_line(field, event, role)
        # The bindings would run after the keys that wait for the field.
        if name == 'escape':
            self.action_leave()
            return False
        self._leaving = False  # pragma: no mutate
        self._say(_ENTER_AGAIN if role is Role.BREAK else '')
        if role is Role.SEND:
            self.action_send()
            return False
        if isinstance(event, Paste):
            field.put(event.text)
        return role is not Role.BREAK

    def _end_line(
        self, field: 'FormField', event: Key | Paste, role: Role
    ) -> None:
        """Put a space for the last line break, if `event` is more text.

        A click can move the cursor away from the line break, and no space
        follows then. Every key but a tab drops the line break: the text after
        a tab of a paste still comes to the same field.
        """
        here = (field, field.selection)
        is_text = isinstance(event, Paste) or event.is_printable
        if is_text and self._broken == here:
            field.put(' ')
        if not (isinstance(event, Key) and event.key == 'tab'):
            self._broken = here if role is Role.BREAK else None

    def _say(self, hint: str) -> None:
        """Show `hint`, or none if it is empty, in place of the last one."""
        if hint != self._hint:
            self._hint = hint
            self.show()

    def action_leave(self) -> None:
        """Go back, or ask for a second Escape before a typed text goes."""
        if self._leaving or not any(row.text for row in self._rows):
            self.dismiss()
        else:
            self._leaving = True
            self._say(_AGAIN)

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen."""
        self._banner.scroll_relative(y=lines)

    def action_send(self) -> None:
        """Send the form, unless the next key shows that Enter was text."""
        # A timer of Textual can skip its only call on a busy machine.
        self._held = get_running_loop().call_later(self._keys.wait, self._send)

    def _send(self) -> None:
        """Send the form, if it has a title."""
        if self._held:
            self._held.cancel()
            self._held = None
        if self._change.has_title:
            self._mark(None)
            # The form takes no text from here on.
            self._session.begin(self._change)
            self.post_message(self.Sent(self, self._change))
        else:
            self._mark('title')
            self._say(_NO_TITLE)

    @property
    def _change(self) -> FormChange:
        """The change of the page, with the texts of the fields."""
        return self._page.change(
            {row.field.name: row.text for row in self._rows}
        )

    def _mark(self, name: str | None) -> None:
        """Mark the field with this name alone, and put the focus on it."""
        for row in self._rows:
            row.mark(refused=row.field.name == name)

    def follow(self, outcome: Outcome) -> None:
        """Point at the new task below, or mark the field of a refusal."""
        if outcome.written:
            self._below.point(outcome.task_id)
        else:
            self._mark(outcome.field)


class FormScroll(VerticalScroll, can_focus=False):
    """The part of a form that scrolls. The focus stays on the fields."""

    DEFAULT_CSS = """
    FormScroll {
        padding: 0 1;
    }
    """


class FormRow(Horizontal):
    """One field of a form, after its label."""

    DEFAULT_CSS = """
    FormRow {
        height: 1;
    }
    FormRow > Static {
        width: 13;
    }
    FormRow > FormField {
        width: 1fr;
    }
    """

    def __init__(self, field: Field, receive: 'Receive') -> None:
        super().__init__()
        self.field = field
        self._label = Static(Content(field.label))
        self._input = FormField(field.hint, receive)

    def compose(self) -> ComposeResult:
        """The widgets of the row."""
        yield self._label
        yield self._input

    @property
    def text(self) -> str:
        """The text of the field, as the user typed it."""
        return self._input.value

    def mark(self, *, refused: bool) -> None:
        """Mark a refused field and go to it, or take the mark away."""
        self._label.update(Content(f'{self.field.label}{" !" * refused}'))
        if refused:
            self._input.focus()


class FormField(Input):
    """One line of text. It gives each key to `receive` before it types."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('enter', 'screen.send', 'Add'),
        Binding('up', 'app.focus_previous', show=False),
        Binding('down', 'app.focus_next', show=False),
        Binding('ctrl+down', 'screen.scroll_banner(1)', show=False),
        Binding('ctrl+up', 'screen.scroll_banner(-1)', show=False),
    ]

    def __init__(self, hint: str, receive: 'Receive') -> None:
        super().__init__(
            placeholder=hint, highlighter=ShownText(self), compact=True
        )
        # A selected text would go at the first letter that the user types.
        self.select_on_focus = False  # pragma: no mutate
        self._receive = receive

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
        """Put `text` in a range: each new text of a field passes here."""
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


Receive = Callable[[FormField, Key | Paste], bool]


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

    DEFAULT_CSS = """
    BlockText {
        height: auto;
    }
    """

    def __init__(self, block: Block, id: str) -> None:
        super().__init__(id=id)
        self._block = block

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
    first, *later = Content(entry.text).wrap(max(width - size, 2))
    indented = (Entry(' ' * size, line.plain) for line in later)
    return [Entry(entry.mark, first.plain), *indented]
