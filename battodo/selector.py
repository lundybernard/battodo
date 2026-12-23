"""Which open task a selector names.

The lookup reads every discovered list, parked ones included, and
searches at every depth: a subtask carries no `[ID:]` until btodo first
touches it, so title text is the only way to reach one. A selector must
land on exactly one open task; anything else is a `SelectionError`, and
the fix is always a longer selector or the task's `[ID:]`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Protocol, TypeVar

from .lists import TodoSource
from .parser import TaskNode, TodoDocument

T = TypeVar('T', bound='Named')


class SelectionError(Exception):
    """A selector did not name exactly one open task.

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
        """Every open task the selector reaches, at any depth.

        An `[ID:]` record narrows out the title records, so a
        selector that is an id names the task carrying it rather than
        the tasks quoting it.
        """
        found = [
            TaskRecord(todo.path, todo.document, ancestry)
            for todo in self._source.lists
            for ancestry in todo.document.ancestries
                if not ancestry[-1].done and self._selects(ancestry[-1])
        ]  # fmt: skip
        by_id = [
            record
            for record in found
                if record.task.task_id == self._selector
        ]  # fmt: skip
        return by_id or found

    def _selects(self, task: TaskNode) -> bool:
        """Whether the selector names `task`, done or not.

        An `[ID:]` equal to the selector names it, and so does a title
        that holds the selector in any case.
        """
        part = self._selector.lower()
        return task.task_id == self._selector or part in task.title.lower()

    @cached_property
    def record(self) -> 'TaskRecord':
        """The one open task the selector names.

        Raises
        ------
        SelectionError
            Nothing matches, or more than one does.
        """
        records = self.records
        if not records:
            raise SelectionError(f'no open task matches {self._selector!r}')
        if len(records) > 1:
            titles = ', '.join(repr(record.task.title) for record in records)
            raise SelectionError(
                f'{self._selector!r} matches {len(records)} open tasks: '
                f'{titles}'
            )
        return records[0]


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
    def task(self) -> TaskNode:
        return self.ancestry[-1]


class Selector:
    """The text that names a task: its id, or a part of its title."""

    def __init__(self, text: str) -> None:
        self._text = text

    def matches(self, candidates: Sequence[T]) -> list[T]:
        """The candidates that the selector names, in their order.

        An id equal to the selector narrows out the titles. Every
        candidate counts, so a caller filters the candidates first.
        """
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
