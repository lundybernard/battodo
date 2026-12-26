"""The write that opens a closed task again."""

from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from ..author import Author
from ..journal import UPDATED_EVENT, Event
from ..parser import Ancestry, TodoDocument
from ..supplied import SuppliedEdit
from .changeset import Changeset
from .restoration import Restoration
from .task_edit import TaskEdit
from .task_event import TaskEvent
from .task_id import TaskId
from .task_reference import TaskReference


class Reopen:
    """The reopen of a closed task, named by its stream in the journal.

    A completion or a scratch closes a task (ADR 0025). The task comes
    back open, with the fields, the title and the description the reopen
    names. A top-level task comes back last in the open section of its
    list, as its stream in the journal leaves it, each child
    checked off. A closed subtask opens where its line stands, or comes
    back with the record of its top-level task, and each closed task
    above it opens too.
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

    def require_id(self) -> None:
        """Refuse a selector that is not the id of exactly one closed line.

        Raises
        ------
        RefusalError, SelectionError, ListError
            As `Restoration.require_id` raises them.
        """
        self._restoration.require_id()

    def write(self, author: Author) -> None:
        """Write the list and its events.

        Raises
        ------
        RefusalError, SelectionError, ListError
            As `lists` raises them, before the first write.
        """
        self.warnings = Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list, by its path.

        The text is read first, so its refusals come first.

        Raises
        ------
        RefusalError
            A supplied value is refused, the journal has an unreadable
            line, the selector names several closed tasks, a subtask is
            given a list or a field only the top-level task carries, no
            list and no record holds the line of a subtask, or the title
            or a description line is refused.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        text = self._text
        return {self.path: text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source read it, by its path."""
        return {self.path: self._task.source.named(self.path.stem).text}

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self._task.source.path

    @property
    def path(self) -> Path:
        """The list the task opens in.

        The list that holds the line of a subtask. Otherwise the list
        named, or else the one in the record.

        Raises
        ------
        RefusalError
            The journal has an unreadable line, the selector names
            several closed tasks, or no list is named, and no list and no
            record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one in the record, is not a
            discovered list.
        """
        return self._restoration.path

    @property
    def task_id(self) -> str:
        """The id of the task that the reopen names, from its stream."""
        return self._restoration.stream.task_id

    @cached_property
    def _restoration(self) -> Restoration:
        """The closed task in its list.

        Cached: it holds the closed task that it found, and a new one
        searches the journal again.
        """
        return Restoration(self._task, self._supplied.list_name)

    @property
    def _text(self) -> str:
        """The list with the task open in it."""
        return self._document.text

    @property
    def _document(self) -> TodoDocument:
        """The restored list: each closed task of the chain open.

        The task the reopen names takes its fields, title and
        description.
        """
        # Read first: a refused field value comes before a refused change of
        # a subtask.
        fields = self._edit.fields
        self._refuse_nested_changes()
        doc = TodoDocument(self._restoration.text)
        for index, task_id in self._task_ids.items():
            doc.mark_open(index)
            task_id.stamp(doc)
        self._edit.apply(doc, fields)
        return doc

    @property
    def _edit(self) -> TaskEdit:
        """The changes to the task, which the restoration looks up."""
        return TaskEdit(self._supplied, self._restoration)

    def _refuse_nested_changes(self) -> None:
        """Refuse a list, or a field the top-level task owns, on a subtask."""
        if self._restoration.stream.nested:
            self._supplied.refuse_nested(self._restoration.stream.title)

    @cached_property
    def _task_ids(self) -> dict[int, TaskId]:
        """The id of each task the reopen opens, by its line.

        A task with no id takes a new one. `_document` and `events` both
        read the ids in the order of `_opened`, so the new ones are drawn
        in that order. Cached: a new id is drawn at random, so every read
        names one.
        """
        return {
            ancestry.node.raw_index: TaskId(self._task.source, ancestry.node)
            for ancestry in self._opened
        }

    @property
    def _opened(self) -> list[Ancestry]:
        """The ancestry of each task the reopen opens, outermost first.

        With `with_subtasks`, each closed subtask below the task follows.
        """
        if not self._with_subtasks:
            return self._closed_chain
        return [*self._closed_chain, *self._subtasks]

    @property
    def _closed_chain(self) -> list[Ancestry]:
        """The ancestry of the task and of each closed task above it."""
        return [
            Ancestry(self._restoration.ancestry[:depth])
            for depth, task in enumerate(self._restoration.ancestry, start=1)
                if task.done
        ]  # fmt: skip

    @property
    def _subtasks(self) -> list[Ancestry]:
        """The ancestry of each closed subtask below the task, in file order.

        Each runs from the top-level task down.
        """
        return [
            Ancestry(self._restoration.ancestry + below)
            for child in self._restoration.node.children
            for below in child.ancestries
                if below[-1].done
        ]  # fmt: skip

    @property
    def entry(self) -> str:
        """The task line as written.

        Raises
        ------
        RefusalError, SelectionError, ListError
            As `lists` raises them.
        """
        return self._document.lines[self._restoration.node.raw_index]

    @property
    def events(self) -> list['Event']:
        """One `TaskUpdated` per task the reopen opens, outermost first.

        The event of the task the reopen names carries its changes and
        its attributes. Every event carries the day given.

        Raises
        ------
        RefusalError
            The journal has an unreadable line, the selector names
            several closed tasks, no list and no record holds the line of
            a subtask, a supplied value is refused, or the title or a
            description line is refused.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        return [
            OpenedTask(
                ancestry,
                self._task_ids[ancestry.node.raw_index],
                self._restoration.list_left,
                self._delta if self._is_named(ancestry) else None,
                self._attrs if self._is_named(ancestry) else None,
                self._day,
            ).event
            for ancestry in self._opened
        ]

    def _is_named(self, ancestry: Ancestry) -> bool:
        """Whether `ancestry` ends at the task the reopen names."""
        return ancestry.node.raw_index == self._restoration.node.raw_index

    @property
    def _delta(self) -> dict[str, list[Any]]:
        """Each value the reopen writes against the one it replaced."""
        return self._edit.delta(self._edit.fields, self._list_change)

    @property
    def _list_change(self) -> tuple[str, str] | None:
        """The list the task left and the one it joins, by name, or None.

        The list it left is known by its name alone, so equal names are no
        change.
        """
        if self._restoration.list_left == self.path.stem:
            return None
        return self._restoration.list_left, self.path.stem


class OpenedTask:
    """One task a reopen opens, as its `TaskUpdated` records it.

    `task_id` names its stream. A task with no `[ID:]` takes it on the
    same event. `list_name` is the list the task was in before the
    reopen. `delta` and `attrs` hold the changes and the attributes of
    the task the reopen names, and None for every other task.
    `day` is the day given for the reopen.
    """

    def __init__(
        self,
        ancestry: Ancestry,
        task_id: TaskId,
        list_name: str,
        delta: dict[str, list[Any]] | None = None,
        attrs: dict[str, str] | None = None,
        day: date | None = None,
    ) -> None:
        self._ancestry = ancestry
        self._task_id = task_id
        self._list_name = list_name
        self._raw_delta = delta
        self._attrs = attrs
        self._day = day

    @property
    def event(self) -> Event:
        """The opening, the task as it was, and where a subtask sits."""
        return TaskEvent(
            UPDATED_EVENT,
            self._task_id.value,
            self._ancestry.node,
            self._list_name,
            delta=self._delta,
            path=self._ancestry.nested_path,
            attrs=self._attrs,
            day=self._day,
        ).event

    @property
    def _delta(self) -> dict[str, list[Any]]:
        """The changes given, the id a task with none takes, the opening."""
        return {
            **(self._raw_delta or {}),
            **self._task_id.delta,
            'done': [True, False],
        }
