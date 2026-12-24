"""The noun `list`, and the command that acts on one list.

Each public function builds one of them.
"""

from argparse import ArgumentParser

from ..lib import add_item
from ..messages import MESSAGES
from .command import Command, Noun
from .options import new_task


def todo_list() -> Noun:
    return Noun('list', _list_name(), add())


def _list_name() -> ArgumentParser:
    """The argument that names the list."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'list_name',
        metavar=MESSAGES['list.name.metavar'],
        help=MESSAGES['list.name.help'],
    )
    return parser


def add() -> Command:
    return Command('list.add', add_item, _priority(), new_task())


def _priority() -> ArgumentParser:
    """The option that a subtask does not take."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        '-p', '--priority', help=MESSAGES['list.add.priority.help']
    )
    return parser
