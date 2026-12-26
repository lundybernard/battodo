"""The form of a command and of a noun, and how a parser takes one on.

argparse has no call that attaches an existing parser. So `register`
names the parser of a command as a parent of the parser that it adds.
"""

import sys
from argparse import ArgumentParser
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any, Protocol

from batconf import Configuration

from ..conf import current_time
from ..lib import get_journal_warning, get_list_warnings
from ..messages import MESSAGES
from ..shown_text import one_line
from .options import is_json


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
    function : Callable[..., Any]
        The `lib` function that the command calls.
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
        function: Callable[..., Any],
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
        return self._run(conf, now, inputs)

    def _warn(self, conf: Configuration) -> None:
        """Print the journal warning of the call on stderr, if it has one."""
        warning = get_journal_warning(conf, call=self._function.__name__)
        if warning:
            print(one_line(warning), file=sys.stderr)

    def _warn_lists(self, conf: Configuration) -> None:
        """Print each list warning of the call on stderr."""
        for warning in get_list_warnings(conf, call=self._function.__name__):
            print(one_line(warning), file=sys.stderr)

    def _run(
        self, conf: Configuration, now: datetime, inputs: dict[str, Any]
    ) -> str:
        """Call the function, and lay its result out, in a subclass."""
        raise NotImplementedError


def _own_parser(name: str, *arguments: ArgumentParser) -> ArgumentParser:
    """A parser with the arguments, and with the description of `name`."""
    return ArgumentParser(
        # The parser that `register` adds brings its own `--help`.
        add_help=False,
        description=MESSAGES[f'{name}.description'],
        parents=arguments,
    )


class WriteCommand(Command):
    """A command that prints the receipt of a write.

    Parameters
    ----------
    name : str
        Its id in `MESSAGES`, as for a `Command`.
    function : Callable[..., Any]
        The `lib` function that returns the receipt.
    text_view : Callable[[Any], TextView]
        The presenter of the receipt.
    *arguments : ArgumentParser
        The parsers that hold the arguments, as for a `Command`.
    """

    def __init__(
        self,
        name: str,
        function: Callable[..., Any],
        text_view: Callable[[Any], 'TextView'],
        *arguments: ArgumentParser,
    ) -> None:
        super().__init__(name, function, *arguments)
        self._text_view = text_view

    def _run(
        self, conf: Configuration, now: datetime, inputs: dict[str, Any]
    ) -> str:
        """Write, then lay the receipt out."""
        receipt = self._function(conf, now, front_end='cli', **inputs)
        return self._present(receipt)

    def _present(self, receipt: Any) -> str:
        """Print the warnings of the receipt on stderr, and lay it out."""
        for warning in receipt.warnings:
            print(one_line(warning), file=sys.stderr)
        return self._text_view(receipt).text


class ReadCommand(Command):
    """A command that prints the object of a read, as text or as JSON.

    Parameters
    ----------
    name : str
        Its id in `MESSAGES`, as for a `Command`.
    function : Callable[..., Any]
        The `lib` function that returns the object.
    text_view, json_view : Callable[[Any], TextView or JsonView]
        The presenter of the object for each form.
    *arguments : ArgumentParser
        The parsers that hold the arguments, as for a `Command`.
    """

    def __init__(
        self,
        name: str,
        function: Callable[..., Any],
        text_view: Callable[[Any], 'TextView'],
        json_view: Callable[[Any], 'JsonView'],
        *arguments: ArgumentParser,
    ) -> None:
        super().__init__(name, function, *arguments)
        self._text_view = text_view
        self._json_view = json_view

    def _run(
        self, conf: Configuration, now: datetime, inputs: dict[str, Any]
    ) -> str:
        """Check the form, then read the object and lay it out."""
        as_json = is_json(conf)
        found = self._function(conf, now, **inputs)
        if as_json:
            return self._json_view(found).json
        return self._text_view(found).text


class TextView(Protocol):
    """A presenter that lays an object out as text."""

    @property
    def text(self) -> str: ...


class JsonView(Protocol):
    """A presenter that lays an object out as a JSON document."""

    @property
    def json(self) -> str: ...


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
