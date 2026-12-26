"""The noun `list`, and the commands that act on one list.

Each public function builds one of them.
"""

from argparse import ArgumentParser, ArgumentTypeError
from typing import Any

from batconf import Configuration

from ..lib import add_item, create_list, update_list
from ..messages import MESSAGES
from ..present import ListCreationView, ListUpdateView, TaskReceiptView
from .command import Command, Noun, WriteCommand
from .options import new_task

# The values that `--parked` takes.
_PARKED_VALUES = {'yes': True, 'no': False}


def todo_list() -> Noun:
    # The help lists the commands in this order.
    return Noun('list', _list_name(), create(), update(), add())


def _list_name() -> ArgumentParser:
    """The argument that names the list."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'list_name',
        metavar=MESSAGES['list.name.metavar'],
        help=MESSAGES['list.name.help'],
    )
    return parser


def create() -> Command:
    return _HeaderCommand(
        'list.create', create_list, ListCreationView, _create_arguments()
    )


def _create_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument('--title', help=MESSAGES['list.create.title.help'])
    return parser


def update() -> Command:
    return _HeaderCommand(
        'list.update', update_list, ListUpdateView, _update_arguments()
    )


def _update_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument('--title', help=MESSAGES['list.update.title.help'])
    parser.add_argument(
        '--parked',
        type=_parked,
        metavar='|'.join(_PARKED_VALUES),
        help=MESSAGES['list.update.parked.help'],
    )
    return parser


def _parked(value: str) -> bool:
    """Decode the value of `--parked`.

    Raises
    ------
    ArgumentTypeError
        The value is not one of `_PARKED_VALUES`.
    """
    if value not in _PARKED_VALUES:
        raise ArgumentTypeError(
            f'unknown value {value!r}; '
            f'choose one of {", ".join(_PARKED_VALUES)}'
        )
    return _PARKED_VALUES[value]


class _HeaderCommand(WriteCommand):
    """A command that writes the header of a list, and reads no clock."""

    def output(self, conf: Configuration, inputs: dict[str, Any]) -> str:
        self._warn(conf)
        self._warn_lists(conf)
        receipt = self._function(conf, front_end='cli', **inputs)
        return self._present(receipt)


def add() -> Command:
    return WriteCommand(
        'list.add', add_item, TaskReceiptView, _priority(), new_task()
    )


def _priority() -> ArgumentParser:
    """The option that a subtask does not take."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        '-p', '--priority', help=MESSAGES['list.add.priority.help']
    )
    return parser
