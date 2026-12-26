"""What a key means in a form, and on the page of a task, by its time.

This module imports no Textual. Each time is in seconds.
"""

from enum import Enum, auto
from math import inf

# A key that the user holds comes again within this time. The first repeat is
# the late one: a common delay is 0.66 seconds.
REPEAT = 1.0
# A terminal that does not mark a paste sends it as keys, and each of them
# comes within this time after the one before it.
_BURST = 0.05
# The keys whose repeats do nothing.
_ONCE = ('enter', 'escape')
# The name that Textual gives a line feed.
_LINE_FEED = 'ctrl+j'


class Role(Enum):
    """What the form does with a key."""

    # The field, or the program, takes the key.
    PASS = auto()
    # The same, and the key before was a line break of a paste.
    PASS_AFTER_BREAK = auto()
    # An Enter sends the form, but for a BREAK or a PASS_AFTER_BREAK within
    # the wait.
    SEND = auto()
    # The key is a line break of a paste.
    BREAK = auto()
    # A repeat of a held key does nothing.
    DROP = auto()


class FormKeys:
    """The keys that one form gets, in the order of their times."""

    _last_name = ''
    _last_time = -inf
    # Whether the last key was a repeat. The first repeat of a held key comes
    # late, and the later ones can come as fast as the keys of a paste.
    _repeats = False

    @property
    def wait(self) -> float:
        """How long an Enter waits for the text of a paste."""
        return _BURST

    def role(self, name: str, time: float) -> Role:
        """What the next key does.

        No user presses a key within the wait of an Enter, so every key there
        belongs to a paste.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        """
        last_name, pause = self._last_name, time - self._last_time
        self._last_name, self._last_time = name, time
        repeats = name == last_name and name in _ONCE and pause < REPEAT
        holds, self._repeats = repeats and self._repeats, repeats
        if holds:
            return Role.DROP
        if name == _LINE_FEED or (name == 'enter' and pause < _BURST):
            # The Enter that sends the form can follow at once: it is no
            # repeat of a line break.
            self._last_name = _LINE_FEED
            return Role.BREAK
        if repeats:
            return Role.DROP
        if name == 'enter':
            return Role.SEND
        breaks = last_name in ('enter', _LINE_FEED) and pause < _BURST
        return Role.PASS_AFTER_BREAK if breaks else Role.PASS


class Press(Enum):
    """What the page of a task does with a key."""

    # The page takes the key.
    PASS = auto()
    # The space can be a part of a text: the user must press it again.
    WAIT = auto()
    # A repeat of a held space does nothing.
    DROP = auto()


class TickKeys:
    """The guard of a tick (ADR 0044): every key of the program passes here.

    A space ticks after a key that moves the cursor, after another space, or
    after the Enter that opened the page. No other key can come within the
    2 seconds before it, and no key at all within the time of a paste.
    """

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
        raise NotImplementedError

    def note_paste(self, time: float) -> None:
        """Keep a marked paste as a key that is a text.

        Parameters
        ----------
        time : float
            The time of the paste.
        """
        raise NotImplementedError

    @property
    def press(self) -> Press:
        """What the page does with the last key."""
        raise NotImplementedError
