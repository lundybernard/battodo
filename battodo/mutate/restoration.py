"""The list that a closed task comes back to, before the task opens."""

from datetime import tzinfo
from functools import cached_property
from pathlib import Path
from typing import Any

from ..history import StreamSelection, TaskStream
from ..lists import TodoList
from ..parser import TaskNode, TodoDocument
from ..task import Task
from .recorded_task import RecordedTask


class Restoration:
    """The lines of a closed task in a list, still closed.

    A list can still hold the line of a closed subtask, and that list
    stays as it is. Otherwise the block of the top-level task, as its last
    snapshot records it, goes last in the open section of the list. The
    lists and the journal are the ones that the source of `task` holds.
    """

    def __init__(
        self, task: Task, zone: tzinfo | None, list_name: str | None
    ) -> None:
        self._task = task
        self._zone = zone
        self._list_name = list_name

    @property
    def text(self) -> str:
        """The list with the lines of the task in it.

        Raises
        ------
        ValueError
            The selector names several closed tasks, or no list and no
            record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        raise NotImplementedError

    @cached_property
    def _document(self) -> TodoDocument:
        """The list with the task: as read where it holds the closed line.

        Otherwise the recorded block goes last in its open section.
        Cached: a reopen reads its tasks many times, and each build parses
        the whole list and lays out the block again.
        """
        raise NotImplementedError

    @property
    def _target(self) -> TodoList:
        """The list the task opens in, as the source read it.

        The list that holds the line of a subtask. Otherwise the list
        named, or else the one the task left. An empty name names none.
        """
        raise NotImplementedError

    @property
    def _holder(self) -> TodoList | None:
        """The first list that holds the closed line of a subtask, or None."""
        raise NotImplementedError

    @property
    def _recorded_task(self) -> RecordedTask:
        """The record as the lines of a list."""
        raise NotImplementedError

    @property
    def list_left(self) -> str:
        """The list the task was in before the reopen, by its name.

        The parent of a subtask can move after the subtask closes. The
        list is then the one that the parent moved to.

        Raises
        ------
        ValueError
            The selector names several closed tasks, or no list and no
            record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        """
        raise NotImplementedError

    @cached_property
    def stream(self) -> TaskStream:
        """The closed stream the selector names.

        Cached: each search builds every stream of the journal, and the
        search for the record reads the stream once per closed task.

        Raises
        ------
        ValueError
            The selector names several closed tasks.
        SelectionError
            The selector names no closed task.
        """
        raise NotImplementedError

    @property
    def _snapshot(self) -> dict[str, Any]:
        """The top-level task as its record holds it."""
        raise NotImplementedError

    @property
    def _fields(self) -> dict[str, str]:
        """The fields of the snapshot, with the id of its stream.

        A task that has no `[ID:]` takes it.
        """
        raise NotImplementedError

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
        raise NotImplementedError

    @property
    def _selection(self) -> StreamSelection:
        """The closed streams, and the selector that names one."""
        raise NotImplementedError

    @cached_property
    def _records(self) -> list[TaskStream]:
        """Each closed top-level stream whose snapshot holds the subtask.

        In journal order. Cached: each search builds every stream of the
        journal, and reads each closed snapshot down to its last step.
        """
        raise NotImplementedError

    @property
    def _parent(self) -> str:
        """The parent of a subtask: its `[ID:]`, or else its path."""
        raise NotImplementedError

    @property
    def _closed_streams(self) -> list[TaskStream]:
        """Each stream whose task is closed now, in journal order."""
        raise NotImplementedError

    @property
    def _parent_path(self) -> str:
        """The path of the parent, as the last event of a subtask has it."""
        raise NotImplementedError

    @property
    def _streams(self) -> list[TaskStream]:
        """Every stream of the journal of the source."""
        raise NotImplementedError

    @property
    def _last_payload(self) -> dict[str, Any]:
        """The payload of the last event of the task's own."""
        raise NotImplementedError

    @property
    def path(self) -> Path:
        """The file of the list the task opens in.

        Raises
        ------
        ValueError
            The selector names several closed tasks, or no list is named,
            and no list and no record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        raise NotImplementedError

    @property
    def node(self) -> TaskNode:
        """The task in the restored list.

        Raises
        ------
        ValueError
            The selector names several closed tasks, or no list and no
            record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        raise NotImplementedError

    @property
    def ancestry(self) -> list[TaskNode]:
        """The task and every task above it, outermost first.

        Of two tasks with one id, the shallowest.

        Raises
        ------
        ValueError
            The selector names several closed tasks, or no list and no
            record holds the line of a subtask.
        SelectionError
            The selector names no closed task.
        ListError
            The list named, or else the one the task left, is not a
            discovered list.
        """
        raise NotImplementedError
