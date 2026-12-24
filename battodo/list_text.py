"""Lay out the state of a list as the text of its file (ADR 0009)."""

from .projection import ListState, TaskState


class ListText:
    """The text of one list file, laid out from the state of the list."""

    def __init__(self, state: ListState) -> None:
        self._state = state

    @property
    def text(self) -> str:
        """The header, the lines of each task, then the footer."""
        raise NotImplementedError

    @property
    def _task_lines(self) -> list[str]:
        """The lines of each top-level task, in the order of the list."""
        raise NotImplementedError


class TaskText:
    """The lines of one task and of each task below it.

    `depth` counts the tasks above the task.
    """

    def __init__(self, state: TaskState, depth: int) -> None:
        self._state = state
        self._depth = depth

    @property
    def lines(self) -> list[str]:
        """The task line, the description lines, then each subtask."""
        raise NotImplementedError

    @property
    def _line(self) -> str:
        """The checkbox, the title, then the fields in their order."""
        raise NotImplementedError

    @property
    def _description_lines(self) -> list[str]:
        """The description, one line each, or none without one."""
        raise NotImplementedError

    @property
    def _subtask_lines(self) -> list[str]:
        """The lines of each subtask, one level deeper."""
        raise NotImplementedError
