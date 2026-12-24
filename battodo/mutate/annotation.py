"""The write that records a note on a task."""

from functools import cached_property
from pathlib import Path
from typing import Any

from ..journal import ANNOTATED_EVENT, new_task_id
from ..parser import Ancestry, TaskNode, TodoDocument
from ..task import Task
from .changeset import Changeset, Event
from .id_assignment import IdAssignment


class Annotation:
    """The note on an open task: its attributes on an event of its own.

    The note changes no task state. A task with no `[ID:]` is given one
    first, on an event of its own, so the note has a stream to land on.
    """

    def __init__(self, task: Task, attrs: dict[str, str]) -> None:
        self.task = task
        self.attrs = attrs

    def write(self) -> None:
        """Write the list, its log records and its events."""
        Changeset.from_mutation(self).write()

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list, by its path.

        The text is read first, so its refusals come first.
        """
        text = self.text
        return {self.path: text}

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self.task.source

    @property
    def path(self) -> Path:
        """The list file that holds the task."""
        return self.task.path

    @property
    def text(self) -> str:
        """The list with the task given an id where it carries none.

        Raises
        ------
        ValueError
            The note carries no attribute.
        SelectionError
            The selector does not name exactly one open task.
        """
        return self.document.text

    @property
    def document(self) -> TodoDocument:
        """The task's list, its line stamped with an id where it has none.

        The note is checked before the selector is read.
        """
        self.refuse_empty()
        doc = TodoDocument(self.task.doc.text)
        if self.stamped:
            doc.set_field(self.node.raw_index, 'ID', self.task_id)
        return doc

    def refuse_empty(self) -> None:
        """Refuse a note that carries nothing.

        Raises
        ------
        ValueError
            The note holds no attribute, the key `note` included.
        """
        if not self.attrs:
            raise ValueError('nothing to note: give a note or an attribute')

    @property
    def stamped(self) -> bool:
        """Whether the task is given an id: it carries none.

        An `[ID:]` with nothing in it names no stream, so it counts as
        none.
        """
        return not self.node.task_id

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it."""
        return self.task.node

    @cached_property
    def task_id(self) -> str:
        """The task's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return self.node.task_id or new_task_id()

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self.document.lines[self.node.raw_index]

    @property
    def entries(self) -> list[str]:
        """None: a note logs no completed-log record."""
        return []

    @property
    def events(self) -> list['Event']:
        """The task's stamp if it has no id, then one `TaskAnnotated`."""
        event = Event(ANNOTATED_EVENT, f'task/{self.task_id}', self.payload)
        return [self.stamp, event] if self.stamped else [event]

    @property
    def stamp(self) -> 'Event':
        """The `TaskUpdated` that records the task's new id."""
        return IdAssignment(self.node, self.task_id, self.path.stem).event

    @property
    def payload(self) -> dict[str, Any]:
        """The task, where a subtask sits, and the attributes.

        No delta: a note changes nothing in the task.
        """
        snapshot = self.node.listed_snapshot(self.path.stem)
        payload: dict[str, Any] = {'snapshot': snapshot}
        if self.nested:
            payload['ancestry'] = self.ancestry.path
        payload['attrs'] = self.attrs
        return payload

    @property
    def nested(self) -> bool:
        """Whether the task is a subtask, at any depth."""
        return self.ancestry.nested

    @property
    def ancestry(self) -> Ancestry:
        """The task and every task above it."""
        return Ancestry(self.task.ancestry)
