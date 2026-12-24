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
    raise NotImplementedError
