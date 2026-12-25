"""What the terminal UI reads of btodo. This module imports no Textual."""

from pathlib import Path

from batconf import Configuration

# battodo.lib gives no path of the source.
from ..lists import source_path


class Session:
    """The source that one configuration names."""

    def __init__(self, conf: Configuration) -> None:
        self._conf = conf

    @property
    def source_dir(self) -> Path:
        """The absolute path of the source, with no link in it.

        Raises
        ------
        ValueError
            The configuration names the source by an old name.
        RuntimeError
            The path starts with `~`, and no home directory is known for it.
        """
        return source_path(self._conf).expanduser().resolve()
