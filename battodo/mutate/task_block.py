"""The lines that an add writes for a new task."""

from typing import Any

from ..parser import OPEN_HEADING, TaskNode, TodoDocument
from ..supplied import SuppliedDescription, SuppliedTitle


class TaskBlock:
    """A new task as its list holds it: the task line, then its description.

    `fields` holds the fields to set, the id included. They go on the task
    line in their order, but one that the title already holds is replaced
    where it stands. `indent` is the space before the box.
    """

    def __init__(
        self,
        title: str,
        fields: dict[str, str],
        description: str | None = None,
        indent: str = '',
    ) -> None:
        self._raw_title = title
        self._fields = fields
        self._raw_description = description
        self._indent = indent

    @property
    def entry(self) -> str:
        """The task line.

        Raises
        ------
        ValueError
            `lines` refuses the title or a description line.
        """
        return self.lines[0]

    @property
    def lines(self) -> list[str]:
        """The task line and its description lines.

        The title is read before the description.

        Raises
        ------
        ValueError
            The title holds a line break, or a description line is
            refused.
        """
        doc = TodoDocument(f'{self._indent}- [ ] {self._checked_title}')
        # The title can hold a field. `set_fields` replaces it there, and
        # a joined text would hold it twice.
        doc.set_fields(0, self._fields)
        doc.insert_description(0, self._description_lines)
        return doc.lines

    @property
    def _checked_title(self) -> str:
        """The title, whole on its task line."""
        return SuppliedTitle(self._raw_title).checked

    @property
    def _description_lines(self) -> list[str]:
        """The lines of the description, read; none if none is given."""
        return SuppliedDescription(self._raw_description or '').lines

    @property
    def node(self) -> TaskNode:
        """The block alone in an open section, as the parser reads it.

        The event of an add records this state, because a new task has no
        prior one. The block is as written, so the event records the
        file, not the intent.

        Raises
        ------
        ValueError
            `lines` refuses the title or a description line.
        """
        return TodoDocument('\n'.join([OPEN_HEADING, *self.lines])).tasks[0]

    @property
    def delta(self) -> dict[str, list[Any]]:
        """Each field in `fields`, against nothing.

        A field that only the title holds is not in it.
        """
        return {name: [None, value] for name, value in self._fields.items()}
