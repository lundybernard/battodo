"""The changes that a supplied edit makes to one task."""

from collections.abc import Mapping
from typing import Any, Protocol

from ..parser import TaskNode, TodoDocument, join_description
from ..supplied import SuppliedEdit


class TaskEdit:
    """A supplied edit against the task that it changes.

    A value the task holds is no change (ADR 0028). Each value is read
    before the task is compared with it, and the task only where a value
    is named. The fields come first: where one is named, a refusal of the
    task comes before one of the title or the description.
    """

    def __init__(self, supplied: SuppliedEdit, task: 'EditedTask') -> None:
        self._supplied = supplied
        self._task = task

    @property
    def fields(self) -> dict[str, str | None]:
        """The named fields that change the task, read, a cleared one None.

        Raises
        ------
        ValueError
            A supplied value does not read.
        """
        return {
            name: value
            for name, value in self._supplied.changed.items()
                if self._changes(name, value)
        }  # fmt: skip

    def _changes(self, name: str, value: str | None) -> bool:
        """Whether `value` changes the field `name` of the task.

        A clear of a field the task does not carry, or carries empty, is
        no change.
        """
        held = self._held(name)
        if value is None:
            return bool(held)
        return value != held

    def _held(self, name: str) -> str | None:
        """The field `name` as the task line holds it, or None without it."""
        return self._task.node.fields.get(name)

    @property
    def empty(self) -> bool:
        """Whether no field, title or description changes the task.

        Raises
        ------
        ValueError
            A field does not read, the title holds a line break, or a
            description line is refused, checked in that order.
        """
        # All three are read. An `or` stops at the first change, and leaves
        # a refused value after it unread.
        return [self.fields, self._title, self._description] == [
            {},
            None,
            None,
        ]

    @property
    def _title(self) -> str | None:
        """The named title where it changes the task, or None.

        The list reads a title back without its outer spaces, so they are
        no change.
        """
        if self._supplied.checked_title is None:
            return None
        if self._supplied.checked_title.strip() == self._task.node.title:
            return None
        return self._supplied.checked_title

    @property
    def _description(self) -> list[str] | None:
        """The named description lines where they change the task, or None."""
        if self._supplied.checked_description is None:
            return None
        if (
            self._supplied.checked_description
            == self._task.node.description_lines
        ):
            return None
        return self._supplied.checked_description

    def apply(
        self,
        doc: TodoDocument,
        fields: Mapping[str, str | None],
    ) -> None:
        """Write `fields`, the title and the description to `doc`.

        Parameters
        ----------
        doc : TodoDocument
            A list that holds the task on the line where the task reads it.
        fields : Mapping[str, str | None]
            The fields to set on the task line, in order. None clears one.

        Raises
        ------
        ValueError
            The title holds a line break, or a description line is refused.
        """
        # A title can hold a field, and a field set after the title
        # replaces that one.
        doc.set_fields(self._task.node.raw_index, fields)
        if self._title is not None:
            doc.set_title(self._task.node.raw_index, self._title)
        if self._description is not None:
            doc.set_description(self._task.node, self._description)

    def delta(
        self,
        fields: Mapping[str, str | None],
        list_change: tuple[str, str] | None,
    ) -> dict[str, list[Any]]:
        """Each value that the write changes, against the one it replaces.

        Parameters
        ----------
        fields : Mapping[str, str | None]
            The fields set on the task line, in order.
        list_change : tuple[str, str] | None
            The name of the list that the task leaves and of the one that it
            joins, or None for a task that stays. The two can be equal.

        Returns
        -------
        dict[str, list[Any]]
            The fields, then the title, then the description, each as the
            old value and the new one. A cleared value stands as None, and
            an empty field of the task as `""`. The list goes last, where
            the task joins another one.

        Raises
        ------
        ValueError
            The title holds a line break, or a description line is refused.
        """
        moved = {} if list_change is None else {'list': [*list_change]}
        return {
            **self._task.node.field_delta(fields),
            **self._title_delta,
            **self._description_delta,
            **moved,
        }

    @property
    def _title_delta(self) -> dict[str, list[Any]]:
        """The title that changes the task, against the one it replaces."""
        if self._title is None:
            return {}
        return {'title': [self._task.node.title, self._title]}

    @property
    def _description_delta(self) -> dict[str, list[Any]]:
        """The description that changes the task, against the one it replaces.

        A cleared description stands as None.
        """
        if self._description is None:
            return {}
        return {
            'description': [
                self._task.node.description,
                join_description(self._description),
            ]
        }


class EditedTask(Protocol):
    """What an edit reads of its task."""

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it, looked up when read."""
