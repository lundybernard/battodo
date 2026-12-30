"""The keys that come during the write of a form, to act after it.

This module imports no Textual. Each time is in seconds.
"""

from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Generic, Protocol, TypeVar

# The most keys that can wait at one time.
_LIMIT = 200
# The longest time from a key to its action. A write can start behind another
# one, so the end of one write bounds nothing.
_LONGEST = 10.0


class _Timed(Protocol):
    """An event, with the time at which it came."""

    @property
    def time(self) -> float:
        """The time of the event."""


E = TypeVar('E', bound=_Timed)


class KeptKeys(Generic[E]):
    """The keys of a write, in their order, until each one acts or is lost.

    A key acts only if its meaning is sure. From the first doubt on, no key of
    the list acts.

    Parameters
    ----------
    name : Callable[[E], str]
        The call that gives the name of a key.
    apart : float
        Two keys that come closer than this can be a part of a paste.
    clock : Callable[[], float]
        The clock that gave each key its time.
    """

    # Whether a key that comes joins the list.
    is_open = False
    # Whether no key of the list acts any more.
    is_cut = False
    # Whether the focus must stay: the keys themselves can move it later.
    _is_held = False
    _place: object = None
    _last: E | None = None

    def __init__(
        self,
        name: Callable[[E], str],
        *,
        apart: float,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._name = name
        self._apart = apart
        self._clock = clock
        self._keys: list[E] = []

    def start(self, place: object) -> None:
        """Keep keys from now on, behind those that still wait.

        Parameters
        ----------
        place : object
            What has the focus.
        """
        self.is_open = self._is_held = True
        self._place = place

    @property
    def waits(self) -> bool:
        """Whether a key waits that will act."""
        return bool(self._keys) and not self.is_cut

    def add(self, key: E) -> None:
        """Keep a key behind the others, and cut the list at a limit.

        Parameters
        ----------
        key : E
            The key.
        """
        is_fast = self._follows_at_once(key)
        self._last = key
        self._keys.append(key)
        if is_fast or len(self._keys) > _LIMIT:
            self.cut()

    def _follows_at_once(self, key: E) -> bool:
        """Whether `key` and another key before it can be a paste.

        A repeat of a held key is no paste.
        """
        if self._last is None or self._name(key) == self._name(self._last):
            return False
        return key.time - self._last.time < self._apart

    def cut(self) -> None:
        """Let no key of an open list act from now on."""
        self.is_cut = self.is_open

    def note_place(self, place: object) -> None:
        """Cut the list if the focus left the place of the start.

        Parameters
        ----------
        place : object
            What has the focus, or None.
        """
        if self._is_held and (place is None or place is not self._place):
            self.cut()

    async def replay(self, act: Callable[[E], Awaitable[bool]]) -> None:
        """Do the keys one by one. A list without a key left closes.

        Parameters
        ----------
        act : Callable[[E], Awaitable[bool]]
            The call that does a key. A key for which it gives False did not
            act, and stays the first one.
        """
        self._is_held = False
        while self.waits:
            if self._is_late:
                self.cut()
                break
            key = self._keys.pop(0)
            if not await act(key):
                self._keys.insert(0, key)
                return
        self.is_open = self.is_cut

    @property
    def _is_late(self) -> bool:
        """Whether the first key waited too long."""
        return self._clock() - self._keys[0].time > _LONGEST

    def end(self) -> list[E]:
        """Close the list, and give the keys that did not act."""
        left, self._keys = self._keys, []
        self.is_open = self.is_cut = self._is_held = False
        return left
