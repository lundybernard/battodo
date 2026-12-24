"""The command line of the text user interface.

Textual is an optional dependency, so this module imports the screens
only when it starts them.
"""

import sys
from argparse import ArgumentParser, ArgumentTypeError
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from battodo.conf import get_config, time_zone

from .demo import DemoLists
from .session import Refusal, Session, displayable

if TYPE_CHECKING:
    from .app import TodoApp


def main(args: list[str] | None = None) -> None:
    """Start the screens on the lists of one directory.

    Raises
    ------
    SystemExit
        The screens cannot start. The message says why.
    """
    options = argparser().parse_args(args)
    try:
        conf = get_config(
            cli_args=options,
            config_file_name=options.config_file,
            config_env=options.config_env,
        )
        session = Session(conf)
        app = todo_app(session)
        if options.demo:
            today = datetime.now(time_zone(conf)).date()
            source = Path(conf.view.source_dir).expanduser()
            DemoLists(source, today).write()
        # A directory that does not read ends the start, not a screen.
        session.ranking(show_all=False)
    except (ModuleNotFoundError, OSError, Refusal, ValueError) as exp:
        sys.exit(displayable(f'btodo-tui: {exp}'))
    app.run()


def argparser() -> ArgumentParser:
    """The parser. Its names are the configuration keys that they set."""
    p = ArgumentParser(
        prog='btodo-tui',
        description='Work the todo lists of one directory on the screen.',
    )
    p.set_defaults(**{'battodo.format': 'json'})
    p.add_argument(
        'battodo.view.source_dir',
        metavar='DIRECTORY',
        type=directory,
        help='the directory that holds the lists',
    )
    p.add_argument(
        '--demo',
        action='store_true',
        help='make DIRECTORY first, with demo lists in it',
    )
    p.add_argument(
        '--conf',
        dest='config_file',
        metavar='FILE',
        help='the configuration file',
    )
    p.add_argument(
        '--env',
        dest='config_env',
        metavar='NAME',
        help='the environment to read from the configuration file',
    )
    return p


def directory(value: str) -> str:
    """Refuse an empty name, which the configuration would replace.

    Raises
    ------
    ArgumentTypeError
        The name is blank.
    """
    if not value.strip():
        raise ArgumentTypeError('the directory has no name')
    return value


def todo_app(session: Session) -> 'TodoApp':
    """The application on `session`.

    Raises
    ------
    ModuleNotFoundError
        Textual, or a package that it needs, is not installed.
    """
    try:
        from .app import TodoApp
    except ModuleNotFoundError as exp:
        raise ModuleNotFoundError(
            f'{exp}; the screens need Textual, an optional dependency '
            'of battodo'
        ) from exp
    return TodoApp(session)
