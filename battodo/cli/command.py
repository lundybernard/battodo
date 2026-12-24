"""The form of a command, and how a parser takes one on.

argparse has no call that attaches an existing parser. So `register`
names the parser of a command as a parent of the parser that it adds.
"""

import sys
from argparse import ArgumentParser
from collections.abc import Callable, Iterable
from typing import Any

from batconf import Configuration

from ..conf import current_time
from ..lib import get_journal_warning
from ..messages import MESSAGES

# The commands that read the journal: `history`, and each write.
_JOURNAL_COMMANDS = frozenset(
    {'add', 'backfill', 'done', 'history', 'note', 'update'}
)


def register(
    parser: ArgumentParser,
    commands: Iterable['Command | Noun'],
    *,
    required: bool = False,
) -> None:
    """Add the commands to a parser as its sub-commands, in the given order.

    The parsed line holds the command that it names as `command`.
    """
    group = parser.add_subparsers(
        title=MESSAGES['cli.commands.title'],
        description=MESSAGES['cli.commands.description'],
    )
    for command in commands:
        own = command.parser
        child = group.add_parser(
            command.name,
            parents=[own],
            # argparse copies the arguments of a parent, and not its
            # description.
            description=own.description,
            help=MESSAGES[f'{command.name}.help'],
        )
        child.set_defaults(command=command)


class Command:
    """One command: its own parser, and its one call into `lib`.

    Parameters
    ----------
    name : str
        The word for the command on the command line, and its id in
        `MESSAGES`.
    function : Callable[..., str]
        The `lib` function that returns the text to print.
    *arguments : ArgumentParser
        The parsers that hold the arguments of the command. The `dest` of
        an input is its keyword in `function`. A config option takes its
        dotted config path as `dest`. It takes no default, because batconf
        takes the first truthy source: a default shadows the environment
        and the file.
    """

    def __init__(
        self,
        name: str,
        function: Callable[..., str],
        *arguments: ArgumentParser,
    ) -> None:
        self.name = name
        self._function = function
        self._arguments = arguments

    @property
    def parser(self) -> ArgumentParser:
        """The parser of the command, complete in itself."""
        return ArgumentParser(
            # The parser that `register` adds brings its own `--help`.
            add_help=False,
            description=MESSAGES[f'{self.name}.description'],
            parents=self._arguments,
        )

    def attach(self, parser: ArgumentParser) -> None:
        """Name this command on each line that `parser` reads."""
        raise NotImplementedError

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        """Run the command, and return the text to print."""
        self._warn(conf)
        return self._function(conf, current_time(conf), **inputs)

    def _warn(self, conf: Configuration) -> None:
        """Print the journal warning on stderr, if the command reads one."""
        if self.name not in _JOURNAL_COMMANDS:
            return
        warning = get_journal_warning(conf)
        if warning:
            print(warning, file=sys.stderr)


class Noun:
    """A word that names one object, and the commands that act on it.

    Parameters
    ----------
    name : str
        The word for the object on the command line, and its id in
        `MESSAGES`.
    argument : ArgumentParser
        The parser that holds the argument that names the object.
    *commands : Command
        The commands, whose names start with the name of the noun.
    """

    def __init__(
        self, name: str, argument: ArgumentParser, *commands: Command
    ) -> None:
        self.name = name
        self._argument = argument
        self._commands = commands

    @property
    def parser(self) -> ArgumentParser:
        """The parser of the noun, without its commands."""
        raise NotImplementedError

    def attach(self, parser: ArgumentParser) -> None:
        """Add the commands to `parser`, which needs one on each line."""
        raise NotImplementedError
