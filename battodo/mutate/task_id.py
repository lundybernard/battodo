"""The id that names the stream of a task."""

from functools import cached_property

from ..parser import TaskNode
from .changeset import Event


class TaskId:
    """The id of a task: the one its line carries, or a new one.

    An `[ID:]` with nothing in it names no stream, so it counts as none.
    """

    def __init__(self, node: TaskNode) -> None:
        self._node = node

    @cached_property
    def value(self) -> str:
        """The id.

        Cached: a new id is drawn at random, so every read names one.
        """
        raise NotImplementedError

    @property
    def new(self) -> bool:
        """Whether the task takes a new id: its line carries none."""
        raise NotImplementedError

    def assignment(self, list_name: str) -> Event:
        """The `TaskUpdated` that records a new id, on its own stream.

        The delta holds the id against null, also where the line holds
        an empty `[ID:]`.

        Parameters
        ----------
        list_name : str
            The stem of the list that the event names.

        Returns
        -------
        Event
            The `TaskUpdated`, with that delta.
        """
        raise NotImplementedError
