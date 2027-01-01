"""The entry point of `btodo-tui`.

The command exists in an install without the extra `tui`, so this module
imports Textual only when it starts the screens.
"""

import sys
from argparse import ArgumentParser, RawDescriptionHelpFormatter

from ..conf import get_config
from .key_table import said
from .session import Session
from .text import one_line

_DESCRIPTION = (
    'btodo-tui shows the lists in a terminal UI, and adds, changes and closes'
    ' tasks.'
)
_EPILOG = """\
BATTODO_SOURCE_DIR names the directory the lists are read from. Without it,
source_dir in the config file names the directory, and the default is ~/todo.
BATTODO_CONFIG_FILE names the config file. Without it, ./battodo.toml and then
the XDG user config file are searched.

In the UI, press {help} to show the keys of the page.
"""


def main() -> None:
    """Start the terminal UI on the configured source.

    Raises
    ------
    SystemExit
        With 0 after the help, and with 2 after a usage error. With the
        return code of the screens after they close. With a message on one
        line when Textual is not installed or the configuration does not
        read.
    """
    # A usage error quotes an argument, which can steer the terminal.
    _parser().parse_args([one_line(argument) for argument in sys.argv[1:]])
    try:
        from .app import TodoApp
    except ModuleNotFoundError as error:
        sys.exit(
            f'btodo-tui: {error}; start it from a clone (README.md, '
            '"Terminal UI"): pixi run --locked --environment tui btodo-tui'
        )
    try:
        session = Session(get_config())
        app = TodoApp(session)
    # A configuration can fail with an error of any type, and the user gets
    # one line for each, as from `btodo`.
    except Exception as error:  # noqa: BLE001
        sys.exit(one_line(f'btodo-tui: {error}'))
    app.run()
    # Textual handles a crash of a screen itself, so `run` raises nothing.
    sys.exit(app.return_code)


def _parser() -> ArgumentParser:
    """The parser of the command line, which takes no option but `--help`."""
    return ArgumentParser(
        prog='btodo-tui',
        description=_DESCRIPTION,
        epilog=said(_EPILOG),
        formatter_class=RawDescriptionHelpFormatter,
    )
