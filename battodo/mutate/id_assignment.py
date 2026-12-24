"""The id that a write gives to a task without one."""

from ..journal import UPDATED_EVENT
from ..parser import TaskNode
from .changeset import Event


class IdAssignment:
    """The `TaskUpdated` that records an id given to a task with none."""

    def __init__(self, node: TaskNode, task_id: str, list_name: str) -> None:
        self.node = node
        self.task_id = task_id
        self.list_name = list_name

    @property
    def event(self) -> Event:
        """The new id against nothing, on the stream it names."""
        payload = {
            'delta': {'ID': [None, self.task_id]},
            'snapshot': self.node.listed_snapshot(self.list_name),
        }
        return Event(UPDATED_EVENT, f'task/{self.task_id}', payload)
