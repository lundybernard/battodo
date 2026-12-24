"""The form of a command and of a noun, and how a parser takes one on.

argparse has no call that attaches an existing parser. So `register`
names the parser of a command as a parent of the parser that it adds.
"""

import sys
from argparse import ArgumentParser
from collections.abc import Callable, Iterable
from typing import Any

from batconf import Configuration

from ..conf import current_time
from ..lib import get_journal_warning, get_list_warnings
from ..messages import MESSAGES

# The commands that read the lists: the views, and each write.
_LIST_COMMANDS = frozenset(
    {
        'backfill',
        'list.add',
        'list.create',
        'list.update',
        'task.add',
        'task.done',
        'task.note',
        'task.show',
        'task.update',
        'view',
    }
)

# The commands that print the journal warning on every source.
_JOURNAL_COMMANDS = frozenset(
    {
        'backfill',
        'list.add',
        'list.create',
        'list.update',
        'task.add',
        'task.done',
        'task.history',
        'task.note',
        'task.update',
    }
)


def register(
    parser: ArgumentParser,
    commands: Iterable['Command | Noun'],
    *,
    required: bool = False,
) -> None:
    """Add the commands to a parser as its sub-commands, in the given order.

    The parsed line holds the command that it names as `command`. The word
    for a command is the last part of its name.
    """
    group = parser.add_subparsers(
        title=MESSAGES['cli.commands.title'],
        description=MESSAGES['cli.commands.description'],
        metavar=MESSAGES['cli.commands.metavar'],
        required=required,
    )
    for command in commands:
        own = command.parser
        child = group.add_parser(
            command.name.rpartition('.')[2],
            parents=[own],
            # argparse copies the arguments of a parent, and not its
            # description.
            description=own.description,
            help=MESSAGES[f'{command.name}.help'],
        )
        command.attach(child)


class Command:
    """One command: its own parser, and its one call into `lib`.

    Parameters
    ----------
    name : str
        Its id in `MESSAGES`, such as `list.add`. The last part is the word
        for the command on the command line.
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
        return _own_parser(self.name, *self._arguments)

    def attach(self, parser: ArgumentParser) -> None:
        """Name this command on each line that `parser` reads."""
        parser.set_defaults(command=self)

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        """Run the command, and return the text to print."""
        self._warn(conf)
        now = current_time(conf)
        self._warn_lists(conf)
        return self._function(conf, now, **inputs)

    def _warn(self, conf: Configuration) -> None:
        """Print the journal warning on stderr, for `_JOURNAL_COMMANDS`."""
        if self.name not in _JOURNAL_COMMANDS:
            return
        warning = get_journal_warning(conf)
        if warning:
            print(warning, file=sys.stderr)

    def _warn_lists(self, conf: Configuration) -> None:
        """Print each list warning on stderr, if the command reads lists.

        After an import, the journal warning comes first for a command
        that `_warn` skips.
        """
        if self.name not in _LIST_COMMANDS:
            return
        warnings = get_list_warnings(
            conf, with_journal=self.name not in _JOURNAL_COMMANDS
        )
        for warning in warnings:
            print(warning, file=sys.stderr)


def _own_parser(name: str, *arguments: ArgumentParser) -> ArgumentParser:
    """A parser with the arguments, and with the description of `name`."""
    return ArgumentParser(
        # The parser that `register` adds brings its own `--help`.
        add_help=False,
        description=MESSAGES[f'{name}.description'],
        parents=arguments,
    )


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
        return _own_parser(self.name, self._argument)

    def attach(self, parser: ArgumentParser) -> None:
        """Add the commands to `parser`, which needs one on each line."""
        register(parser, self._commands, required=True)
