"""The list that a closed task comes back to, before the task opens."""

from functools import cached_property
from pathlib import Path
from typing import Any

from ..history import StreamSelection, TaskStream
from ..journal import Journal
from ..lists import TodoList
from ..parser import ANCESTRY_SEPARATOR, TaskNode, TodoDocument
from ..selector import SelectionError
from .recorded_task import RecordedTask
from .task_reference import TaskReference


class Restoration:
    """The lines of a closed task in a list, still closed.

    A list can still hold the line of a closed subtask, and that list
    stays as it is. Otherwise the block of the top-level task, as its last
    snapshot records it, goes last in the open section of the list. The
    lists and the journal are the ones that the source of `task` holds.
    """

    def __init__(self, task: TaskReference, list_name: str | None) -> None:
        self._task = task
        self._list_name = list_name

    @property
    def text(self) -> str:
        """The list with the lines of the task in it.

        Raises
        ------
        ValueError
            The journal has an unreadable line, the selector names
            several closed tasks, or no list and no record holds the
            line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        return self._document.text

    @cached_property
    def _document(self) -> TodoDocument:
        """The list with the task: as read where it holds the closed line.

        Otherwise the recorded block goes last in its open section.
        Cached: a reopen reads its tasks many times, and each build parses
        the whole list and lays out the block again.
        """
        doc = TodoDocument(self._target.text)
        if self._holder is not None:
            return doc
        for line in self._recorded_task.lines:
            doc.append_open(line)
        return doc

    @property
    def _target(self) -> TodoList:
        """The list the task opens in, as the source read it.

        The list that holds the line of a subtask. Otherwise the list
        named, or else the one the task left. An empty name names none.
        """
        if self._holder is not None:
            return self._holder
        return self._task.source.named(self._list_name or self.list_left)

    @property
    def _holder(self) -> TodoList | None:
        """The first list that holds the closed line of a subtask, or None."""
        if not self.stream.nested:
            return None
        return next(
            (
                todo
                for todo in self._task.source.lists
                for ancestry in todo.document.ancestries
                    if ancestry[-1].done
                    and ancestry[-1].task_id == self.stream.task_id
            ),
            None,
        )  # fmt: skip

    @property
    def _recorded_task(self) -> RecordedTask:
        """The record as the lines of a list."""
        return RecordedTask({**self._snapshot, 'fields': self._fields}, 0)

    @property
    def list_left(self) -> str:
        """The list the task was in before the reopen, by its name.

        The parent of a subtask can move after the subtask closes. The
        list is then the one that the parent moved to.

        Raises
        ------
        ValueError
            The journal has an unreadable line, the selector names
            several closed tasks, or no list and no record holds the
            line of a subtask.
        SelectionError
            The selector names no closed task.
        """
        if self._holder is not None:
            return self._holder.name
        return self._record.list_name

    @cached_property
    def stream(self) -> TaskStream:
        """The closed stream the selector names.

        Cached: each search builds every stream of the journal, and the
        search for the record reads the stream once per closed task.

        Raises
        ------
        ValueError
            The journal has an unreadable line, or the selector names
            several closed tasks.
        SelectionError
            The selector names no closed task.
        """
        if not self._selection.candidates:
            raise SelectionError(
                f'no open task matches {self._task.selector!r}'
            )
        return self._selection.stream

    @property
    def _snapshot(self) -> dict[str, Any]:
        """The top-level task as its record holds it."""
        return self._record.snapshot or {}

    @property
    def _fields(self) -> dict[str, str]:
        """The fields of the snapshot, with the id of its stream.

        A task that has no `[ID:]` takes it.
        """
        if self._snapshot['fields'].get('ID'):
            return self._snapshot['fields']
        return {**self._snapshot['fields'], 'ID': self._record.task_id}

    @property
    def _record(self) -> TaskStream:
        """The closed top-level stream whose snapshot holds the task.

        The stream itself for a top-level task. Of several records, the
        last.

        Raises
        ------
        ValueError
            No record holds the line of a subtask. The refusal names the
            parent.
        """
        if not self.stream.nested:
            return self.stream
        if not self._records:
            raise ValueError(
                f'{self.stream.title!r} is a subtask of {self._parent}, and '
                'no list and no record of a closed task holds its line'
            )
        return self._records[-1]

    @property
    def _selection(self) -> StreamSelection:
        """The closed streams, and the selector that names one."""
        return StreamSelection(self._closed_streams, self._task.selector)

    @cached_property
    def _records(self) -> list[TaskStream]:
        """Each closed top-level stream whose snapshot holds the subtask.

        In journal order. Cached: each search builds every stream of the
        journal, and reads each closed snapshot down to its last step.
        """
        return [
            record
            for record in self._closed_streams
                if not record.nested and record.snapshot
                and self.stream.task_id in RecordedTask(record.snapshot, 0).ids
        ]  # fmt: skip

    @property
    def _parent(self) -> str:
        """The parent of a subtask: its `[ID:]`, or else its path."""
        if self.stream.parent_id:
            return f'[ID:{self.stream.parent_id}]'
        return repr(self._parent_path)

    @property
    def _closed_streams(self) -> list[TaskStream]:
        """Each stream whose task is closed now, in journal order."""
        return [
            stream
            for stream in self._streams
                if stream.closed
        ]  # fmt: skip

    @property
    def _parent_path(self) -> str:
        """The path of the parent, as the last event of a subtask has it."""
        return self._last_payload['ancestry'].removesuffix(
            f'{ANCESTRY_SEPARATOR}{self._last_payload["snapshot"]["title"]}'
        )

    @property
    def _streams(self) -> list[TaskStream]:
        """Every stream of the journal of the source.

        Raises
        ------
        ValueError
            The journal has an unreadable line.
        """
        self._refuse_unreadable_lines()
        return [
            TaskStream(stream_id, events, self._task.zone)
            for stream_id, events in self._journal.streams.items()
        ]

    def _refuse_unreadable_lines(self) -> None:
        """Refuse a journal that has an unreadable line.

        The line can hold an event of any task, so no record is certain.
        """
        if not self._journal.unreadable:
            return
        raise ValueError(
            f'no open task matches {self._task.selector!r}; a reopen reads '
            f'the journal, and these lines of {self._journal.path} are '
            f'unreadable: {self._journal.unreadable}'
        )

    @property
    def _journal(self) -> Journal:
        """The journal of the source."""
        return self._task.source.journal

    @property
    def _last_payload(self) -> dict[str, Any]:
        """The payload of the last event of the task's own."""
        return self.stream.own[-1]['payload']

    @property
    def path(self) -> Path:
        """The file of the list the task opens in.

        Raises
        ------
        ValueError
            The journal has an unreadable line, the selector names
            several closed tasks, or no list is named, and no list and no
            record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        return self._target.path

    @property
    def node(self) -> TaskNode:
        """The task in the restored list.

        Raises
        ------
        ValueError
            The journal has an unreadable line, the selector names
            several closed tasks, or no list and no record holds the
            line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        return self.ancestry[-1]

    @property
    def ancestry(self) -> list[TaskNode]:
        """The task and every task above it, outermost first.

        Of two tasks with one id, the shallowest.

        Raises
        ------
        ValueError
            The journal has an unreadable line, the selector names
            several closed tasks, or no list and no record holds the
            line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        return next(
            ancestry
            for ancestry in sorted(self._document.ancestries, key=len)
                if ancestry[-1].task_id == self.stream.task_id
        )  # fmt: skip
