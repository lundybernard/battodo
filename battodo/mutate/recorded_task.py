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
        self.snapshot = snapshot
        self.depth = depth

    @property
    def lines(self) -> list[str]:
        """The task line, its description lines, then each child's."""
        return [
            self.line,
            *self.description_lines,
            *(
                line
                for child in self.children
                for line in child.lines
            ),
        ]  # fmt: skip

    @property
    def line(self) -> str:
        """The task line, checked off, its fields in recorded order."""
        fields = ''.join(
            f' [{name}:{value}]'
            for name, value in self.snapshot['fields'].items()
        )
        return f'{self.indent}- [x] {self.snapshot["title"]}{fields}'

    @property
    def indent(self) -> str:
        """The indent of the task line."""
        return ' ' * (self.depth * SUBTASK_INDENT)

    @property
    def description_lines(self) -> list[str]:
        """The description lines, under the title."""
        description = self.snapshot.get('description')
        if not description:
            return []
        lead = self.indent + ' ' * DESCRIPTION_INDENT
        return [f'{lead}{line}' for line in description.split('\n')]

    @property
    def children(self) -> list['RecordedTask']:
        """Each child the snapshot records, one level deeper."""
        return [
            RecordedTask(child, self.depth + 1)
            for child in self.snapshot.get('children', [])
        ]

    @property
    def ids(self) -> set[str]:
        """The id of the task and of each task below it that has one."""
        own = self.snapshot['fields'].get('ID')
        found = {own} if own else set()
        for child in self.children:
            found |= child.ids
        return found
