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

from .author import Author
from .lists import TodoSource
from .mutate import (
    Annotation,
    Completion,
    LastSubtask,
    Reopen,
    SubtaskAddition,
    Update,
)
from .parser import TaskNode, TodoDocument
from .selector import TaskRecord, TaskSelection
from .supplied import SuppliedDay, SuppliedEdit


class Task:
    """One task, selected from the source directory.

    `selection` holds each open task that the selector reaches. `reopen`
    reads the selector as the name of a closed task. Each other verb and
    property reads the one open task.

    A `Task` takes one write, and a caller builds a new `Task` for the
    next one. A `Task` reads its selection once, so a second verb does
    not see what the first one wrote. It refuses the list that the first
    one changed.

    With `refuse_closed`, the id of a closed task refuses, also where the
    title of an open task holds that id.
    """

    def __init__(
        self,
        source: TodoSource,
        selector: str,
        today: date,
        zone: tzinfo | None,
        *,
        refuse_closed: bool = False,
    ) -> None:
        self.source = source
        self.selector = selector
        self.today = today
        self.zone = zone
        self._refuse_closed = refuse_closed

    @classmethod
    def from_config(
        cls,
        conf: Configuration,
        now: datetime,
        *,
        selector: str,
        date: str | None = None,
        refuse_closed: bool = False,
    ) -> 'Task':
        """Build a task from a resolved configuration and its inputs.

        The clock answers for a `date` of None, and gives the zone.

        Raises
        ------
        RefusalError
            `date` is not an ISO date. Raised before anything is
            written.
        """
        return cls(
            TodoSource.from_config(conf),
            selector,
            SuppliedDay('completion date', date).checked or now.date(),
            now.tzinfo,
            refuse_closed=refuse_closed,
        )

    def add_subtask(
        self,
        title: str,
        fields: dict[str, str],
        description: str | None = None,
        attrs: dict[str, str] | None = None,
        *,
        author: Author,
    ) -> SubtaskAddition:
        """Write a new subtask, last in the block of the task.

        Parameters
        ----------
        title : str
            The title of the subtask.
        fields : dict[str, str]
            The fields of the subtask, by name.
        description : str or None
            The description of the subtask, one description line per
            line.
        attrs : dict[str, str] or None
            The attributes of the add, by key.
        author : Author
            Whom each event names.

        Returns
        -------
        SubtaskAddition
            The add as written. Its `entry` is the subtask line, and its
            `path` the list file.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        RefusalError
            A field, the title or a description line is refused. Each
            refusal is raised before anything is written.
        """
        addition = SubtaskAddition(
            self,
            title,
            fields,
            description,
            attrs,
        )
        addition.write(author)
        return addition

    def annotate(
        self,
        attrs: dict[str, str],
        day: date | None = None,
        *,
        author: Author,
    ) -> Annotation:
        """Write a note on the task: its attributes, on their own event.

        Parameters
        ----------
        attrs : dict[str, str]
            The attributes of the note, by key.
        day : date or None
            The day that the note is for, where the caller gives one.
        author : Author
            Whom each event names.

        Returns
        -------
        Annotation
            The note as written. Its `entry` is the task line, and its
            `path` the list file.

        Raises
        ------
        RefusalError
            The note carries no attribute.
        SelectionError
            The selector does not name exactly one open task. Each
            refusal is raised before anything is written.
        """
        annotation = Annotation(self, attrs, day)
        annotation.write(author)
        return annotation

    def complete(
        self,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
        last_subtask: LastSubtask = 'finish',
        *,
        author: Author,
    ) -> Completion:
        """Write the close of the task: its completion, or its scratch.

        Parameters
        ----------
        attrs : dict[str, str] or None
            The attributes of the close, by key.
        scratched : bool
            Whether the close abandons the task without completing it.
        last_subtask : LastSubtask
            Whether to write or to refuse the close of a subtask that
            also completes its top-level task.
        author : Author
            Whom each event names.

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
        RefusalError
            An open subtask below a completed task repeats. Each refusal
            is raised before anything is written.
        LastSubtaskError
            `last_subtask` is 'refuse', and the close of the subtask also
            completes its top-level task.
        """
        completion = Completion(self, attrs, scratched, last_subtask)
        completion.write(author)
        return completion

    def update(
        self,
        edit: SuppliedEdit,
        attrs: dict[str, str] | None = None,
        with_subtasks: bool = False,
        day: date | None = None,
        *,
        author: Author,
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
        day : date or None
            The day that the change is for, where the caller gives one.
        author : Author
            Whom each event names.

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
        RefusalError
            `with_subtasks` is set, the edit changes nothing and no
            attribute is given, a field is refused, the title or a
            description line is refused, or the task cannot take the
            edit. Each refusal is raised before anything is written.
        """
        update = Update(self, edit, attrs, with_subtasks, day)
        update.write(author)
        return update

    def reopen(
        self,
        edit: SuppliedEdit,
        attrs: dict[str, str] | None = None,
        with_subtasks: bool = False,
        day: date | None = None,
        exact_id: bool = False,
        *,
        author: Author,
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
        day : date or None
            The day that the reopen is for, where the caller gives one.
        exact_id : bool
            Whether the selector must be the exact id of the closed task.
            A part of a title then does not count (ADR 0048).
        author : Author
            Whom each event names.

        Returns
        -------
        Reopen
            The reopen as written. Its `entry` is the task line, and its
            `path` the list file.

        Raises
        ------
        SelectionError
            The selector names no closed task. With `exact_id`, no closed
            task has it as its id, or more than one closed line holds the
            id of a task that would open.
        ListError
            The edit names a list that does not exist, or names none and
            the list that the task left does not exist.
        RefusalError
            The journal has an unreadable line, the selector names
            several closed tasks, a field is refused, the title or a
            description line is refused, the task cannot take the edit,
            or no list and no record holds the line of a subtask. Each
            refusal is raised before anything is written.
        """
        reopen = Reopen(self, edit, attrs, with_subtasks, day)
        if exact_id:
            raise NotImplementedError
        reopen.write(author)
        return reopen

    @property
    def path(self) -> Path:
        """The list file that holds the task."""
        return self._record.path

    @cached_property
    def _record(self) -> TaskRecord:
        """The one open task the selector names.

        Cached: each search for a known task builds every stream of the
        journal.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task, or it is the
            id of a closed task and `refuse_closed` is set.
        """
        if (
            self._refuse_closed
            and not self.selection.has_open_id
            and self._known
        ):
            self.selection.require_id()
        return self.selection.record

    @property
    def _known(self) -> bool:
        """Whether the selector is the id of a checked-off or recorded task.

        A list can hold a checked-off task that no event records. The
        journal can hold a subtask without a close, which left its list
        with its parent.
        """
        return (
            self.selection.checked_off
            or f'task/{self.selector}' in self.source.journal.streams
        )

    @property
    def doc(self) -> TodoDocument:
        """The parsed list file that holds the task."""
        return self._record.doc

    @property
    def ancestry(self) -> list[TaskNode]:
        """The task and every task above it, outermost first."""
        return self._record.ancestry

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
