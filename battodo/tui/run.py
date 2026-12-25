"""The entry point of `btodo-tui`.

The command exists in an install without the extra `tui`, so this module
imports Textual only when it starts the screens.
"""

import sys

from ..conf import get_config
from .session import Session
from .text import one_line


def main() -> None:
    """Start the terminal UI on the configured source.

    Raises
    ------
    SystemExit
        With the return code of the screens after they close. With a
        message on one line when Textual is not installed or the
        configuration does not read.
    """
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
