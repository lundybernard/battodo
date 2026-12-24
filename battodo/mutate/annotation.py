"""The write that records a note on a task."""

from functools import cached_property
from pathlib import Path

from ..journal import ANNOTATED_EVENT
from ..parser import Ancestry, TaskNode, TodoDocument
from ..task import Task
from .changeset import Changeset, Event
from .task_event import TaskEvent
from .task_id import TaskId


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
        return self.task.source.path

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
        if self._task_id.new:
            doc.set_field(self.node.raw_index, 'ID', self._task_id.value)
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

    @cached_property
    def _task_id(self) -> TaskId:
        """The task's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return TaskId(self.node)

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it."""
        return self.task.node

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self.document.lines[self.node.raw_index]

    @property
    def events(self) -> list['Event']:
        """The task's stamp if it has no id, then one `TaskAnnotated`."""
        if self._task_id.new:
            return [self._stamp, self._note]
        return [self._note]

    @property
    def _stamp(self) -> 'Event':
        """The `TaskUpdated` that records the task's new id."""
        return self._task_id.assignment(self.path.stem)

    @property
    def _note(self) -> 'Event':
        """The `TaskAnnotated`: the task, where a subtask sits, the note.

        No delta: a note changes nothing in the task.
        """
        return TaskEvent(
            ANNOTATED_EVENT,
            self._task_id.value,
            self.node,
            self.path.stem,
            path=self.ancestry.nested_path,
            attrs=self.attrs,
        ).event

    @property
    def ancestry(self) -> Ancestry:
        """The task and every task above it."""
        return Ancestry(self.task.ancestry)
