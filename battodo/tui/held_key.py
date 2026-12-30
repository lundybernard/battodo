"""A key that waits for the text of a paste. This module imports no Textual."""

from asyncio import TimerHandle, get_running_loop
from collections.abc import Callable
from typing import NamedTuple, Self

from .keys import FormKeys, Role

# The role of a key shows that the key before it was a part of a paste.
_TEXT_ROLES = (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE)


class KeyWait:
    """What the last key asked for, while the text of a paste can follow it.

    Parameters
    ----------
    keys : FormKeys
        The keys of the form: they say how long a key waits.
    before : Callable[[], object]
        The call that comes before each action that waited.
    """

    # Whether the last key came too soon after the Enter of a command, so
    # nothing ran.
    is_cut = False
    _held: 'HeldKey | None' = None
    # The same key, if it ended a command.
    _command: 'HeldKey | None' = None

    def __init__(self, keys: FormKeys, before: Callable[[], object]) -> None:
        self._keys = keys
        self._before = before

    def hold(self, action: Callable[[], object]) -> None:
        """Do an action after the wait for the text of a paste.

        Parameters
        ----------
        action : Callable[[], object]
            What the key asks for.
        """
        self._held = HeldKey.start(self._keys.wait, action, self.act)

    def act(self) -> None:
        """Do what waits, if anything does, and only once."""
        if self._held:
            self._before()
            held, self._held = self._held, None
            held.act()

    @property
    def is_command(self) -> bool:
        """Whether the key that waits ended a command."""
        return self._held is not None and self._held is self._command

    def run_command(self, action: Callable[[], object]) -> None:
        """Do the action of a command. A key that it holds ends a command.

        The last command can be cut, and this one still runs.

        Parameters
        ----------
        action : Callable[[], object]
            What the command asks for.
        """
        self.is_cut = False
        action()
        self._command = self._held

    def settle(self, role: Role) -> bool:
        """Do what waits, or drop it if the next key shows a paste.

        A key that does nothing leaves the timer to run.

        Parameters
        ----------
        role : Role
            The role of the next key.

        Returns
        -------
        bool
            Whether the key that waited was a part of a paste.
        """
        is_paste = role in _TEXT_ROLES
        self.is_cut = self.is_command and is_paste
        if self._held and is_paste:
            self._held.drop()
            self._held = None
            return True
        if role is not Role.DROP:
            self.act()
        return False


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
