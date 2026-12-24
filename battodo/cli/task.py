"""The noun `task`, and the commands that act on one task.

Each public function builds one of them.
"""

from argparse import ArgumentParser

from ..lib import (
    annotate_item,
    complete_item,
    get_history,
    get_item,
    update_item,
)
from ..messages import MESSAGES
from .command import Command, Noun
from .options import output_form


def task() -> Noun:
    raise NotImplementedError


def show() -> Command:
    return Command('show', get_item, _selector('show'), output_form())


def _selector(command: str) -> ArgumentParser:
    """The argument that names the task, with the texts of one command."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'selector',
        metavar=MESSAGES[f'{command}.selector.metavar'],
        help=MESSAGES[f'{command}.selector.help'],
    )
    return parser


def history() -> Command:
    return Command('history', get_history, _selector('history'), output_form())


def update() -> Command:
    return Command(
        'update', update_item, _selector('update'), _update_arguments()
    )


def _update_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        '-p', '--priority', help=MESSAGES['update.priority.help']
    )
    parser.add_argument('--due', help=MESSAGES['update.due.help'])
    parser.add_argument('--repeat', help=MESSAGES['update.repeat.help'])
    parser.add_argument('--tags', help=MESSAGES['update.tags.help'])
    parser.add_argument('--title', help=MESSAGES['update.title.help'])
    parser.add_argument(
        '--description', help=MESSAGES['update.description.help']
    )
    parser.add_argument('--attrs', help=MESSAGES['update.attrs.help'])
    parser.add_argument('--note', help=MESSAGES['update.note.help'])
    parser.add_argument(
        '--list', dest='list_name', help=MESSAGES['update.list.help']
    )
    parser.add_argument(
        '--with-subtasks',
        action='store_true',
        help=MESSAGES['update.with_subtasks.help'],
    )
    return parser


def done() -> Command:
    return Command('done', complete_item, _selector('done'), _done_arguments())


def _done_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument('--date', help=MESSAGES['done.date.help'])
    parser.add_argument(
        '--scratch', action='store_true', help=MESSAGES['done.scratch.help']
    )
    parser.add_argument('--attrs', help=MESSAGES['done.attrs.help'])
    parser.add_argument('--note', help=MESSAGES['done.note.help'])
    return parser


def note() -> Command:
    return Command('note', annotate_item, _selector('note'), _note_arguments())


def _note_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'text',
        nargs='?',
        metavar=MESSAGES['note.text.metavar'],
        help=MESSAGES['note.text.help'],
    )
    parser.add_argument('--attrs', help=MESSAGES['note.attrs.help'])
    return parser


def add() -> Command:
    raise NotImplementedError
