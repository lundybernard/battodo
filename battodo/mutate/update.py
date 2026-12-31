"""The write that edits a task or moves it to another list."""

from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from ..author import Author
from ..journal import UPDATED_EVENT, Event
from ..lists import TodoList
from ..parser import Ancestry, TaskNode, TodoDocument
from ..refusal import OpenTaskError, RefusalError
from ..supplied import SuppliedEdit
from .changeset import Changeset
from .task_edit import TaskEdit
from .task_event import TaskEvent
from .task_id import TaskId
from .task_reference import TaskReference


class Update:
    """The update of a task: the named fields, title, description, list.

    An update that changes nothing records its attributes (ADR 0063).
    Only what the update names is written; the rest of the task, and
    every other line of the file, stays as it was. A task with no `[ID:]` is
    given one, so the caller can name it by id from here on. A top-level
    task that moves takes its whole block, last in the open section of
    the list named.
    """

    def __init__(
        self,
        task: TaskReference,
        supplied: SuppliedEdit,
        attrs: dict[str, str] | None = None,
        with_subtasks: bool = False,
        day: date | None = None,
    ) -> None:
        self._task = task
        self._supplied = supplied
        self._attrs = attrs
        self._with_subtasks = with_subtasks
        self._day = day
        self.warnings: tuple[str, ...] = ()

    def write(self, author: Author) -> None:
        """Write the list, its log records and its events.

        Raises
        ------
        RefusalError, SelectionError, ListError
            As `lists` raises them, before the first write.
        """
        self.warnings = Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The text of each list the update writes, by its path.

        A move writes the list the task leaves and the list it joins. The
        text is read first, so its refusals come first.

        Raises
        ------
        RefusalError
            The update asks for the subtasks of a reopen, nothing named
            changes the task and no attribute is given, or a supplied
            value is refused.
        SelectionError
            The selector does not name exactly one open task.
        RefusalError
            A subtask is given a field only the top-level task carries
            or a list, or the title or a description line is refused.
        ListError
            The list named is not a discovered list.
        """
        text = self._text
        if not self._moved:
            return {self._task.path: text}
        return {self._task.path: text, self.path: self._joined.text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of each list as the source read it, by its path.

        An update that moves no task has one list, so both keys are equal.
        """
        return {
            self._task.path: self._task.doc.text,
            self.path: self._target.text,
        }

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self._task.source.path

    @property
    def path(self) -> Path:
        """The list file that holds the task once it is written.

        The list named, or else the list of the task.

        Raises
        ------
        SelectionError
            No list is named, and the selector does not name exactly one
            open task.
        ListError
            The list named is not a discovered list.
        """
        return self._target.path

    @property
    def task_id(self) -> str:
        """The id of the task, a new one included."""
        return self._task_id.value

    @property
    def _target(self) -> TodoList:
        """The list that holds the task once it is written, as read."""
        return self._task.source.named(self._target_name)

    @property
    def _target_name(self) -> str:
        """The name the update gives, or else the name of the task's list."""
        if self._supplied.list_name is None:
            return self._task.path.stem
        return self._supplied.list_name

    @property
    def _moved(self) -> bool:
        """Whether the task moves to another list.

        The task is read only where a list is named, so an update that
        names nothing is refused before the selector is read.
        """
        if self._supplied.list_name is None:
            return False
        return self.path != self._task.path

    @property
    def _text(self) -> str:
        """The list with the task rewritten, or without it once it moves."""
        document = self._document
        if self._moved:
            document.drop(self._rewritten.block)
        return document.text

    @property
    def _document(self) -> TodoDocument:
        """The task's list, the task rewritten."""
        # Read first: a refused field value comes before a refusal of the
        # selector.
        written = self._written
        doc = TodoDocument(self._task.doc.text)
        self._edit.apply(doc, written)
        return doc

    @property
    def _rewritten(self) -> TaskNode:
        """The task as the rewritten list reads it."""
        return next(
            task
            for task in TodoDocument(self._document.text).tasks
                if task.raw_index == self.node.raw_index
        )  # fmt: skip

    @property
    def _joined(self) -> TodoDocument:
        """The list the task moves to, its block last in the open section."""
        doc = TodoDocument(self._target.text)
        for line in self._block:
            doc.append_open(line)
        return doc

    @property
    def _block(self) -> list[str]:
        """Every line the rewritten task owns, in file order."""
        # Read once: each read of `_document` builds the list again.
        lines = self._document.lines
        return [lines[index] for index in sorted(self._rewritten.block)]

    @property
    def _written(self) -> dict[str, str | None]:
        """The fields written: the named ones, then an id if none.

        The named fields are read first, so their refusals come first.
        """
        return {**self._checked, **self._id_field}

    @property
    def _edit(self) -> TaskEdit:
        """The changes to the task, which `node` looks up."""
        return TaskEdit(self._supplied, self)

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        RefusalError
            A subtask is given a list or a field only the top-level
            task carries.
        """
        if self._ancestry.nested:
            self._supplied.refuse_nested(self._ancestry.node.title)
        return self._ancestry.node

    @property
    def _checked(self) -> dict[str, str | None]:
        """The named fields that change the task, read, a cleared one None."""
        if self._with_subtasks:
            raise OpenTaskError(self._task.selector)
        # Both are read. An `and` stops at an edit that changes the task, and
        # leaves an unknown list unread.
        if all([self._edit.empty, not self._moved]) and not self._attrs:
            raise RefusalError(self._no_change)
        return self._edit.fields

    @property
    def _id_field(self) -> dict[str, str]:
        """The new id as the field to write, or no field for a task with one.

        An empty `[ID:]` counts as no id.
        """
        if not self._task_id.new:
            return {}
        return {'ID': self._task_id.value}

    @property
    def _ancestry(self) -> Ancestry:
        """The task and every task above it."""
        return Ancestry(self._task.ancestry)

    @property
    def _no_change(self) -> str:
        """The refusal of an update with nothing to record, by its cause."""
        if self._names_nothing:
            return (
                'nothing to update: name a field, a title, a description, '
                'a list or an attribute'
            )
        return 'nothing to update: the task already holds each given value'

    @cached_property
    def _task_id(self) -> TaskId:
        """The task's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return TaskId(self._task.source, self.node)

    @property
    def _names_nothing(self) -> bool:
        """Whether the update names no field, title, description or list."""
        return [
            self._supplied.changed,
            self._supplied.checked_title,
            self._supplied.checked_description,
            self._supplied.list_name,
        ] == [{}, None, None, None]

    @property
    def entry(self) -> str:
        """The task line as written.

        Raises
        ------
        RefusalError, SelectionError, ListError
            As `lists` raises them.
        """
        return self._document.lines[self.node.raw_index]

    @property
    def events(self) -> list['Event']:
        """One `TaskUpdated`, on the stream of the task.

        A move names the list the task leaves.

        Raises
        ------
        RefusalError, SelectionError, ListError
            As `lists` raises them, those of `node` first.
        """
        return [
            TaskEvent(
                UPDATED_EVENT,
                self._task_id.value,
                self.node,
                self._task.path.stem,
                delta=self._delta,
                path=self._ancestry.nested_path,
                attrs=self._attrs,
                day=self._day,
            ).event
        ]

    @property
    def _delta(self) -> dict[str, list[Any]]:
        """Each value written against the one it replaced.

        The delta of an edit records each field as the line held it, so a
        new id stands against the `""` of an empty `[ID:]`. The fields are
        read before the list, so their refusals come first.
        """
        return self._edit.delta(self._written, self._list_change)

    @property
    def _list_change(self) -> tuple[str, str] | None:
        """The list a move leaves and the one it joins, by name, or None."""
        if not self._moved:
            return None
        return self._task.path.stem, self.path.stem
