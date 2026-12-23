"""The form of a command, and how a parser takes one on.

argparse has no call that attaches an existing parser. So `register`
names the parser of a command as a parent of the parser that it adds.
"""

from argparse import ArgumentParser
from collections.abc import Callable, Iterable
from typing import Any

from batconf import Configuration


def register(parser: ArgumentParser, commands: Iterable['Command']) -> None:
    """Add the commands to a parser as its sub-commands, in the given order.

    The parsed line holds the command that it names as `command`.
    """
    raise NotImplementedError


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
        raise NotImplementedError

    @property
    def parser(self) -> ArgumentParser:
        """The parser of the command, complete in itself."""
        raise NotImplementedError

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        """Run the command, and return the text to print."""
        raise NotImplementedError
