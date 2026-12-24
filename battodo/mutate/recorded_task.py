"""The lines of a closed task, from its snapshot in the journal."""

from typing import Any

from ..parser import DESCRIPTION_INDENT
from .addition import SUBTASK_INDENT


class RecordedTask:
    """A task as a snapshot records it, closed, as the lines of a list.

    `depth` counts the levels above the task. Each child snapshot comes
    back one level deeper, closed too.
    """

    def __init__(self, snapshot: dict[str, Any], depth: int) -> None:
        self._snapshot = snapshot
        self._depth = depth

    @property
    def lines(self) -> list[str]:
        """The task line, its description lines, then each child's."""
        return [
            self._line,
            *self._description_lines,
            *(
                line
                for child in self._children
                for line in child.lines
            ),
        ]  # fmt: skip

    @property
    def _line(self) -> str:
        """The task line, checked off, its fields in recorded order."""
        return f'{self._indent}- [x] {self._body}'

    @property
    def _indent(self) -> str:
        """The indent of the task line."""
        return ' ' * (self._depth * SUBTASK_INDENT)

    @property
    def _body(self) -> str:
        """The title and the fields, without a space for an empty title."""
        return f'{self._snapshot["title"]}{self._fields}'.strip()

    @property
    def _fields(self) -> str:
        """The recorded fields, each after a space."""
        return ''.join(
            f' [{name}:{value}]'
            for name, value in self._snapshot['fields'].items()
        )

    @property
    def _description_lines(self) -> list[str]:
        """The description lines, under the title."""
        if not self._description:
            return []
        return [
            f'{self._description_indent}{line}'
            for line in self._description.split('\n')
        ]

    @property
    def _description(self) -> str | None:
        """The recorded description, or None without one."""
        return self._snapshot.get('description')

    @property
    def _description_indent(self) -> str:
        """The indent of each description line."""
        return self._indent + ' ' * DESCRIPTION_INDENT

    @property
    def _children(self) -> list['RecordedTask']:
        """Each child the snapshot records, one level deeper."""
        return [
            RecordedTask(child, self._depth + 1)
            for child in self._snapshot.get('children', [])
        ]

    @property
    def ids(self) -> set[str]:
        """The id of the task and of each task below it that has one."""
        return self._own_ids.union(*(child.ids for child in self._children))

    @property
    def _own_ids(self) -> set[str]:
        """The id of the task alone, or no id. An empty `[ID:]` is none."""
        if not self._snapshot['fields'].get('ID'):
            return set()
        return {self._snapshot['fields']['ID']}
