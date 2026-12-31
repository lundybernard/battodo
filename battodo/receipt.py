"""What a write of `lib` gives back: the outcome of the write, as values.

A receipt holds only what its write caused. The state of the source, such
as a list file that differs from the journal, is a read of its own. A UI
lays a receipt out with a presenter, and shows each of its `warnings`.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from .lists import TodoSource
from .parser import TaskNode
from .refusal import RefusalError
from .selector import TaskSelection


@dataclass(frozen=True)
class TaskReceipt:
    """The outcome of a write that names one task.

    Parameters
    ----------
    task : TaskNode or None
        The task as it stands after the write. None when the task is not
        open, or when btodo could not read it again: a warning then says
        that the change is written.
    task_id : str
        The id of the task that the write made, changed or closed, also
        where `task` is None. A close gives a task without an id a new one.
    entries : tuple[str, ...]
        The task line as written. For a close, each log record.
    path : Path
        The list file of the task.
    warnings : tuple[str, ...]
        The warnings of the write, one line each.
    day : date or None
        The day that the caller gave for a change or a note. None without
        one.
    """

    task: TaskNode | None
    task_id: str
    entries: tuple[str, ...]
    path: Path
    warnings: tuple[str, ...]
    day: date | None = None

    @classmethod
    def from_write(
        cls,
        written: 'TaskWrite',
        entries: Iterable[str],
        day: date | None = None,
    ) -> 'TaskReceipt':
        """The receipt of a write that is done.

        It reads the source again. Call it under the lock of the write, or
        the task can hold the change of another program. A read that fails
        is a warning and no error, because the write is done.
        `day` is the day given for the change or the note.
        """
        task, warnings = None, written.warnings
        try:
            source = TodoSource(written.source)
            task = TaskSelection(source, written.task_id).by_id(written.path)
        except (OSError, RefusalError) as error:
            reason = 'the change is written: do not repeat the change'
            warnings += (f'warning: {error}; {reason}',)
        return cls(
            task=task,
            task_id=written.task_id,
            entries=tuple(entries),
            path=written.path,
            warnings=warnings,
            day=day,
        )


class TaskWrite(Protocol):
    """A write object of one task, as a `TaskReceipt` reads it."""

    @property
    def source(self) -> Path:
        """The source directory."""

    @property
    def task_id(self) -> str:
        """The id that the write gave the task, or found on it."""

    @property
    def path(self) -> Path:
        """The list file of the task."""

    @property
    def warnings(self) -> tuple[str, ...]:
        """The warnings of the write."""


@dataclass(frozen=True)
class ListReceipt:
    """The outcome of a write that names one list.

    Parameters
    ----------
    path : Path
        The file of the list.
    warnings : tuple[str, ...]
        The warnings of the write, one line each.
    """

    path: Path
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class BackfillReceipt:
    """The outcome of a backfill.

    Parameters
    ----------
    stamped : dict[str, int]
        The count of the stamped tasks of each changed list, by the name
        of its file, in name order. Empty when no task lacked an add date.
    warnings : tuple[str, ...]
        The warnings of the write, one line each.
    """

    stamped: dict[str, int]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class SourceReceipt:
    """The outcome of an initialization, which has no warning.

    Parameters
    ----------
    path : Path
        The directory, resolved.
    created : bool
        Whether this call made it a source. False for a directory that was
        one before, which stays as it is.
    """

    path: Path
    created: bool
