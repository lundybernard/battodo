"""The commands that act on every list, and the manual.

Each public function builds one command.
"""

from argparse import ArgumentParser
from typing import Any

from batconf import Configuration

from .command import Command


def view() -> Command:
    raise NotImplementedError


def _view_arguments() -> ArgumentParser:
    raise NotImplementedError


def _checked_count(value: str) -> str:
    """Check a count given on the command line; it stays a string.

    Every configuration value is a string, whichever source carries it.

    Raises
    ------
    ArgumentTypeError
        The value is not a whole number of one or more.
    """
    raise NotImplementedError


def backfill() -> Command:
    raise NotImplementedError


def completed() -> Command:
    raise NotImplementedError


def _completed_arguments() -> ArgumentParser:
    raise NotImplementedError


def skill() -> Command:
    raise NotImplementedError


class _ClocklessCommand(Command):
    """A command that runs even when the configured time zone is unknown."""

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        raise NotImplementedError
