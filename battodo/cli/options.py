"""The options that several commands share, each as a parent parser."""

from argparse import ArgumentParser

from batconf import Configuration

from ..conf import CONFIG_ROOT
from ..lib import RefusalError
from ..messages import MESSAGES

# The output forms that a reading command can print.
FORMATS = ('text', 'json')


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


def is_json(conf: Configuration) -> bool:
    """Whether the configuration asks for the machine-readable form.

    Raises
    ------
    RefusalError
        The configured format is not one of FORMATS.
    """
    form = conf.format
    if form not in FORMATS:
        raise RefusalError(
            f'unknown format {form!r}; choose one of {", ".join(FORMATS)}',
            field='format',
        )
    return form == 'json'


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
