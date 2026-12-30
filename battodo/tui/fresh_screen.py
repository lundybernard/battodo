"""What every screen has: a widget module, as `screens.py` is."""

from math import inf
from time import monotonic
from typing import ClassVar, TypeVar

from textual.binding import Binding
from textual.content import Content
from textual.events import Event
from textual.screen import Screen
from textual.widgets import Static

from .key_table import BOTTOM_ROWS, TABLE

T = TypeVar('T')


def bound(row: str, action: str) -> Binding:
    """The binding of `action` to the keys of a row of the key table.

    The name of the row is the id of the binding. A row without a key that can
    change gives its fixed keys.
    """
    act = TABLE[row]
    keys = ','.join(act.keys or act.fixed)
    return Binding(keys, action, act.label, id=row)


def wait_hint(key: str, pause: str = '1 second') -> str:
    """What a screen says of a key that came too soon.

    The refused key is the last one, so the whole `pause` counts from it.
    """
    return f'Wait {pause} without a key, then press {key} again.'


class FreshScreen(Screen[T]):
    """A screen that knows the keys from before it showed."""

    # The name of the screen: a row of `BOTTOM_ROWS`, and a heading in
    # `help_page.py` for a page that has a help.
    kind: ClassVar[str]

    def __init__(self) -> None:
        super().__init__()
        self._painted = PaintTime()
        self._message_row = MessageRow()

    @property
    def bottom_row(self) -> tuple[str, ...]:
        """The actions that the bottom row can show, from left to right."""
        return BOTTOM_ROWS[self.kind]

    def on_mount(self) -> None:
        """Take keys from the time at which the screen stands painted."""
        self.call_after_refresh(self._take_keys)

    def _take_keys(self) -> None:
        self._painted.start()

    # A form sets the paint time, and reads it, by this name.
    @property
    def _shown_at(self) -> float:
        return self._painted.time

    @_shown_at.setter
    def _shown_at(self, time: float) -> None:
        self._painted.time = time

    def is_fresh(self, event: Event, after: float = 0.0) -> bool:
        """Whether the user saw the screen `after` seconds before the event."""
        return self._painted.is_before(event.time, after)

    def accept(self) -> None:
        """Start the count of the refused keys again."""
        self._message_row.restart_count()

    def _counted(self, hint: str) -> str:
        """The line of one more refused key."""
        return self._message_row.counted(hint)


class PaintTime:
    """When a page stood painted: the user saw nothing of it before."""

    # No key comes after infinity: the page is not painted yet.
    time = inf

    def start(self) -> None:
        """Take this moment as the time of the paint."""
        self.time = monotonic()

    def is_before(self, time: float, after: float) -> bool:
        """Whether the paint came more than `after` seconds before `time`."""
        return time > self.time + after


class MessageRow(Static):
    """The last row of a screen, for one line of the program about a key.

    The row is there without a line too, so no line moves the content.
    """

    # What the row shows, or '' for nothing.
    line = ''
    # How many keys in a row came too soon.
    _refusals = 0

    def __init__(self) -> None:
        super().__init__(id='message')

    def restart_count(self) -> None:
        """Start the count of the refused keys again, and keep the line."""
        self._refusals = 0

    def counted(self, hint: str) -> str:
        """The line of one more refused key, with the count from the second."""
        self._refusals += 1
        if self._refusals == 1:
            return hint
        return f'{hint} {self._refusals} keys refused.'

    def say(self, line: str) -> None:
        """Show `line` in place of the last one."""
        self.line = line
        self.update(Content(line), layout=False)

    def clear(self) -> None:
        """Take the line away."""
        self.say('')
