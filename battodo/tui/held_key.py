"""A key that waits for the text of a paste. This module imports no Textual."""

from asyncio import TimerHandle, get_running_loop
from collections.abc import Callable
from typing import NamedTuple, Self


class HeldKey(NamedTuple):
    """The timer and the action of a key that waits."""

    timer: TimerHandle
    action: Callable[[], object]

    @classmethod
    def start(
        cls,
        wait: float,
        action: Callable[[], object],
        at_end: Callable[[], object],
    ) -> Self:
        """A key that waits from now on.

        Parameters
        ----------
        wait : float
            The seconds until the event loop calls `at_end`.
        action : Callable[[], object]
            What the key asks for.
        at_end : Callable[[], object]
            The call that ends the wait. The owner of the key forgets the key
            there, then calls `act`.
        """
        # A timer of Textual can skip its only call on a busy machine.
        return cls(get_running_loop().call_later(wait, at_end), action)

    def drop(self) -> None:
        """End the wait without the action: the key was a part of a paste."""
        self.timer.cancel()

    def act(self) -> None:
        """End the wait, and do the action."""
        self.timer.cancel()
        self.action()
