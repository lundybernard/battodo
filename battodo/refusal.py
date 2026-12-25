"""The base class of every refusal.

A refusal is an input, a configuration item, or a state of the source that
btodo declines, and nothing changed. An error of the disk stays an OSError.
"""


class RefusalError(ValueError):
    """btodo declines what the caller asks for.

    Parameters
    ----------
    message : str
        The reason. It names no option and no command of a front end.
    field : str or None
        The keyword of `battodo.lib`, such as `due`, or the configuration
        item, such as `view.top`. None where no single one is at fault.
    """

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field
