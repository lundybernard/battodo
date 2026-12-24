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
    Reopen,
    SubtaskAddition,
    Update,
)
from .parser import TaskNode, TodoDocument, parse_date
from .selector import TaskSelection
from .supplied import SuppliedEdit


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
    """One task, selected from the source directory.

    `selection` holds each open task that the selector reaches. `reopen`
    reads the selector as the name of a closed task. Each other verb and
    property reads the one open task.

    A `Task` takes one write, and a caller builds a new `Task` for the
    next one. A `Task` reads its selection once, so a second verb does
    not see what the first one wrote, and can drop it from the list file
    without an error.
    """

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
            A field is one that only a top-level task carries, or is
            refused, the task is in another list, the title holds a line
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
            read, or one whose next date passes the year 9999.
        ValueError
            An open subtask below a completed task repeats. Each refusal
            is raised before anything is written.
        """
        completion = Completion(self, attrs, scratched)
        completion.write()
        return completion

    def update(
        self,
        edit: SuppliedEdit,
        attrs: dict[str, str] | None = None,
        with_subtasks: bool = False,
    ) -> Update:
        """Write an edit of the open task, or its move to another list.

        A closed task stays closed: `reopen` opens it.

        Parameters
        ----------
        edit : SuppliedEdit
            The fields, the title, the description and the list to write.
        attrs : dict[str, str] or None
            The attributes of the update, by key.
        with_subtasks : bool
            Whether to open the closed subtasks too, which an open task
            refuses.

        Returns
        -------
        Update
            The update as written. Its `entry` is the task line, and its
            `path` the list file.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        ListError
            The edit names a list that does not exist.
        ValueError
            `with_subtasks` is set, the edit changes nothing, a field
            is refused, the title holds a line break, a description
            line is refused, or the task cannot take the edit. Each
            refusal is raised before anything is written.
        """
        update = Update(self, edit, attrs, with_subtasks)
        update.write()
        return update

    def reopen(
        self,
        edit: SuppliedEdit,
        attrs: dict[str, str] | None = None,
        with_subtasks: bool = False,
    ) -> Reopen:
        """Open the closed task again, with the edit written to it.

        Call this verb only when `selection` holds no open task: the verb
        does not check. A top-level task that the journal holds closed
        and its list holds open gets a second line with the same id.

        Parameters
        ----------
        edit : SuppliedEdit
            The fields, the title, the description and the list to write.
            An edit that names nothing opens the task as it was.
        attrs : dict[str, str] or None
            The attributes of the reopen, by key.
        with_subtasks : bool
            Whether to open each closed subtask below the task too.

        Returns
        -------
        Reopen
            The reopen as written. Its `entry` is the task line, and its
            `path` the list file.

        Raises
        ------
        SelectionError
            The selector names no closed task.
        ListError
            The edit names a list that does not exist, or names none and
            the list that the task left does not exist.
        ValueError
            The selector names several closed tasks, a field is
            refused, the title holds a line break, a description line is
            refused, the task cannot take the edit, or no list and no
            record holds the line of a subtask. Each refusal is raised
            before anything is written.
        """
        reopen = Reopen(self, edit, attrs, with_subtasks)
        reopen.write()
        return reopen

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
