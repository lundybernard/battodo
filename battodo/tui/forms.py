"""The question and the form of the terminal UI.

This is a widget module, as `screens.py` is.
"""

from collections.abc import Callable
from math import inf
from time import monotonic
from typing import ClassVar, TypeVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.events import Event, Key
from textual.geometry import Size
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Input, Static

from .form_page import FIELDS, Field, FormPage
from .screens import TextScroll, titled_lines
from .task_page import Block, Entry, QuestionPage

T = TypeVar('T')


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


class QuestionScreen(FreshScreen[bool]):
    """The question before a close. Only `y` answers it with True."""

    DEFAULT_CSS = """
    QuestionScreen > #keys {
        height: 1;
        padding: 0 1;
        text-style: bold;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        # A click on a key of the footer presses the key. A `y` there could
        # stand where the click that opened the question was.
        Binding('y', 'dismiss(True)', 'Yes', show=False),
        Binding('n,escape', 'dismiss(False)', 'No'),
    ]

    def __init__(self, page: QuestionPage) -> None:
        super().__init__()
        self._block = Block(page.heading, page.entries)
        self._keys = Static('Press y to confirm, or n to go back.', id='keys')

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A long title scrolls."""
        with TextScroll():
            yield BlockText(self._block, id='question')
        yield self._keys
        yield Footer()

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the question takes `key`.

        A key from before the question showed answers something else, and so
        can a `y` that soon follows another key.
        """
        return self.is_fresh(key) and not (hurried and key.key == 'y')

    def refuse(self, key: Key) -> None:
        """Say how a `y` that the question did not take can confirm."""
        if key.key == 'y':
            self._keys.update('Wait a moment, then press y again.')


class FormScreen(FreshScreen[None]):
    """The form for a new task: what it is about, and its text fields."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('escape', 'dismiss', 'Back'),
    ]

    def __init__(self, page: FormPage) -> None:
        super().__init__()
        self._page = page
        self._rows = [FormRow(field, self.is_fresh) for field in FIELDS]

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A form that is too high scrolls."""
        with FormScroll():
            yield BlockText(self._page.target, id='target')
            yield from self._rows
            yield BlockText(self._page.writer, id='writer')
        yield Footer()

    def on_key(self, event: Key) -> None:
        """Give the focus back to a field: without it, a `q` would quit."""
        if self.focused is None:
            event.stop()
            if self.is_fresh(event):
                self.focus_next()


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

    def __init__(self, field: Field, takes: Callable[[Event], bool]) -> None:
        super().__init__()
        self._label = Static(Content(field.label))
        self._field = FormField(field.hint, takes)

    def compose(self) -> ComposeResult:
        """The widgets of the row."""
        yield self._label
        yield self._field


class FormField(Input):
    """One line of text. It asks `takes` about each event before it types."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('up', 'app.focus_previous', show=False),
        Binding('down', 'app.focus_next', show=False),
    ]

    def __init__(self, hint: str, takes: Callable[[Event], bool]) -> None:
        super().__init__(placeholder=hint, compact=True)
        # A selected text would go at the first letter that the user types.
        self.select_on_focus = False  # pragma: no mutate
        self._takes = takes

    def on_key(self, event: Key) -> None:
        """Drop a key that the form does not take."""
        if not self._takes(event):
            event.stop()
            event.prevent_default()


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
