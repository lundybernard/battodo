"""What a key means in a form, by the time after the key before it.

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
        raise NotImplementedError
