"""The writes that add a task or a subtask."""

from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from ..journal import ADDED_EVENT, new_task_id
from ..parser import OPEN_HEADING, TaskNode, TodoDocument
from ..supplied import SuppliedDescription, SuppliedFields, SuppliedTitle
from ..task import Task
from .changeset import Changeset, Event
from .id_assignment import IdAssignment
from .named_list import NamedList
from .task_event import TaskEvent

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
        source: Path,
        list_name: str,
        title: str,
        fields: dict[str, str],
        today: date,
        description: str | None = None,
        attrs: dict[str, str] | None = None,
    ) -> None:
        self.source = source
        self.list_name = list_name
        self.title = title
        self.fields = fields
        self.today = today
        self.description = description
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

    @cached_property
    def path(self) -> Path:
        """The discovered list whose filename stem is `list_name`.

        Cached: discovery reads every list in the source.

        Raises
        ------
        ListError
            No discovered list carries that stem.
        """
        return NamedList(self.source, self.list_name).path

    @property
    def text(self) -> str:
        """The list with the task in it.

        Raises
        ------
        ListError
            `list_name` names no discovered list.
        ValueError
            A supplied `P`, `LOE`, `DUE` or `REPEAT` does not read, the
            title holds a line break, or a description line is refused.
            `RepeatError`, a ValueError, covers `REPEAT`.
        """
        return self.document.text

    @property
    def document(self) -> TodoDocument:
        """The list as read, the task last in its open section.

        Its description lines go under it.
        """
        doc = TodoDocument(self.parsed.text)
        written = self.written
        title = SuppliedTitle(self.title).checked
        description_lines = self.description_lines
        doc.insert(self.index, f'- [ ] {title}')
        doc.set_fields(self.index, written)
        doc.insert_description(self.index, description_lines)
        return doc

    @cached_property
    def parsed(self) -> TodoDocument:
        """The list as read.

        Cached: one read of the file answers every property.
        """
        return TodoDocument(self.path.read_text())

    @property
    def written(self) -> dict[str, str]:
        """The fields the line carries.

        The supplied fields come first, read and in SCHEMA.md order,
        then the add date and the id.
        """
        return {
            **self.supplied.ordered,
            'ADDED': self.today.isoformat(),
            'ID': self.task_id,
        }

    @property
    def supplied(self) -> 'SuppliedFields':
        """The supplied fields, read against the add date."""
        return SuppliedFields(self.fields, self.today)

    @property
    def description_lines(self) -> list[str]:
        """The lines of the given description, read; none if none is given.

        Raises
        ------
        ValueError
            A description line is refused.
        """
        if self.description is None:
            return []
        return SuppliedDescription(self.description).lines

    @property
    def index(self) -> int:
        """Where the task lands: last in the open section."""
        return self.parsed.open_end

    @cached_property
    def task_id(self) -> str:
        """A new id. Cached: drawn at random, so every read names one."""
        return new_task_id()

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self.document.lines[self.index]

    @property
    def block(self) -> str:
        """The task line and its description lines, as written."""
        end = self.index + 1 + len(self.description_lines)
        return '\n'.join(self.document.lines[self.index : end])

    @property
    def entries(self) -> list[str]:
        """None: an add logs no completed-log record."""
        return []

    @property
    def events(self) -> list['Event']:
        """One `TaskAdded`, on the stream of the new task."""
        return [
            AddedLine(
                self.block,
                self.written,
                self.path.stem,
                self.attrs,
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
        parent: Task,
        list_name: str,
        title: str,
        fields: dict[str, str],
        description: str | None = None,
        attrs: dict[str, str] | None = None,
    ) -> None:
        self.parent = parent
        self.list_name = list_name
        self.title = title
        self.fields = fields
        self.description = description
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
        """The source directory of the parent."""
        return self.parent.source

    @cached_property
    def path(self) -> Path:
        """The discovered list whose filename stem is `list_name`.

        Cached: discovery reads every list in the source.

        Raises
        ------
        ListError
            No discovered list carries that stem.
        """
        return NamedList(self.source, self.list_name).path

    @property
    def text(self) -> str:
        """The list with the subtask in it.

        Raises
        ------
        ListError
            `list_name` names no discovered list.
        ValueError
            `fields` names a field only the top-level task carries, or a
            supplied value does not read.
        SelectionError
            The parent's selector does not name exactly one open task.
        ValueError
            The parent is a task in another list, the title holds a line
            break, or a description line is refused.
        """
        return self.document.text

    @property
    def document(self) -> TodoDocument:
        """The parent's list: the parent stamped, the subtask added.

        The subtask's description lines go under it.

        The checks run in the order `text` lists them: the list, then
        the fields, then the parent.
        """
        path, written = self.path, self.written
        if self.parent.path != path:
            raise ValueError(
                f'{self.parent.selector!r} names a task in '
                f'{self.parent.path.name}, not {path.name}'
            )
        doc = TodoDocument(self.parent.doc.text)
        if self.stamped:
            doc.set_field(self.node.raw_index, 'ID', self.parent_id)
        title = SuppliedTitle(self.title).checked
        description_lines = self.description_lines
        doc.insert(self.index, f'{self.indent}- [ ] {title}')
        doc.set_fields(self.index, written)
        doc.insert_description(self.index, description_lines)
        return doc

    @property
    def written(self) -> dict[str, str]:
        """The fields the subtask line carries.

        The supplied fields come first, read and in SCHEMA.md order,
        then the id. No `[ADDED:]` is stamped: rank reads the add date,
        and only a top-level task is ranked.

        Raises
        ------
        ValueError
            `fields` names a field only the top-level task carries, or a
            supplied value does not read.
        """
        supplied = self.supplied
        supplied.refuse_root_fields()
        return {**supplied.ordered, 'ID': self.task_id}

    @property
    def supplied(self) -> 'SuppliedFields':
        """The supplied fields, read against the day of the parent."""
        return SuppliedFields(self.fields, self.parent.today)

    @property
    def stamped(self) -> bool:
        """Whether the parent is given an id: it carries none.

        An `[ID:]` with nothing in it names no stream, so it counts as
        none.
        """
        return not self.node.task_id

    @property
    def node(self) -> TaskNode:
        """The parent as the parser reads it."""
        return self.parent.node

    @cached_property
    def parent_id(self) -> str:
        """The parent's id, or a new one.

        Cached: a new id is drawn at random, so every read names one.
        """
        return self.node.task_id or new_task_id()

    @property
    def description_lines(self) -> list[str]:
        """The lines of the given description, read; none if none is given.

        Raises
        ------
        ValueError
            A description line is refused.
        """
        if self.description is None:
            return []
        return SuppliedDescription(self.description).lines

    @property
    def index(self) -> int:
        """Where the subtask lands: after every line the parent owns."""
        return max(self.node.block) + 1

    @property
    def indent(self) -> str:
        """The indent of the subtask: one level deeper than the parent."""
        return ' ' * (self.node.indent + SUBTASK_INDENT)

    @cached_property
    def task_id(self) -> str:
        """A new id. Cached: drawn at random, so every read names one."""
        return new_task_id()

    @property
    def entry(self) -> str:
        """The subtask line as written."""
        return self.document.lines[self.index]

    @property
    def block(self) -> str:
        """The subtask line and its description lines, as written."""
        end = self.index + 1 + len(self.description_lines)
        return '\n'.join(self.document.lines[self.index : end])

    @property
    def entries(self) -> list[str]:
        """None: an add logs no completed-log record."""
        return []

    @property
    def events(self) -> list['Event']:
        """The parent's stamp if it has one, then one `TaskAdded`."""
        return [self.stamp, self._added] if self.stamped else [self._added]

    @property
    def stamp(self) -> 'Event':
        """The `TaskUpdated` that records the parent's new id."""
        return IdAssignment(self.node, self.parent_id, self.path.stem).event

    @property
    def _added(self) -> 'Event':
        """The `TaskAdded`, on the stream of the subtask.

        It names the parent by id and carries the attributes.
        """
        return AddedLine(
            self.block,
            self.written,
            self.path.stem,
            self.attrs,
            self.parent_id,
        ).event


class AddedLine:
    """A task an add writes, as its `TaskAdded` records it.

    `block` is the task line and its description lines, `written` the
    fields on the line, its id included, and `list_name` the stem of the
    list that receives it. `attrs` holds the attributes of the add, or
    None. `parent_id` names the parent of a subtask, and is None for a
    top-level task.
    """

    def __init__(
        self,
        block: str,
        written: dict[str, str],
        list_name: str,
        attrs: dict[str, str] | None = None,
        parent_id: str | None = None,
    ) -> None:
        self.block = block
        self.written = written
        self.list_name = list_name
        self.attrs = attrs
        self._parent_id = parent_id

    @property
    def event(self) -> Event:
        """The `TaskAdded` on the stream of the new task."""
        return TaskEvent(
            ADDED_EVENT,
            self.written['ID'],
            # Post-state, unlike every other event here: an add has no
            # prior state for a snapshot to describe.
            self.node,
            self.list_name,
            delta=self._delta,
            attrs=self.attrs,
            details=self._parent,
        ).event

    @property
    def node(self) -> TaskNode:
        """The block alone in an open section, as the parser reads it.

        The block as written, so the event records the file, not the
        intent.
        """
        return TodoDocument(f'{OPEN_HEADING}\n{self.block}').tasks[0]

    @property
    def _delta(self) -> dict[str, list[Any]]:
        """Each field written, against nothing."""
        return {name: [None, value] for name, value in self.written.items()}

    @property
    def _parent(self) -> dict[str, str] | None:
        """The id of the parent under its key, or None without a parent."""
        return None if self._parent_id is None else {'parent': self._parent_id}
