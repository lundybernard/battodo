"""The noun `task`, and the commands that act on one task.

Each public function builds one of them.
"""

from argparse import ArgumentParser

from ..lib import (
    add_subtask,
    annotate_item,
    complete_item,
    get_history,
    get_item,
    update_item,
)
from ..messages import MESSAGES
from ..present import (
    CloseReceiptView,
    HistoryJsonView,
    HistoryView,
    ItemJsonView,
    ItemView,
    TaskReceiptView,
)
from .command import Command, Noun, ReadCommand, WriteCommand
from .options import new_task, output_form


def task() -> Noun:
    # The help lists the commands in this order.
    commands = (show(), history(), update(), done(), note(), add())
    return Noun('task', _selector(), *commands)


def _selector() -> ArgumentParser:
    """The argument that names the task."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'selector',
        metavar=MESSAGES['task.selector.metavar'],
        help=MESSAGES['task.selector.help'],
    )
    return parser


def show() -> Command:
    return ReadCommand(
        'task.show', get_item, ItemView, ItemJsonView, output_form()
    )


def history() -> Command:
    return ReadCommand(
        'task.history',
        get_history,
        HistoryView,
        HistoryJsonView,
        output_form(),
    )


def update() -> Command:
    return WriteCommand(
        'task.update', update_item, TaskReceiptView, _update_arguments()
    )


def _update_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        '-p', '--priority', help=MESSAGES['task.update.priority.help']
    )
    parser.add_argument('--loe', help=MESSAGES['task.update.loe.help'])
    parser.add_argument('--due', help=MESSAGES['task.update.due.help'])
    parser.add_argument('--repeat', help=MESSAGES['task.update.repeat.help'])
    parser.add_argument('--tags', help=MESSAGES['task.update.tags.help'])
    parser.add_argument('--title', help=MESSAGES['task.update.title.help'])
    parser.add_argument(
        '--description', help=MESSAGES['task.update.description.help']
    )
    parser.add_argument('--attrs', help=MESSAGES['task.update.attrs.help'])
    parser.add_argument('--note', help=MESSAGES['task.update.note.help'])
    parser.add_argument('--date', help=MESSAGES['task.update.date.help'])
    parser.add_argument(
        '--list', dest='list_name', help=MESSAGES['task.update.list.help']
    )
    parser.add_argument(
        '--with-subtasks',
        action='store_true',
        help=MESSAGES['task.update.with_subtasks.help'],
    )
    return parser


def done() -> Command:
    return WriteCommand(
        'task.done', complete_item, CloseReceiptView, _done_arguments()
    )


def _done_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument('--date', help=MESSAGES['task.done.date.help'])
    parser.add_argument(
        '--scratch',
        action='store_true',
        help=MESSAGES['task.done.scratch.help'],
    )
    parser.add_argument('--attrs', help=MESSAGES['task.done.attrs.help'])
    parser.add_argument('--note', help=MESSAGES['task.done.note.help'])
    return parser


def note() -> Command:
    return WriteCommand(
        'task.note', annotate_item, TaskReceiptView, _note_arguments()
    )


def _note_arguments() -> ArgumentParser:
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'text',
        nargs='?',
        metavar=MESSAGES['task.note.text.metavar'],
        help=MESSAGES['task.note.text.help'],
    )
    parser.add_argument('--attrs', help=MESSAGES['task.note.attrs.help'])
    parser.add_argument('--date', help=MESSAGES['task.note.date.help'])
    return parser


def add() -> Command:
    return WriteCommand('task.add', add_subtask, TaskReceiptView, new_task())
