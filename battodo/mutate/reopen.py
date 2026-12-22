"""The write that opens a closed task again."""

from datetime import tzinfo
from functools import cached_property
from pathlib import Path
from typing import Any

from ..history import StreamSelection, TaskStream
from ..journal import UPDATED_EVENT, Journal, new_task_id
from ..parser import (
    ANCESTRY_SEPARATOR,
    DESCRIPTION_INDENT,
    Ancestry,
    TaskNode,
    TodoDocument,
)
from ..selector import SelectionError
from ..supplied import SuppliedEdit
from ..task import Task
from .addition import SUBTASK_INDENT
from .changeset import Changeset, Event
from .named_list import NamedList


class Reopen:
    """The reopen of a closed task, named by its stream in the journal.

    A completion or a scratch closes a task (ADR 0025). The task comes
    back open, with the fields, the title and the description the reopen
    names. A top-level task comes back last in the open section of its
    list, as the last snapshot of its stream records it, each child
    checked off. A closed subtask opens where its line stands, or comes
    back with the record of its top-level task, and each closed task
    above it opens too.
    """

    def __init__(
        self,
        task: Task,
        zone: tzinfo | None,
        fields: dict[str, str],
        title: str | None = None,
        description: str | None = None,
        attrs: dict[str, str] | None = None,
        list_name: str | None = None,
        with_subtasks: bool = False,
    ) -> None:
        self.task = task
        self.zone = zone
        self.fields = fields
        self.title = title
        self.description = description
        self.attrs = attrs
        self.list_name = list_name
        self.with_subtasks = with_subtasks

    def write(self) -> None:
        """Write the list and its events."""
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
    def text(self) -> str:
        """The list with the task open in it.

        Raises
        ------
        ValueError
            A supplied value does not read, the selector names several
            closed tasks, a subtask is given a list or a field only the
            top-level task carries, no list or record holds the line of
            a subtask, the title holds a line break, or a description
            line is refused.
        SelectionError
            The selector names no open task and no closed task.
        ListError
            The list named is not a discovered list.
        """
        return self.document.text

    @property
    def document(self) -> TodoDocument:
        """The restored list: each closed task of the chain open.

        The task the reopen names takes its fields, title and
        description.
        """
        written = self.checked
        self.refuse_nested_changes()
        doc = TodoDocument(self.restored.text)
        for task in self.opened:
            doc.mark_open(task.raw_index)
            if not task.task_id:
                doc.set_field(task.raw_index, 'ID', self.ids[task.raw_index])
        node = self.node
        doc.set_fields(node.raw_index, written)
        new_title = self.new_title
        if new_title is not None:
            doc.set_title(node.raw_index, new_title)
        new_description = self.new_description
        if new_description is not None:
            doc.set_description(node, new_description)
        return doc

    @property
    def checked(self) -> dict[str, str | None]:
        """The named fields that change the task, read, a cleared one None.

        The values are read before the task, and the task only where a
        field is named.

        Raises
        ------
        ValueError
            A supplied value does not read.
        """
        edit = self.edit
        if not edit.changed:
            return {}
        return edit.changes(self.node)

    @property
    def edit(self) -> 'SuppliedEdit':
        """The named fields, title and description, read against the day.

        The day is the day of the task.
        """
        return SuppliedEdit(
            self.fields,
            self.title,
            self.description,
            self.task.today,
        )

    @property
    def stream(self) -> TaskStream:
        """The closed stream the selector names.

        Raises
        ------
        ValueError
            The selector names several closed tasks.
        SelectionError
            The selector names no closed task either.
        """
        closed = [
            stream
            for stream in self.streams
                if stream.closed
        ]  # fmt: skip
        selection = StreamSelection(closed, self.task.selector)
        if not selection.candidates:
            raise SelectionError(
                f'no open task matches {self.task.selector!r}'
            )
        return selection.stream

    @property
    def streams(self) -> list[TaskStream]:
        """Every stream of the journal of the source."""
        return [
            TaskStream(stream_id, events, self.zone)
            for stream_id, events in self.journal.streams.items()
        ]

    @cached_property
    def journal(self) -> Journal:
        """The journal of the source.

        Cached: one journal reads its file once, as it stood before the
        write.
        """
        return Journal(self.source)

    def refuse_nested_changes(self) -> None:
        """Refuse a list, or a field the top-level task owns, on a subtask.

        Raises
        ------
        ValueError
            The stream is a subtask's, and the reopen names a list or
            such a field.
        """
        stream = self.stream
        if not stream.nested:
            return
        if self.list_name is not None:
            raise ValueError(
                f'{stream.title!r} is a subtask: --list moves a top-level '
                'task, and its subtasks with it'
            )
        self.edit.refuse_root_fields()

    @cached_property
    def path(self) -> Path:
        """The list the task opens in.

        The list that holds the line of a subtask. Otherwise the list
        `list_name` names, or else the list the record names. Cached:
        discovery reads every list in the source.

        Raises
        ------
        ListError
            The name is not a discovered list.
        """
        held = self.held
        if held is not None:
            return held
        name = self.list_name or self.record.list_name
        return NamedList(self.source, name).path

    @property
    def held(self) -> Path | None:
        """The list that holds the closed line of a subtask, or None.

        The lists are the ones the selection read.
        """
        stream = self.stream
        if not stream.nested:
            return None
        return next(
            (
                path
                for path, doc in self.task.selection.lists
                for ancestry in doc.ancestries
                    if ancestry[-1].done
                    and ancestry[-1].task_id == stream.task_id
            ),
            None,
        )  # fmt: skip

    @property
    def record(self) -> TaskStream:
        """The closed top-level stream whose snapshot holds the task.

        The stream itself for a top-level task. Read only where no list
        holds the line of the task.

        Raises
        ------
        ValueError
            No list and no record holds the line of a subtask. The
            refusal names the parent.
        """
        stream = self.stream
        if not stream.nested:
            return stream
        found = [
            record
            for record in self.streams
                if record.closed and not record.nested and record.snapshot
                and stream.task_id in RecordedTask(record.snapshot, 0).ids
        ]  # fmt: skip
        if not found:
            raise ValueError(
                f'{stream.title!r} is a subtask of {self.parent}, and no '
                'list and no record of a closed task holds its line'
            )
        return found[-1]

    @property
    def parent(self) -> str:
        """The parent of a subtask: its `[ID:]`, or else its path."""
        stream = self.stream
        if stream.parent_id:
            return f'[ID:{stream.parent_id}]'
        payload = stream.own[-1]['payload']
        title = payload['snapshot']['title']
        path = payload['ancestry'].removesuffix(f'{ANCESTRY_SEPARATOR}{title}')
        return repr(path)

    @cached_property
    def restored(self) -> TodoDocument:
        """The list as read, the recorded block last in its open section.

        Cached: the write changes the list this reads. The document
        edits a copy.
        """
        doc = TodoDocument(self.path.read_text())
        if self.held is not None:
            return doc
        for line in self.recorded.lines:
            doc.append_open(line)
        return doc

    @property
    def recorded(self) -> 'RecordedTask':
        """The block of the record, with the id of its stream on it."""
        record = self.record
        snapshot = record.snapshot or {}
        fields = dict(snapshot['fields'])
        if not fields.get('ID'):
            fields['ID'] = record.task_id
        return RecordedTask({**snapshot, 'fields': fields}, 0)

    @property
    def ancestry(self) -> list[TaskNode]:
        """The task and every task above it in the restored list."""
        task_id = self.stream.task_id
        return next(
            chain
            for chain in self.chains.values()
                if chain[-1].task_id == task_id
        )  # fmt: skip

    @property
    def chains(self) -> dict[int, list[TaskNode]]:
        """Each task of the restored list and every task above it.

        By the line of the task, outermost first. Shallowest first, in
        file order at each depth, so `ancestry` takes the shallowest of
        two tasks with one id.
        """
        return {chain[-1].raw_index: chain for chain in self._breadth_first}

    @property
    def _breadth_first(self) -> list[list[TaskNode]]:
        """Each ancestry of the restored list, shallowest first."""
        return sorted(self.restored.ancestries, key=len)

    @property
    def opened(self) -> list[TaskNode]:
        """The closed tasks of the ancestry, outermost first.

        With `with_subtasks`, each closed subtask below the task follows.
        """
        opened = [
            task
            for task in self.ancestry
                if task.done
        ]  # fmt: skip
        if self.with_subtasks:
            opened.extend(self.subtasks)
        return opened

    @property
    def subtasks(self) -> list[TaskNode]:
        """Each closed subtask below the task, in file order."""
        named = self.node.raw_index
        chains = sorted(self.chains.items())
        return [
            chain[-1]
            for _, chain in chains
                if any(task.raw_index == named for task in chain[:-1])
                and chain[-1].done
        ]  # fmt: skip

    @cached_property
    def ids(self) -> dict[int, str]:
        """The id of each task the reopen opens, by its line.

        A task with no id takes a new one. Cached: a new id is drawn at
        random, so every read names one.
        """
        return {
            task.raw_index: task.task_id or new_task_id()
            for task in self.opened
        }

    @property
    def node(self) -> TaskNode:
        """The task the reopen names, in the restored list."""
        return self.ancestry[-1]

    @property
    def new_title(self) -> str | None:
        """The title that changes the task, or None.

        The title is read before the task, and the task only where a
        title is named.

        Raises
        ------
        ValueError
            The title holds a line break.
        """
        edit = self.edit
        if edit.checked_title is None:
            return None
        return edit.new_title(self.node)

    @property
    def new_description(self) -> list[str] | None:
        """The description lines that change the task, or None.

        The description is read before the task, and the task only where
        a description is named.

        Raises
        ------
        ValueError
            A description line is refused.
        """
        edit = self.edit
        if edit.checked_description is None:
            return None
        return edit.new_description(self.node)

    @property
    def entry(self) -> str:
        """The task line as written."""
        return self.document.lines[self.node.raw_index]

    @property
    def entries(self) -> list[str]:
        """None: a reopen logs no completed-log record."""
        return []

    @property
    def events(self) -> list['Event']:
        """One `TaskUpdated` per task the reopen opens, outermost first.

        The event of the task the reopen names carries its changes and
        its attributes.
        """
        return [
            OpenedTask(
                path,
                self.ids[task.raw_index],
                self.list_left,
                self.delta if task.raw_index == self.node.raw_index else None,
                self.attrs if task.raw_index == self.node.raw_index else None,
            ).event
            for task, path in zip(self.opened, self._paths)
        ]

    @property
    def _paths(self) -> list[Ancestry]:
        """The ancestry of each task the reopen opens, outermost first."""
        return [Ancestry(self.chains[task.raw_index]) for task in self.opened]

    @property
    def delta(self) -> dict[str, list[Any]]:
        """Each value the reopen writes against the one it replaced.

        A top-level task that comes back to another list records the
        list it left.
        """
        delta = self.edit.delta(self.node, self.checked)
        list_left, list_name = self.list_left, self.path.stem
        if list_left != list_name:
            delta['list'] = [list_left, list_name]
        return delta

    @property
    def list_left(self) -> str:
        """The list the task was in before the reopen, by its name."""
        held = self.held
        if held is not None:
            return held.stem
        return self.record.list_name


class RecordedTask:
    """A task as a snapshot records it, closed, as the lines of a list.

    `depth` counts the levels above the task. Each child snapshot comes
    back one level deeper, closed too.
    """

    def __init__(self, snapshot: dict[str, Any], depth: int) -> None:
        self.snapshot = snapshot
        self.depth = depth

    @property
    def lines(self) -> list[str]:
        """The task line, its description lines, then each child's."""
        return [
            self.line,
            *self.description_lines,
            *(
                line
                for child in self.children
                for line in child.lines
            ),
        ]  # fmt: skip

    @property
    def line(self) -> str:
        """The task line, checked off, its fields in recorded order."""
        fields = ''.join(
            f' [{name}:{value}]'
            for name, value in self.snapshot['fields'].items()
        )
        return f'{self.indent}- [x] {self.snapshot["title"]}{fields}'

    @property
    def indent(self) -> str:
        """The indent of the task line."""
        return ' ' * (self.depth * SUBTASK_INDENT)

    @property
    def description_lines(self) -> list[str]:
        """The description lines, under the title."""
        description = self.snapshot.get('description')
        if not description:
            return []
        lead = self.indent + ' ' * DESCRIPTION_INDENT
        return [f'{lead}{line}' for line in description.split('\n')]

    @property
    def children(self) -> list['RecordedTask']:
        """Each child the snapshot records, one level deeper."""
        return [
            RecordedTask(child, self.depth + 1)
            for child in self.snapshot.get('children', [])
        ]

    @property
    def ids(self) -> set[str]:
        """The id of the task and of each task below it that has one."""
        own = self.snapshot['fields'].get('ID')
        found = {own} if own else set()
        for child in self.children:
            found |= child.ids
        return found


class OpenedTask:
    """One task a reopen opens, as its `TaskUpdated` records it.

    `task_id` names its stream. A task with no `[ID:]` takes it on the
    same event. `list_name` is the list the task was in before the
    reopen. `delta` and `attrs` hold the changes and the attributes of
    the task the reopen names, and None for every other task.
    """

    def __init__(
        self,
        ancestry: Ancestry,
        task_id: str,
        list_name: str,
        delta: dict[str, list[Any]] | None = None,
        attrs: dict[str, str] | None = None,
    ) -> None:
        self.ancestry = ancestry
        self.task_id = task_id
        self.list_name = list_name
        self.delta = delta
        self.attrs = attrs

    @property
    def event(self) -> Event:
        """The `TaskUpdated` on the stream of the task."""
        return Event(UPDATED_EVENT, f'task/{self.task_id}', self.payload)

    @property
    def payload(self) -> dict[str, Any]:
        """The opening, the task as it was, and where a subtask sits.

        The changes and the attributes go in where any are given.
        """
        node = self.ancestry.node
        delta = dict(self.delta or {})
        if not node.task_id:
            delta['ID'] = [None, self.task_id]
        delta['done'] = [True, False]
        payload: dict[str, Any] = {
            'delta': delta,
            'snapshot': node.listed_snapshot(self.list_name),
        }
        if self.ancestry.nested:
            payload['ancestry'] = self.ancestry.path
        if self.attrs:
            payload['attrs'] = self.attrs
        return payload
