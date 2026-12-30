"""The marks of the keys that a form lost. This module imports no Textual.

Each time is in seconds.
"""

from collections.abc import Callable
from time import monotonic

from .keys import FormKeys


class LostKeys:
    """What the form keeps of the keys that it did not take.

    A lost key can change what the keys after it mean.

    Parameters
    ----------
    keys : FormKeys
        The keys of the form: they ask for a pause after a lost key.
    clock : Callable[[], float]
        The clock that gave each key its time.
    """

    # Whether a key that the form does not take counts as one during a `:w`.
    # A refused write leaves this mark, because the user goes on in the form.
    is_in_write = False
    # Whether the form lost a key since its last write began.
    is_any = False
    # Whether the last wait for a paint was for the rows below the help.
    _uncovers = False

    def __init__(
        self, *, keys: FormKeys, clock: Callable[[], float] = monotonic
    ) -> None:
        self._keys = keys
        self._clock = clock

    def start_write(self, *, stays: bool) -> None:
        """Count the lost keys of a new write.

        Parameters
        ----------
        stays : bool
            Whether the form stays open after the write.
        """
        self.is_in_write = stays
        self.is_any = False

    def start_question(self) -> None:
        """Count no key as one of a write: the form asks first."""
        self.is_in_write = False

    def start_paint(self, *, uncovers: bool = False) -> None:
        """Note a wait for a paint.

        The paint time of the form refuses the keys before it.

        Parameters
        ----------
        uncovers : bool
            Whether the paint shows the rows below the help. A key before it
            is no key of a write.
        """
        self._uncovers = uncovers
        self.is_in_write = self.is_in_write and not uncovers

    def note_unseen(self, time: float) -> None:
        """Lose a key that came before the user saw the form.

        Parameters
        ----------
        time : float
            The time of the key.
        """
        if self.is_in_write or self._uncovers:
            self._keys.note_missed(time)

    def note_written(self, time: float, *, counts: bool) -> None:
        """Lose a key that came during a write.

        Parameters
        ----------
        time : float
            The time of the key.
        counts : bool
            Whether the user meant the key for the form.
        """
        if self.is_in_write:
            self._keys.note_missed(time)
        self.is_any = self.is_any or counts

    def start_pause(self) -> None:
        """Lose the last keys, and ask for a pause from this moment on."""
        self.is_any = True
        self._keys.note_missed(self._clock())
