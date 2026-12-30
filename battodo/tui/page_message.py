"""What a page asks of the program: a widget module, as `screens.py` is.

Textual names a handler after the class of the message and what holds it, so
no screen holds one of these, and a page of any class can post them.
"""

from collections.abc import Callable, Mapping
from typing import Any, NamedTuple, Protocol

from textual.binding import ActiveBinding
from textual.message import Message

from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .edit import Edit
from .managing import Managing
from .outcome import Outcome
from .reopening import Reopening
from .task_page import Block


class AddAsked(Message):
    """The user asks for the form of a new task, on `screen`."""

    def __init__(self, screen: 'AskingPage', addition: Addition) -> None:
        super().__init__()
        self.screen = screen
        self.addition = addition


class EditAsked(Message):
    """The user asks for the form of an edit, on `screen`."""

    def __init__(self, screen: 'AskingPage', edit: Edit) -> None:
        super().__init__()
        self.screen = screen
        self.edit = edit


class NoteAsked(Message):
    """The user asks for the form of a new note, on `screen`."""

    def __init__(self, screen: 'AskingPage', annotation: Annotation) -> None:
        super().__init__()
        self.screen = screen
        self.annotation = annotation


class ManageAsked(Message):
    """The user asks for the form that closes a task, on `screen`."""

    def __init__(self, screen: 'AskingPage', managing: Managing) -> None:
        super().__init__()
        self.screen = screen
        self.managing = managing


class LastTickAsked(Message):
    """A close needs an answer first: the tick of a last subtask."""

    def __init__(self, screen: 'AskingPage', closing: Closing) -> None:
        super().__init__()
        self.screen = screen
        self.closing = closing


class Ticked(Message):
    """The user ticks a subtask on `screen`."""

    def __init__(self, screen: 'AskingPage', closing: Closing) -> None:
        super().__init__()
        self.screen = screen
        self.closing = closing


class ReopenAsked(Message):
    """The user asks on `screen` to open a ticked subtask again."""

    def __init__(self, screen: 'AskingPage', reopening: Reopening) -> None:
        super().__init__()
        self.screen = screen
        self.reopening = reopening


class HelpAsked(Message):
    """The user asks for the keys of `screen`."""

    def __init__(self, screen: 'HelpedPage') -> None:
        super().__init__()
        self.screen = screen


class Request(NamedTuple):
    """A message that the screen posts for its pane."""

    # The class of the message.
    asked: "Callable[['AskingPage', Any], Message]"
    change: Any


class AskingPage(Protocol):
    """A screen that asks for a write, as the program reads it."""

    @property
    def is_active(self) -> bool:
        """Whether the screen is the highest one."""

    @property
    def stays(self) -> bool:
        """Whether the screen stays after its write is done."""

    def show(self) -> None:
        """Show the last read, and what the session says of a write."""

    def follow(self, outcome: Outcome) -> None:
        """Go to what a write changed."""


class PageBelow(Protocol):
    """The page below a form, as the form reads it."""

    def follow(self, outcome: Outcome) -> None:
        """Go to what a write changed."""


class CommandedPage(Protocol):
    """A page that a write closes, as the page below takes its command."""

    @property
    def typed(self) -> str:
        """The text of the command, also after the line closed."""

    def close_command(self) -> None:
        """Close the command line, and run nothing."""


class HelpedPage(Protocol):
    """A page, as the program reads it to show its help."""

    @property
    def kind(self) -> str:
        """The name of the page: a heading in `help_page.py`."""

    @property
    def command_help(self) -> Block:
        """The commands that do something on the page."""

    @property
    def is_active(self) -> bool:
        """Whether the page is the highest screen."""

    @property
    def active_bindings(self) -> Mapping[str, ActiveBinding]:
        """The binding that acts for each key."""
