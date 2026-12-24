"""The id that a write gives to a task without one."""

from ..journal import UPDATED_EVENT
from ..parser import TaskNode
from .changeset import Event
from .task_event import TaskEvent


class IdAssignment:
    """The `TaskUpdated` that records an id given to a task with none."""

    def __init__(self, node: TaskNode, task_id: str, list_name: str) -> None:
        self.node = node
        self.task_id = task_id
        self.list_name = list_name

    @property
    def event(self) -> Event:
        """The new id against nothing, on the stream it names."""
        return TaskEvent(
            UPDATED_EVENT,
            self.task_id,
            self.node,
            self.list_name,
            delta={'ID': [None, self.task_id]},
        ).event
