"""The options that several commands share, each as a parent parser."""

from argparse import ArgumentParser

from ..conf import CONFIG_ROOT
from ..lib import FORMATS
from ..messages import MESSAGES


def output_form() -> ArgumentParser:
    """The option of a reading command that names the form of its output."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        '--format',
        dest=f'{CONFIG_ROOT}.format',
        choices=FORMATS,
        help=MESSAGES['shared.format.help'],
    )
    return parser


def new_task() -> ArgumentParser:
    """The title and the options of a command that adds a task."""
    parser = ArgumentParser(add_help=False)
    parser.add_argument(
        'title',
        metavar=MESSAGES['shared.title.metavar'],
        help=MESSAGES['shared.title.help'],
    )
    parser.add_argument('--loe', help=MESSAGES['shared.loe.help'])
    parser.add_argument('--due', help=MESSAGES['shared.due.help'])
    parser.add_argument('--repeat', help=MESSAGES['shared.repeat.help'])
    parser.add_argument('--tags', help=MESSAGES['shared.tags.help'])
    parser.add_argument(
        '--description', help=MESSAGES['shared.description.help']
    )
    parser.add_argument('--attrs', help=MESSAGES['shared.attrs.help'])
    parser.add_argument('--note', help=MESSAGES['shared.note.help'])
    return parser
