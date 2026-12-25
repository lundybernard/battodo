"""The entry point of `btodo-tui`.

The command exists in an install without the extra `tui`, so this module
imports Textual only when it starts the screens.
"""


def main() -> None:
    """Start the terminal UI on the configured source.

    Raises
    ------
    SystemExit
        With the return code of the screens after they close. With a
        message on one line when Textual is not installed or the
        configuration does not read.
    """
    raise NotImplementedError
