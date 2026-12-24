"""Lay out the state of a list as the text of its file (ADR 0009)."""

from .parser import DESCRIPTION_INDENT
from .projection import ListState, TaskState

# SCHEMA.md indents every level by two spaces.
SUBTASK_INDENT = 2


class ListText:
    """The text of one list file, laid out from the state of the list."""

    def __init__(self, state: ListState) -> None:
        self._state = state

    @property
    def text(self) -> str:
        """The header, the lines of each task, then the footer."""
        return '\n'.join(
            [*self._state.header, *self._task_lines, *self._state.footer]
        )

    @property
    def _task_lines(self) -> list[str]:
        """The lines of each top-level task, in the order of the list."""
        return [
            line
            for task in self._state.children
            for line in TaskText(task, 0).lines
        ]  # fmt: skip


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
        return [self._line, *self._description_lines, *self._subtask_lines]

    @property
    def _line(self) -> str:
        """The checkbox, the title, then the fields in their order."""
        return f'{self._indent}- [{self._mark}] {self._body}'

    @property
    def _indent(self) -> str:
        """The indent of the task line."""
        return ' ' * (self._depth * SUBTASK_INDENT)

    @property
    def _mark(self) -> str:
        """The mark in the checkbox: an x for a closed task."""
        return 'x' if self._state.done else ' '

    @property
    def _body(self) -> str:
        """The title and the fields, without a space for an empty title."""
        return ' '.join([self._state.title, *self._fields]).strip()

    @property
    def _fields(self) -> list[str]:
        """Each field as the list spells it, in the order of the task."""
        return [
            f'[{name}:{value}]' for name, value in self._state.fields.items()
        ]

    @property
    def _description_lines(self) -> list[str]:
        """The description, one line each, or none without one."""
        if self._state.description is None:
            return []
        return [
            f'{self._description_indent}{line}'
            for line in self._state.description.split('\n')
        ]

    @property
    def _description_indent(self) -> str:
        """The indent of a description line, under the title."""
        return self._indent + ' ' * DESCRIPTION_INDENT

    @property
    def _subtask_lines(self) -> list[str]:
        """The lines of each subtask, one level deeper."""
        return [
            line
            for task in self._state.children
            for line in TaskText(task, self._depth + 1).lines
        ]  # fmt: skip
