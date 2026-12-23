"""The lines that an add writes for a new task."""

from typing import Any

from ..parser import TaskNode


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
        raise NotImplementedError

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
        raise NotImplementedError

    @property
    def _checked_title(self) -> str:
        """The title, whole on its task line."""
        raise NotImplementedError

    @property
    def _description_lines(self) -> list[str]:
        """The lines of the description, read; none if none is given."""
        raise NotImplementedError

    @property
    def node(self) -> TaskNode:
        """The block alone in an open section, as the parser reads it."""
        raise NotImplementedError

    @property
    def delta(self) -> dict[str, list[Any]]:
        """Each field in `fields`, against nothing.

        A field that only the title holds is not in it.
        """
        raise NotImplementedError
