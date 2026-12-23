"""The changes that a supplied edit makes to one task."""

from collections.abc import Mapping
from typing import Any, Protocol

from ..parser import TaskNode, TodoDocument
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
        raise NotImplementedError

    def _changes(self, name: str, value: str | None) -> bool:
        """Whether `value` changes the field `name` of the task.

        A clear of a field the task does not carry, or carries empty, is
        no change.
        """
        raise NotImplementedError

    def _held(self, name: str) -> str | None:
        """The field `name` as the task line holds it, or None without it."""
        raise NotImplementedError

    @property
    def empty(self) -> bool:
        """Whether no field, title or description changes the task.

        Raises
        ------
        ValueError
            A field does not read, the title holds a line break, or a
            description line is refused, checked in that order.
        """
        raise NotImplementedError

    @property
    def _title(self) -> str | None:
        """The named title where it changes the task, or None.

        The list reads a title back without its outer spaces, so they are
        no change.
        """
        raise NotImplementedError

    @property
    def _description(self) -> list[str] | None:
        """The named description lines where they change the task, or None."""
        raise NotImplementedError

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
        """
        raise NotImplementedError

    def delta(
        self,
        fields: Mapping[str, str | None],
    ) -> dict[str, list[Any]]:
        """Each value that `apply` writes, against the one it replaces.

        Parameters
        ----------
        fields : Mapping[str, str | None]
            The fields set on the task line, in order.

        Returns
        -------
        dict[str, list[Any]]
            The fields, then the title, then the description, each as the
            old value and the new one. A cleared value stands as None, and
            an empty field of the task as `""`.
        """
        raise NotImplementedError

    @property
    def _title_delta(self) -> dict[str, list[Any]]:
        """The title that changes the task, against the one it replaces."""
        raise NotImplementedError

    @property
    def _description_delta(self) -> dict[str, list[Any]]:
        """The description that changes the task, against the one it replaces.

        A cleared description stands as None.
        """
        raise NotImplementedError


class EditedTask(Protocol):
    """What an edit reads of its task."""

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it, looked up when read."""
