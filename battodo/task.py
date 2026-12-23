"""The one task a command names.

`Task` holds the open task a selector reaches: its list file, the
parsed document and its ancestry, all from one read of the source. It
also holds the zone of the clock and the command's day: the day a
completion is logged under, or the day an item is ranked for. A write
object in `mutate` is built on a `Task` that `lib` builds, and an `Item`
builds its own.

Each verb of a `Task` builds its write object, writes it, and returns it,
so the caller reads from it what was written.
"""

from datetime import date, datetime, tzinfo
from functools import cached_property
from pathlib import Path

from batconf import Configuration

from .lists import TodoSource
from .mutate import (
    Annotation,
    Completion,
    SubtaskAddition,
)
from .parser import TaskNode, TodoDocument, parse_date
from .selector import TaskSelection


def _completion_day(given: str | None, now: datetime) -> date:
    """The day a completion is logged under.

    Raises
    ------
    ValueError
        `given` is not an ISO date.
    """
    if given is None:
        return now.date()
    day = parse_date(given)
    if day is None:
        raise ValueError(f'completion date must be an ISO date, not {given!r}')
    return day


class Task:
    """One open task, selected from the source directory."""

    def __init__(
        self,
        source: TodoSource,
        selector: str,
        today: date,
        zone: tzinfo | None,
    ) -> None:
        self.source = source
        self.selector = selector
        self.today = today
        self.zone = zone

    @classmethod
    def from_config(
        cls,
        conf: Configuration,
        now: datetime,
        *,
        selector: str,
        date: str | None = None,
    ) -> 'Task':
        """Build a task from a resolved configuration and its inputs.

        The clock answers for a `date` of None, and gives the zone.

        Raises
        ------
        ValueError
            `date` is not an ISO date. Raised before anything is
            written.
        """
        return cls(
            TodoSource.from_config(conf),
            selector,
            _completion_day(date, now),
            now.tzinfo,
        )

    def add_subtask(
        self,
        list_name: str,
        title: str,
        fields: dict[str, str],
        description: str | None = None,
        attrs: dict[str, str] | None = None,
    ) -> SubtaskAddition:
        """Write a new subtask, last in the block of the task.

        Parameters
        ----------
        list_name : str
            The name of the list that holds the task.
        title : str
            The title of the subtask.
        fields : dict[str, str]
            The fields of the subtask, by name.
        description : str or None
            The description of the subtask, one description line per
            line.
        attrs : dict[str, str] or None
            The attributes of the add, by key.

        Returns
        -------
        SubtaskAddition
            The add as written. Its `entry` is the subtask line, and its
            `path` the list file.

        Raises
        ------
        ListError
            `list_name` names no list.
        SelectionError
            The selector does not name exactly one open task.
        ValueError
            A field is one that only a top-level task carries, or does
            not read, the task is in another list, the title holds a line
            break, or a description line is refused. Each refusal is
            raised before anything is written.
        """
        addition = SubtaskAddition(
            self,
            list_name,
            title,
            fields,
            description,
            attrs,
        )
        addition.write()
        return addition

    def annotate(self, attrs: dict[str, str]) -> Annotation:
        """Write a note on the task: its attributes, on their own event.

        Parameters
        ----------
        attrs : dict[str, str]
            The attributes of the note, by key.

        Returns
        -------
        Annotation
            The note as written. Its `entry` is the task line, and its
            `path` the list file.

        Raises
        ------
        ValueError
            The note carries no attribute.
        SelectionError
            The selector does not name exactly one open task. Each
            refusal is raised before anything is written.
        """
        annotation = Annotation(self, attrs)
        annotation.write()
        return annotation

    def complete(
        self,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
    ) -> Completion:
        """Write the close of the task: its completion, or its scratch.

        Parameters
        ----------
        attrs : dict[str, str] or None
            The attributes of the close, by key.
        scratched : bool
            Whether the close abandons the task without completing it.

        Returns
        -------
        Completion
            The close as written. Its `entries` are the log records.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        RepeatError
            A completed recurring task carries a `[REPEAT:]` btodo cannot
            read.
        ValueError
            An open subtask below a completed task repeats. Each refusal
            is raised before anything is written.
        """
        completion = Completion(self, attrs, scratched)
        completion.write()
        return completion

    @property
    def path(self) -> Path:
        """The list file that holds the task."""
        return self.selection.record.path

    @property
    def doc(self) -> TodoDocument:
        """The parsed list file that holds the task."""
        return self.selection.record.doc

    @property
    def ancestry(self) -> list[TaskNode]:
        """The task and every task above it, outermost first."""
        return self.selection.record.ancestry

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it."""
        return self.ancestry[-1]

    @cached_property
    def selection(self) -> TaskSelection:
        """The open tasks the selector reaches in the source.

        One selection answers from one read of the source, so every
        property above reads the same document.
        """
        return TaskSelection(self.source, self.selector)
