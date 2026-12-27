"""What a key means in a form, and on the page of a task, by its time.

This module imports no Textual. Each time is in seconds.
"""

from dataclasses import dataclass
from enum import Enum, auto
from math import inf

from .key_table import names

# A key that the user holds comes again within this time. The first repeat is
# the late one: a common delay is 0.66 seconds. `FormKeys.ask` gives the user
# the same time to read.
REPEAT = 1.0
# A terminal that does not mark a paste sends it as keys, and each of them
# comes within this time after the one before it.
_BURST = 0.05
# The actions that send a form.
_SAVE = ('save_line', 'save')
# The actions whose keys do nothing on a repeat.
_ONCE = (*_SAVE, 'leave')
# The name that Textual gives a line feed.
_LINE_FEED = 'ctrl+j'
# The actions that can come right before a tick: those that move the cursor,
# and the tick itself.
_BEFORE_TICK = ('down', 'up', 'first', 'last', 'tick')
# No tick comes within this time after any other key, and no edit form.
_TEXT_PAUSE = 2.0


class Role(Enum):
    """What the form does with a key."""

    # The field, or the program, takes the key.
    PASS = auto()
    # The same, and the key before was a line break of a paste.
    PASS_AFTER_BREAK = auto()
    # A key that saves sends the form, but for a BREAK or a PASS_AFTER_BREAK
    # within the wait.
    SEND = auto()
    # The key is a line break of a paste, or a key that saves and can be a
    # part of one.
    BREAK = auto()
    # A repeat of a held key does nothing, and so does a key that would send
    # the form too soon after `ask`.
    DROP = auto()
    # The key starts a line in a field with several lines.
    LINE = auto()


class FormKeys:
    """The keys that one form gets, in the order of their times."""

    _last_name = ''
    _last_time = -inf
    # Whether the last key was a repeat. The first repeat of a held key comes
    # late, and the later ones can come as fast as the keys of a paste.
    _repeats = False
    # No key sends the form before this time.
    _send_from = -inf

    @property
    def wait(self) -> float:
        """How long a save waits for the text of a paste."""
        return _BURST

    def role(
        self,
        name: str,
        time: float,
        *,
        lines: bool = False,
        once: bool = False,
    ) -> Role:
        """What the next key does.

        No user presses a key within the wait of a save, so every key there
        belongs to a paste.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        lines : bool
            Whether the field of the key holds several lines.
        once : bool
            Whether a repeat of this key does nothing, as for each key that
            saves or goes back.
        """
        last_name, pause = self._last_name, time - self._last_time
        self._last_name, self._last_time = name, time
        if lines and name in ('enter', _LINE_FEED):
            return Role.LINE
        saves, once = name in names(*_SAVE), once or name in names(*_ONCE)
        repeats = name == last_name and once and pause < REPEAT
        holds, self._repeats = repeats and self._repeats, repeats
        if holds:
            return Role.DROP
        if name == _LINE_FEED or (saves and pause < _BURST):
            # The Enter that sends the form can follow at once: it is no
            # repeat of a line break.
            self._last_name = _LINE_FEED
            return Role.BREAK
        if repeats or (saves and time < self._send_from):
            return Role.DROP
        if saves:
            return Role.SEND
        breaks = last_name in (*names(*_SAVE), _LINE_FEED) and pause < _BURST
        return Role.PASS_AFTER_BREAK if breaks else Role.PASS

    def ask(self, time: float) -> None:
        """Give the user the time to read what another save does.

        Parameters
        ----------
        time : float
            The time at which the form shows it.
        """
        self._send_from = time + REPEAT


class Press(Enum):
    """What the page of a task does with a key."""

    # The page takes the key.
    PASS = auto()
    # The key that ticks can be a part of a text: the user must press it again.
    WAIT = auto()
    # A repeat of a held key that ticks does nothing.
    DROP = auto()


class TickKeys:
    """The guard of a tick (ADR 0044): every key of the program passes here.

    A key ticks after a key that moves the cursor, after another tick, or after
    the Enter that opened the page. No other key can come within the 2 seconds
    before it, and no key at all within the time of a paste.
    """

    # When the last key that can be a part of a text came.
    _text_time = -inf
    # The key before the last one.
    _before: '_Noted'

    def __init__(self) -> None:
        self._last = _Noted()

    def note(
        self, name: str, time: float, page: object, *, typed: bool
    ) -> None:
        """Keep a key as the last one.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        page : object
            The screen that gets the key. An Enter opened a page if the next
            key goes to another screen.
        typed : bool
            Whether the key comes from the keyboard. A click on the footer
            sends a key too.
        """
        self._before = self._last
        self._last = _Noted(name, time, page, typed)
        if not (self._opens or self._before.name in names(*_BEFORE_TICK)):
            self._text_time = self._before.time

    def note_text(self, time: float) -> None:
        """Keep what is a text for sure, such as a marked paste.

        Parameters
        ----------
        time : float
            The time of the text.
        """
        self._last = _Noted(time=time)

    @property
    def _opens(self) -> bool:
        """Whether the key before the last one is an Enter that opened."""
        return self._before.name == 'enter' and self._turns

    @property
    def _turns(self) -> bool:
        """Whether the last two keys go to two screens."""
        return self._before.page is not self._last.page

    @property
    def press(self) -> Press:
        """What the page does with the last key."""
        if self._last.name not in names('tick'):
            return Press.PASS
        if not self._last.typed:
            return Press.WAIT
        if self._repeats:
            return Press.DROP
        return Press.PASS if self._follows and self._pauses else Press.WAIT

    @property
    def _repeats(self) -> bool:
        """Whether the last key comes from a key that the user holds."""
        return self._before.name == self._last.name and self._gap < REPEAT

    @property
    def _gap(self) -> float:
        """The time between the last two keys."""
        return self._last.time - self._before.time

    @property
    def _follows(self) -> bool:
        """Whether the key before allows a tick."""
        moves = self._before.name in names(*_BEFORE_TICK)
        return self._opens or (moves and not self._turns)

    @property
    def follows_text(self) -> bool:
        """Whether the last key comes within 2 seconds after a text."""
        return self._last.time - self._text_time < _TEXT_PAUSE

    @property
    def _pauses(self) -> bool:
        """Whether the last key can be no part of a paste, and of no text."""
        return self._gap >= _BURST and not self.follows_text


@dataclass(frozen=True)
class _Noted:
    """One key that `TickKeys` keeps, by the parameters of `note`.

    The defaults stand for no key, and an empty name for a text.
    """

    name: str = ''
    time: float = -inf
    page: object = None
    typed: bool = True
