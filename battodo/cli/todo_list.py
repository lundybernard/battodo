"""The noun `list`, and the command that acts on one list.

Each public function builds one of them.
"""

from argparse import ArgumentParser

from ..lib import add_item
from ..messages import MESSAGES
from .command import Command, Noun


def todo_list() -> Noun:
    raise NotImplementedError


def _list_name() -> ArgumentParser:
    """The argument that names the list."""
    raise NotImplementedError


def _priority() -> ArgumentParser:
    """The option that a subtask does not take."""
    raise NotImplementedError


def add() -> Command:
    return Command('add', add_item, _add_arguments())


def _add_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'list_name',
        metavar=MESSAGES['add.list.metavar'],
        help=MESSAGES['add.list.help'],
    )
    parser.add_argument(
        'title',
        metavar=MESSAGES['add.title.metavar'],
        help=MESSAGES['add.title.help'],
    )
    parser.add_argument('-p', '--priority', help=MESSAGES['add.priority.help'])
    parser.add_argument('--loe', help=MESSAGES['add.loe.help'])
    parser.add_argument('--due', help=MESSAGES['add.due.help'])
    parser.add_argument('--repeat', help=MESSAGES['add.repeat.help'])
    parser.add_argument('--tags', help=MESSAGES['add.tags.help'])
    parser.add_argument('--parent', help=MESSAGES['add.parent.help'])
    parser.add_argument('--description', help=MESSAGES['add.description.help'])
    parser.add_argument('--attrs', help=MESSAGES['add.attrs.help'])
    parser.add_argument('--note', help=MESSAGES['add.note.help'])
    return parser
