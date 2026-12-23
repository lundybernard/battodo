"""The write that edits a task or moves it to another list."""

from functools import cached_property
from pathlib import Path
from typing import Any

from ..journal import UPDATED_EVENT
from ..lists import TodoList
from ..parser import Ancestry, TaskNode, TodoDocument
from ..supplied import SuppliedEdit
from ..task import Task
from .changeset import Changeset, Event
from .task_event import TaskEvent
from .task_id import TaskId


class Update:
    """The update of a task: the named fields, title, description, list.

    Only what the update names is written; the rest of the task, and
    every other line of the file, stays as it was. A task with no `[ID:]` is
    given one, so the caller can name it by id from here on. A top-level
    task that `list_name` moves takes its whole block, last in the open
    section of that list.
    """

    def __init__(
        self,
        task: Task,
        fields: dict[str, str],
        title: str | None = None,
        description: str | None = None,
        attrs: dict[str, str] | None = None,
        list_name: str | None = None,
        with_subtasks: bool = False,
    ) -> None:
        self.task = task
        self.fields = fields
        self.title = title
        self.description = description
        self.attrs = attrs
        self.list_name = list_name
        self.with_subtasks = with_subtasks

    def write(self) -> None:
        """Write the list, its log records and its events."""
        Changeset.from_mutation(self).write()

    @property
    def lists(self) -> dict[Path, str]:
        """The text of each list the update writes, by its path.

        A move writes the list the task leaves and the list it joins.
        """
        text = self.text
        if not self.moved:
            return {self.task.path: text}
        return {self.task.path: text, self.path: self.joined.text}

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self.task.source.path

    @property
    def path(self) -> Path:
        """The list file that holds the task once it is written.

        The list `list_name` names, or else the list of the task.

        Raises
        ------
        ListError
            `list_name` names no discovered list.
        """
        return self._target.path

    @property
    def _target(self) -> TodoList:
        """The list that holds the task once it is written, as read."""
        return self.task.source.named(self._target_name)

    @property
    def _target_name(self) -> str:
        """The name the update gives, or else the name of the task's list."""
        if self.list_name is None:
            return self.task.path.stem
        return self.list_name

    @property
    def moved(self) -> bool:
        """Whether the task moves to another list."""
        return self.path != self.task.path

    @property
    def text(self) -> str:
        """The list with the task rewritten, or without it once it moves.

        Raises
        ------
        ValueError
            Nothing named changes the task, or a supplied value does not
            read.
        SelectionError
            The selector does not name exactly one open task.
        ValueError
            A subtask is given a field only the top-level task carries
            or a list, the title holds a line break, or a description
            line is refused.
        ListError
            `list_name` names no discovered list.
        """
        document = self.document
        if self.moved:
            document.drop(self.rewritten.block)
        return document.text

    @property
    def document(self) -> TodoDocument:
        """The task's list, its line rewritten.

        A description given replaces the task's description lines.
        """
        written = self.written
        index = self.node.raw_index
        doc = TodoDocument(self.task.doc.text)
        doc.set_fields(index, written)
        if self.new_title is not None:
            doc.set_title(index, self.new_title)
        new_description = self.new_description
        if new_description is not None:
            doc.set_description(self.node, new_description)
        return doc

    @cached_property
    def rewritten(self) -> TaskNode:
        """The task as the rewritten list reads it.

        Cached: the list is rewritten the same way on every read.
        """
        index = self.node.raw_index
        rewritten = TodoDocument(self.document.text)
        return next(
            task
            for task in rewritten.tasks
                if task.raw_index == index
        )  # fmt: skip

    @property
    def block(self) -> list[str]:
        """Every line the rewritten task owns, in file order."""
        lines = self.document.lines
        return [lines[index] for index in sorted(self.rewritten.block)]

    @property
    def joined(self) -> TodoDocument:
        """The list the task moves to, its block last in the open section.

        Raises
        ------
        ListError
            `list_name` names no discovered list.
        """
        doc = TodoDocument(self._target.text)
        for line in self.block:
            doc.append_open(line)
        return doc

    @property
    def written(self) -> dict[str, str | None]:
        """The fields written: the named ones, then an id if none."""
        checked = self.checked
        if self._task_id.new:
            return {**checked, 'ID': self._task_id.value}
        return checked

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it.

        Raises
        ------
        ValueError
            A subtask is given a list or a field only the top-level
            task carries.
        """
        node = self.task.node
        if self.nested:
            if self.list_name is not None:
                raise ValueError(
                    f'{node.title!r} is a subtask: --list moves a '
                    'top-level task, and its subtasks with it'
                )
            self.edit.refuse_root_fields()
        return node

    @property
    def new_title(self) -> str | None:
        """The title that changes the task, or None.

        The title is read before the task, and the task only where a
        title is named.

        Raises
        ------
        ValueError
            The title holds a line break.
        """
        edit = self.edit
        if edit.checked_title is None:
            return None
        return edit.new_title(self.node)

    @property
    def new_description(self) -> list[str] | None:
        """The description lines that change the task, or None.

        The description is read before the task, and the task only where
        a description is named.

        Raises
        ------
        ValueError
            A description line is refused.
        """
        edit = self.edit
        if edit.checked_description is None:
            return None
        return edit.new_description(self.node)

    @property
    def checked(self) -> dict[str, str | None]:
        """The named fields that change the task, read, a cleared one None.

        Raises
        ------
        ValueError
            The update asks for the subtasks of a reopen, no field, title
            or description changes the task and no list moves it, or a
            supplied value does not read.
        """
        if self.with_subtasks:
            raise ValueError(
                f'{self.task.selector!r} names an open task: '
                '--with-subtasks reopens a closed task and its subtasks'
            )
        changes = self.changes
        new_title, new_description = self.new_title, self.new_description
        moved = self.list_name is not None and self.moved
        if (
            not changes
            and new_title is None
            and new_description is None
            and not moved
        ):
            raise ValueError(
                'nothing to update: name a field, a title, a description '
                'or a list'
            )
        return changes

    @property
    def changes(self) -> dict[str, str | None]:
        """The named fields that change the task, before any refusal.

        The values are read before the task, and the task only where a
        field is named.

        Raises
        ------
        ValueError
            A supplied value does not read.
        """
        edit = self.edit
        if not edit.changed:
            return {}
        return edit.changes(self.node)

    @property
    def edit(self) -> 'SuppliedEdit':
        """The named fields, title and description, read against the day.

        The day is the day of the task.
        """
        return SuppliedEdit(
            self.fields,
            self.title,
            self.description,
            self.task.today,
        )

    @cached_property
    def _task_id(self) -> TaskId:
        """The task's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return TaskId(self.node)

    @property
    def nested(self) -> bool:
        """Whether the task is a subtask, at any depth."""
        return self.ancestry.nested

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self.document.lines[self.node.raw_index]

    @property
    def events(self) -> list['Event']:
        """One `TaskUpdated`, on the stream of the task.

        A move names the list the task leaves.
        """
        return [
            TaskEvent(
                UPDATED_EVENT,
                self._task_id.value,
                self.node,
                self.task.path.stem,
                delta=self.delta,
                path=self.ancestry.nested_path,
                attrs=self.attrs,
            ).event
        ]

    @property
    def delta(self) -> dict[str, list[Any]]:
        """Each value written against the one it replaced.

        The delta of an edit records each field as the line held it, so a
        new id stands against the `""` of an empty `[ID:]`.
        """
        delta = self.edit.delta(self.node, self.written)
        if self.moved:
            delta['list'] = [self.task.path.stem, self.path.stem]
        return delta

    @property
    def ancestry(self) -> Ancestry:
        """The task and every task above it."""
        return Ancestry(self.task.ancestry)
