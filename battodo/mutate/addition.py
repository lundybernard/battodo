"""The writes that add a task or a subtask."""

from datetime import date
from functools import cached_property
from pathlib import Path

from ..journal import ADDED_EVENT, Event
from ..lists import TodoList, TodoSource
from ..parser import TaskNode, TodoDocument
from ..supplied import SuppliedFields
from .changeset import Changeset
from .task_block import TaskBlock
from .task_event import TaskEvent
from .task_id import TaskId
from .task_reference import TaskReference

# SCHEMA.md indents every level by two spaces.
SUBTASK_INDENT = 2


class Addition:
    """The add of a top-level task, last in the open section of a list.

    The line carries only the fields the caller supplied, in SCHEMA.md
    order, then the `[ADDED:]` and `[ID:]` btodo owns. An absent `P`
    means 0 to the parser, so no field is invented.
    """

    def __init__(
        self,
        source: TodoSource,
        list_name: str,
        title: str,
        fields: dict[str, str],
        today: date,
        description: str | None = None,
        attrs: dict[str, str] | None = None,
    ) -> None:
        self._source = source
        self._list_name = list_name
        self._title = title
        self._raw_fields = fields
        self._today = today
        self._description = description
        self._attrs = attrs

    def write(self) -> None:
        """Write the list, its log records and its events."""
        Changeset.from_mutation(self).write()

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list with the task in it, by its path.

        The text is read first, so its refusals come first.

        Raises
        ------
        ListError
            `list_name` names no discovered list.
        ValueError
            A supplied `P`, `LOE`, `DUE`, `REPEAT` or `TAGS` is refused,
            or the title or a description line is refused.
            `RepeatError`, a ValueError, covers a `REPEAT` that gives no
            next date.
        """
        text = self._text
        return {self.path: text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source read it, by its path."""
        return {self.path: self._target.text}

    @property
    def source(self) -> Path:
        """The source directory."""
        return self._source.path

    @property
    def path(self) -> Path:
        """The discovered list whose filename stem is `list_name`.

        Raises
        ------
        ListError
            No discovered list carries that stem.
        """
        return self._target.path

    @property
    def _target(self) -> TodoList:
        """The list that `list_name` names, as the source read it."""
        return self._source.named(self._list_name)

    @property
    def _text(self) -> str:
        """The list with the task in it."""
        return self._document.text

    @property
    def _document(self) -> TodoDocument:
        """The list as read, the task last in its open section.

        Its description lines go under it.
        """
        doc = TodoDocument(self._target.text)
        for line in self._block.lines:
            doc.append_open(line)
        return doc

    @property
    def _block(self) -> TaskBlock:
        """The task line and its description lines, as written."""
        return TaskBlock(self._title, self._written, self._description)

    @property
    def _written(self) -> dict[str, str]:
        """The fields the line carries.

        The supplied fields come first, read and in SCHEMA.md order,
        then the add date and the id.
        """
        return {
            **self._supplied.ordered,
            'ADDED': self._today.isoformat(),
            'ID': self._new_id,
        }

    @property
    def _supplied(self) -> 'SuppliedFields':
        """The supplied fields, read against the add date."""
        return SuppliedFields(self._raw_fields, self._today)

    @cached_property
    def _new_id(self) -> str:
        """A new id. Cached: drawn at random, so every read names one."""
        return self._source.draw_task_id()

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self._block.entry

    @property
    def events(self) -> list['Event']:
        """One `TaskAdded`, on the stream of the new task."""
        return [
            TaskEvent(
                ADDED_EVENT,
                self._new_id,
                self._block.node,
                self.path.stem,
                delta=self._block.delta,
                attrs=self._attrs,
            ).event
        ]


class SubtaskAddition:
    """The add of a subtask, last in its parent's block, one level deeper.

    Indentation is the file's only statement of the relation; the
    `TaskAdded` payload names the parent by id. A parent with no `[ID:]`
    is stamped first, on an event of its own.
    """

    def __init__(
        self,
        parent: TaskReference,
        list_name: str,
        title: str,
        fields: dict[str, str],
        description: str | None = None,
        attrs: dict[str, str] | None = None,
    ) -> None:
        self._parent = parent
        self._list_name = list_name
        self._title = title
        self._raw_fields = fields
        self._description = description
        self._attrs = attrs

    def write(self) -> None:
        """Write the list, its log records and its events."""
        Changeset.from_mutation(self).write()

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list with the subtask in it, by its path.

        The text is read first, so its refusals come first.

        Raises
        ------
        ListError
            `list_name` names no discovered list.
        ValueError
            `fields` names a field only the top-level task carries, or a
            supplied value is refused.
        SelectionError
            The parent's selector does not name exactly one open task.
        ValueError
            The parent is a task in another list, or the title or a
            description line is refused.
        """
        text = self._text
        return {self.path: text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source read it, by its path."""
        return {self.path: self._parent.doc.text}

    @property
    def source(self) -> Path:
        """The source directory of the parent."""
        return self._parent.source.path

    @property
    def path(self) -> Path:
        """The discovered list whose filename stem is `list_name`.

        Raises
        ------
        ListError
            No discovered list carries that stem.
        """
        return self._parent.source.named(self._list_name).path

    @property
    def _text(self) -> str:
        """The list with the subtask in it."""
        return self._document.text

    @property
    def _document(self) -> TodoDocument:
        """The parent's list: the parent stamped, the subtask added.

        The subtask's description lines go under it.

        The checks run in the order `lists` gives them: the list, then
        the fields, then the parent.
        """
        # `_block` reads the fields before it reads the parent, so a
        # refused field comes before the refusals of the parent.
        path, block = self.path, self._block
        if self._parent.path != path:
            raise ValueError(
                f'{self._parent.selector!r} names a task in '
                f'{self._parent.path.name}, not {path.name}'
            )
        doc = TodoDocument(self._parent.doc.text)
        self._parent_id.stamp(doc)
        for index, line in enumerate(block.lines, start=self._index):
            doc.insert(index, line)
        return doc

    @property
    def _block(self) -> TaskBlock:
        """The subtask line and its description lines, as written.

        The fields are read before the indent, which reads the parent.
        """
        return TaskBlock(
            self._title,
            self._written,
            self._description,
            self._indent,
        )

    @property
    def _written(self) -> dict[str, str]:
        """The fields the subtask line carries.

        The supplied fields come first, read and in SCHEMA.md order,
        then the id. No `[ADDED:]` is stamped: rank reads the add date,
        and only a top-level task is ranked.
        """
        self._supplied.refuse_root_fields()
        return {**self._supplied.ordered, 'ID': self._new_id}

    @property
    def _supplied(self) -> 'SuppliedFields':
        """The supplied fields, read against the day of the parent."""
        return SuppliedFields(self._raw_fields, self._parent.today)

    @cached_property
    def _parent_id(self) -> TaskId:
        """The parent's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return TaskId(self._parent.source, self._parent_node)

    @property
    def _parent_node(self) -> TaskNode:
        """The parent as the parser reads it."""
        return self._parent.node

    @property
    def _index(self) -> int:
        """Where the subtask lands: after every line the parent owns."""
        return max(self._parent_node.block) + 1

    @property
    def _indent(self) -> str:
        """The indent of the subtask: one level deeper than the parent."""
        return ' ' * (self._parent_node.indent + SUBTASK_INDENT)

    @cached_property
    def _new_id(self) -> str:
        """A new id. Cached: drawn at random, so every read names one."""
        return self._parent.source.draw_task_id()

    @property
    def entry(self) -> str:
        """The subtask line as written."""
        return self._block.entry

    @property
    def events(self) -> list['Event']:
        """The parent's stamp if it has one, then one `TaskAdded`."""
        if self._parent_id.new:
            return [self._stamp, self._added]
        return [self._added]

    @property
    def _stamp(self) -> 'Event':
        """The `TaskUpdated` that records the parent's new id."""
        return self._parent_id.assignment(self.path.stem)

    @property
    def _added(self) -> 'Event':
        """The `TaskAdded`, on the stream of the subtask.

        It names the parent by id and carries the attributes.
        """
        return TaskEvent(
            ADDED_EVENT,
            self._new_id,
            self._block.node,
            self.path.stem,
            delta=self._block.delta,
            attrs=self._attrs,
            details={'parent': self._parent_id.value},
        ).event
