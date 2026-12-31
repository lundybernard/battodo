"""The command that the user types behind a `:`, without its widget."""

from collections.abc import Callable, Mapping
from typing import Protocol

from .key_table import COMMANDS, command_row, names, said
from .labels import HEADINGS
from .outcome import quoted
from .text import one_line

# The key that a click on an open command line sends.
CLICK = 'click'


class CommandPrompt:
    """The rules of a command line.

    Parameters
    ----------
    view : CommandView
        What shows the text and its hint.
    say : Callable[[str], object]
        Shows the line of why a command does nothing.
    commands : Callable[[], Mapping[str, str]]
        Gives the action of each row of `COMMANDS` that acts on the screen
        now. The screen can change them while the line is open.
    hint : Callable[[], str]
        Gives the row of `HEADINGS` that names these commands.
    """

    # The text behind the `:`. It stays after a close, until the next `open`.
    typed = ''
    # Whether the line is open, so that it takes each key.
    is_open = False
    # What asks for one more Enter behind the text, or '' for no question.
    _question = ''
    # Whether the text comes from another page.
    _is_moved = False

    def __init__(
        self,
        view: 'CommandView',
        say: Callable[[str], object],
        commands: Callable[[], Mapping[str, str]],
        hint: Callable[[], str],
    ) -> None:
        self._view = view
        self._say = say
        self._commands = commands
        self._commands_hint = hint

    def open(self) -> None:
        """Open the line with no text."""
        self._open('')

    def _open(self, typed: str) -> None:
        """Open the line with a text, or an empty one."""
        self._is_moved = False
        self.is_open = True
        self._type(typed)

    def _type(self, typed: str) -> None:
        """Take another text."""
        self.typed = typed
        self._question = ''
        self._show()

    def _show(self) -> None:
        """Show the text, and the hint behind it."""
        self._view.show(self.typed, self._hint)

    @property
    def _hint(self) -> str:
        """The commands that the user can type, or how to run the typed one."""
        if self.typed:
            return f' {self._question}' if self._question else ''
        return said(f' {HEADINGS[self._commands_hint()]}')

    def take_over(self, typed: str) -> None:
        """Go on with the command of a page that a write closed.

        The user typed it for the other page, so its first Enter only asks for
        another one.
        """
        self._open(typed)
        self._is_moved = True

    def ask(self, line: str) -> None:
        """Open the last command again, and ask for one more Enter by `line`."""
        self._open(self.typed)
        self._question = line
        self._ask_again()

    def _ask_again(self) -> None:
        """Say that one more Enter runs the command.

        A question that shows already stays.
        """
        self._question = self._question or said(HEADINGS['command_again'])
        self._show()

    def take(self, name: str, character: str | None, *, runs: bool) -> str:
        """Take a key, and give the action of the command that it ends.

        A closed line takes no key.

        Parameters
        ----------
        name : str
            The name of the key.
        character : str | None
            What the key types, or None for a key that types nothing.
        runs : bool
            Whether the key can run a command that has a guard.

        Returns
        -------
        str
            The action to run, or an empty text for none.
        """
        if not self.is_open:
            return ''
        if name not in names('end_line'):
            self._edit(name, character)
            return ''
        guarded = self._is_guarded and not runs
        if self.typed and (self._is_moved or guarded):
            self._is_moved = False
            self._ask_again()
            return ''
        self.close()
        return self._answer()

    def _edit(self, name: str, character: str | None) -> None:
        """Type a character, delete the last one, or close the line."""
        deletes = name == 'backspace'
        closes = name in (*names('end_edit'), CLICK)
        if closes or (deletes and not self.typed):
            self.close()
        elif deletes:
            self._type(self.typed[:-1])
        elif character is not None:
            self._type(f'{self.typed}{character}')

    def close(self) -> None:
        """Close the line, and run nothing."""
        self.is_open = False
        self._view.hide()

    @property
    def _is_guarded(self) -> bool:
        """Whether the text is a command that has a guard."""
        return bool(self._row) and COMMANDS[self._row].is_guarded

    @property
    def _row(self) -> str:
        """The row of `COMMANDS` that the text names, or '' for none."""
        return command_row(self.typed)

    def _answer(self) -> str:
        """Give the action of the command, or say why it does nothing."""
        if self.typed and not self._action:
            self._say(self._refusal)
        return self._action

    @property
    def _action(self) -> str:
        """The action of the command on the screen, or '' for none."""
        return self._commands().get(self._row, '')

    @property
    def _refusal(self) -> str:
        """Why the command does nothing on the screen."""
        return HEADINGS[self._heading].format(
            typed=self._shown_command, command=said('{command}')
        )

    @property
    def _heading(self) -> str:
        """The row of `HEADINGS` for a command that does nothing."""
        return 'command_not_here' if self._row else 'unknown_command'

    @property
    def _shown_command(self) -> str:
        """The command in quotes, as one line."""
        return one_line(quoted(f':{self.typed}'))

    @property
    def has_action(self) -> bool:
        """Whether the text names a command that acts on the screen now."""
        return bool(self._action)


class CommandView(Protocol):
    """What shows a command line on the screen."""

    def show(self, typed: str, hint: str) -> None:
        """Show the line with a text, and a hint behind its cursor."""

    def hide(self) -> None:
        """Take the line away."""
