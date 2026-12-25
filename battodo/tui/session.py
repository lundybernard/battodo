"""What the terminal UI reads of btodo. This module imports no Textual."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from functools import cached_property
from pathlib import Path
from typing import Generic, TypeVar

from batconf import Configuration

# battodo.lib gives no path of the source.
from ..lists import source_path
from ..view import Selection

T = TypeVar('T')


class Session:
    """The source that one configuration names, and the last read of it."""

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

    @cached_property
    def view(self) -> 'Answer[Selection]':
        """Every list, and what a view shows of each.

        Every screen reads this one answer until `read_again`.
        """
        raise NotImplementedError

    def read_again(self) -> None:
        """Drop the view, so that its next reader reads the source."""
        raise NotImplementedError

    def notes(self, task_id: str | None) -> 'Answer[tuple[Note, ...]]':
        """The notes that the journal holds for one task, the newest first.

        Parameters
        ----------
        task_id : str or None
            The id of the task. A task without one has no notes.

        Returns
        -------
        Answer[tuple[Note, ...]]
            The notes of the task with exactly this id.
        """
        raise NotImplementedError

    def _answer(self, call: str, read: Callable[[datetime], T]) -> 'Answer[T]':
        """What `read` gives, after the warnings on `call`.

        `call` is the function of `battodo.lib` that `read` calls. An error
        of any type becomes the refusal of the answer, so no read ends the
        program with a traceback.
        """
        raise NotImplementedError


@dataclass(frozen=True)
class Answer(Generic[T]):
    """One read of the source: a value, or the reason why there is none.

    Each text is as btodo gives it. The models filter what a screen shows.
    """

    value: T | None
    warnings: tuple[str, ...] = ()
    refusal: str | None = None


@dataclass(frozen=True)
class Note:
    """One note of a task, and the day of its event."""

    day: date
    text: str
