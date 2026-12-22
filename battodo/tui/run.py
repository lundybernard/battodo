"""The command line of the text user interface.

Textual is an optional dependency, so this module imports the screens
only when it starts them.
"""

from argparse import ArgumentParser, ArgumentTypeError
from datetime import datetime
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
    raise NotImplementedError


def argparser() -> ArgumentParser:
    """The parser. Its names are the configuration keys that they set."""
    raise NotImplementedError


def directory(value: str) -> str:
    """Refuse an empty name, which the configuration would replace.

    Raises
    ------
    ArgumentTypeError
        The name is blank.
    """
    raise NotImplementedError


def todo_app(session: Session) -> 'TodoApp':
    """The application on `session`.

    Raises
    ------
    ModuleNotFoundError
        Textual, or a package that it needs, is not installed.
    """
    raise NotImplementedError
