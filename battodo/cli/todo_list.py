"""The command that acts on one list."""

from argparse import ArgumentParser

from ..lib import add_item
from ..messages import MESSAGES
from .command import Command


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
