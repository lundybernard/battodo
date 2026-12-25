"""The commands that act on the whole source, and the manual.

Each public function builds one command.
"""

from argparse import ArgumentParser, ArgumentTypeError
from typing import Any

from batconf import Configuration

from ..conf import CONFIG_ROOT
from ..lib import (
    DEFAULT_PERIOD,
    PERIODS,
    backfill_items,
    get_completed,
    get_manual,
    get_view,
    init_source,
    item_count,
)
from ..messages import MESSAGES
from ..present import (
    BackfillReceiptView,
    DigestJsonView,
    DigestView,
    SelectionJsonView,
    SourceReceiptView,
    View,
)
from .command import Command, ReadCommand, WriteCommand
from .options import output_form


def view() -> Command:
    return ReadCommand(
        'view',
        get_view,
        View,
        SelectionJsonView,
        _view_arguments(),
        output_form(),
    )


def _view_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        '--all',
        dest='show_all',
        action='store_true',
        help=MESSAGES['view.all.help'],
    )
    parser.add_argument(
        '--top',
        dest=f'{CONFIG_ROOT}.view.top',
        type=_checked_count,
        help=MESSAGES['view.top.help'],
    )
    return parser


def _checked_count(value: str) -> str:
    """Check a count given on the command line; it stays a string.

    Every configuration value is a string, whichever source carries it.

    Raises
    ------
    ArgumentTypeError
        The value is not a whole number of one or more.
    """
    try:
        item_count(value)
    except ValueError as exp:
        raise ArgumentTypeError(str(exp)) from exp
    return value


def backfill() -> Command:
    return WriteCommand('backfill', backfill_items, BackfillReceiptView)


def completed() -> Command:
    return ReadCommand(
        'completed',
        get_completed,
        DigestView,
        DigestJsonView,
        _completed_arguments(),
        output_form(),
    )


def _completed_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'period',
        nargs='?',
        choices=PERIODS,
        default=DEFAULT_PERIOD,
        metavar=MESSAGES['completed.period.metavar'],
        help=MESSAGES['completed.period.help'],
    )
    return parser


def init() -> Command:
    return _ConfigCommand('init', init_source)


class _ConfigCommand(Command):
    """The command that makes a source. It reads no clock."""

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        return SourceReceiptView(self._function(conf)).text


def skill() -> Command:
    return _ClocklessCommand('skill', get_manual)


class _ClocklessCommand(Command):
    """A command that runs even when the configured time zone is unknown."""

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        return self._function()
