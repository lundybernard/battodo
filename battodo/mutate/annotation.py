"""The write that records a note on a task."""

from datetime import date
from functools import cached_property
from pathlib import Path

from ..author import Author
from ..journal import ANNOTATED_EVENT, Event
from ..parser import Ancestry, TaskNode, TodoDocument
from ..refusal import RefusalError
from .changeset import Changeset
from .task_event import TaskEvent
from .task_id import TaskId
from .task_reference import TaskReference


class Annotation:
    """The note on an open task: its attributes on an event of its own.

    The note changes no task state. A task with no `[ID:]` is given one
    first, on an event of its own, so the note has a stream to land on.
    """

    def __init__(
        self,
        task: TaskReference,
        attrs: dict[str, str],
        day: date | None = None,
    ) -> None:
        self._task = task
        self._attrs = attrs
        self._day = day
        self.warnings: tuple[str, ...] = ()

    def write(self, author: Author) -> None:
        """Write the list, its log records and its events."""
        self.warnings = Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list, by its path.

        A task with no id is given one. The text is read first, so its
        refusals come first.

        Raises
        ------
        RefusalError
            The note carries no attribute.
        SelectionError
            The selector does not name exactly one open task.
        """
        text = self._text
        return {self.path: text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source read it, by its path."""
        return {self.path: self._task.doc.text}

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self._task.source.path

    @property
    def path(self) -> Path:
        """The list file that holds the task."""
        return self._task.path

    @property
    def task_id(self) -> str:
        """The id of the task, a new one included."""
        return self._task_id.value

    @property
    def _text(self) -> str:
        """The list with the task given an id where it carries none."""
        return self._document.text

    @property
    def _document(self) -> TodoDocument:
        """The task's list, its line stamped with an id where it has none.

        The note is checked before the selector is read.
        """
        self._refuse_empty()
        doc = TodoDocument(self._task.doc.text)
        self._task_id.stamp(doc)
        return doc

    def _refuse_empty(self) -> None:
        """Refuse a note with no attribute, the key `note` included."""
        if not self._attrs:
            raise RefusalError('nothing to note: give a note or an attribute')

    @cached_property
    def _task_id(self) -> TaskId:
        """The task's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return TaskId(self._task.source, self._node)

    @property
    def _node(self) -> TaskNode:
        """The task as the parser reads it."""
        return self._task.node

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self._document.lines[self._node.raw_index]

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
            self._node,
            self.path.stem,
            path=self._ancestry.nested_path,
            attrs=self._attrs,
            day=self._day,
        ).event

    @property
    def _ancestry(self) -> Ancestry:
        """The task and every task above it."""
        return Ancestry(self._task.ancestry)
