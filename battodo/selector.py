"""How a selector matches a task, and which open task it names.

`Selector` holds the rule: an id, or a part of a title. `TaskSelection`
applies it to the open tasks of every list, parked ones included, and
searches at every depth: a subtask carries no `[ID:]` until btodo first
touches it, so title text is the only way to reach one. There, a selector
must land on exactly one open task; anything else is a `SelectionError`,
and the fix is always a longer selector or the task's `[ID:]`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Protocol, TypeVar

from .lists import TodoSource
from .parser import TaskNode, TodoDocument
from .refusal import RefusalError

T = TypeVar('T', bound='Named')


class SelectionError(RefusalError):
    """A selector is empty, or did not name exactly one open task.

    Carries the record titles when more than one task answers: the
    fix is always a longer selector or the task's `[ID:]`.
    """


class TaskSelection:
    """The open tasks a selector reaches in a source.

    It answers from the snapshot that the source holds.
    """

    def __init__(self, source: TodoSource, selector: str) -> None:
        self._source = source
        self._selector = selector

    @cached_property
    def records(self) -> list['TaskRecord']:
        """Every open task the selector names, at any depth.

        Only open tasks are candidates, so the `[ID:]` of a done task
        does not narrow out the open titles that quote it.

        Cached: an update reads it before `record` does, and each read
        walks every list.

        Raises
        ------
        SelectionError
            The selector is empty.
        """
        return Selector(self._selector).matches(self._open)

    @property
    def _open(self) -> list['TaskRecord']:
        """Every open task of the source, at any depth."""
        return [
            TaskRecord(todo.path, todo.document, ancestry)
            for todo in self._source.lists
            for ancestry in todo.document.ancestries
                if not ancestry[-1].done
        ]  # fmt: skip

    @cached_property
    def record(self) -> 'TaskRecord':
        """The one open task the selector names.

        Raises
        ------
        SelectionError
            The selector is empty, nothing matches, or more than one
            does.
        """
        records = self.records
        if not records:
            raise SelectionError(
                f'no open task matches {self._selector!r}', field='selector'
            )
        if len(records) > 1:
            titles = ', '.join(repr(record.title) for record in records)
            raise SelectionError(
                f'{self._selector!r} matches {len(records)} open tasks: '
                f'{titles}',
                field='selector',
            )
        return records[0]

    def require_id(self) -> None:
        """Refuse a selector that is not the id of an open task.

        Two open tasks with the id pass: `record` refuses them.

        Raises
        ------
        SelectionError
            The selector is empty, or no open task has it as its id.
        """
        if not self.has_open_id:
            raise SelectionError(
                f'no open task has the id {self._selector!r}', field='selector'
            )

    @property
    def has_open_id(self) -> bool:
        """Whether an open task has the selector as its id."""
        return any(record.task_id == self._selector for record in self.records)

    @property
    def checked_off(self) -> bool:
        """Whether a list holds a checked-off task whose id is the selector."""
        return any(
            ancestry[-1].done and ancestry[-1].task_id == self._selector
            for todo in self._source.lists
            for ancestry in todo.document.ancestries
        )

    def by_id(self, path: Path) -> TaskNode | None:
        """The open task in the list at `path` whose id is the selector.

        None where no task has it. A title that holds the selector does
        not count, and neither does a copy of the id in another list. Where
        several open tasks of the list have the id, this is the first one.
        """
        return next(
            (
                record.ancestry[-1]
                for record in self._open
                    if record.path == path
                    and record.task_id == self._selector
            ),
            None,
        )  # fmt: skip


@dataclass
class TaskRecord:
    """One open task, the list it lives in, and its ancestry.

    Internal to this module: `battodo.task.Task` gives callers the same
    fields.
    """

    path: Path
    doc: TodoDocument
    ancestry: list[TaskNode]

    @property
    def _task(self) -> TaskNode:
        return self.ancestry[-1]

    @property
    def task_id(self) -> str | None:
        return self._task.task_id

    @property
    def title(self) -> str:
        return self._task.title


class Selector:
    """The text that names a task: its id, or a part of its title."""

    def __init__(self, text: str) -> None:
        self._text = text

    def matches(self, candidates: Sequence[T]) -> list[T]:
        """The candidates that the selector names, in their order.

        An id equal to the selector narrows out the titles. Every
        candidate counts, so a caller filters the candidates first.

        Raises
        ------
        SelectionError
            The selector is empty, or holds only white space.
        """
        if not self._text.strip():
            raise SelectionError(
                f'selector {self._text!r} is empty: name a task by its [ID:] '
                'value, or by a part of its title',
                field='selector',
            )
        by_id = [
            candidate
            for candidate in candidates
                if candidate.task_id == self._text
        ]  # fmt: skip
        return by_id or [
            candidate
            for candidate in candidates
                if self._in_title(candidate.title)
        ]  # fmt: skip

    def _in_title(self, title: str | None) -> bool:
        """Whether `title` holds the selector, in any case."""
        return title is not None and self._part in title.lower()

    @property
    def _part(self) -> str:
        """The selector as a part of a title, in lower case."""
        return self._text.lower()


class Named(Protocol):
    """What a selector reads of a candidate."""

    @property
    def task_id(self) -> str | None: ...

    @property
    def title(self) -> str | None: ...
