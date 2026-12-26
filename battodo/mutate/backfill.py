"""The write that stamps `[ADDED:]` on tasks that lack it."""

from collections import ChainMap
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from ..author import Author
from ..journal import ADDED_EVENT, Event
from ..lists import TodoList, TodoSource
from ..parser import TaskNode, TodoDocument
from .changeset import Changeset


class Backfill:
    """The backfill of a source: each open top-level task given a date.

    Parked lists are included: they opt out of views, not of existing,
    and an unparked item should carry an add date.
    """

    def __init__(self, source: TodoSource, today: date) -> None:
        self._source = source
        self.today = today
        self.warnings: tuple[str, ...] = ()

    def write(self, author: Author) -> None:
        """Write each list that holds a task to stamp.

        After an import, the lists are one write: a list file that fails is
        then no edit that refuses the next list. Before an import, each list
        is a write of its own, so a list that fails takes back no event of
        the lists before it.

        Raises
        ------
        RefusalError
            A list changed since the read. When it changed during the
            writes, the lists written before it keep their stamps.
        """
        if self._source.imported:
            if self._lists:
                self.warnings = self._changeset.write(author)
            return
        for listed in self._lists:
            listed.refuse_changed()
        for listed in self._lists:
            listed.write(author)

    @property
    def _changeset(self) -> Changeset:
        """The changes of every list. Each event names its own list file."""
        return Changeset(
            {listed.path: listed.text for listed in self._lists},
            [event for listed in self._lists for event in listed.events],
            self._lists[0].path,
            self._source.path,
            dict(ChainMap(*(listed.lists_read for listed in self._lists))),
        )

    @cached_property
    def _lists(self) -> list['ListBackfill']:
        """The discovered lists that hold a task to stamp, by name.

        Cached: the write changes the lists that `stamped` counts.
        """
        found = [
            ListBackfill(self._source, todo, self.today)
            for todo in self._source.lists
        ]
        return [
            backfilled
            for backfilled in found
                if backfilled.tasks
        ]  # fmt: skip

    @property
    def stamped(self) -> dict[str, int]:
        """The count of the tasks to stamp, by the name of the list file."""
        return {listed.path.name: len(listed.tasks) for listed in self._lists}


class ListBackfill:
    """The backfill of one list: `[ADDED:today]` where a task has none.

    `today` is the migration date, not the real add date: that is not
    recoverable from the files (ADR 0005). Age accrues from here.
    `source` draws each new id.
    """

    def __init__(
        self, source: TodoSource, todo: TodoList, today: date
    ) -> None:
        self._source = source
        self._todo = todo
        self.path = todo.path
        self.today = today

    def refuse_changed(self) -> None:
        """Refuse the list if its file changed since the read.

        Raises
        ------
        RefusalError
            The list changed. The error names its file.
        """
        Changeset.from_mutation(self).refuse_changed()

    def write(self, author: Author) -> None:
        """Write the list, its log records and its events."""
        Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list, by its path.

        The text is read first, so its refusals come first.
        """
        text = self.text
        return {self.path: text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as read, by its path."""
        return {self.path: self._todo.text}

    @property
    def source(self) -> Path:
        """The source directory that holds the list."""
        return self.path.parent

    @property
    def text(self) -> str:
        """The list with every stamp written."""
        return self.document.text

    @property
    def document(self) -> TodoDocument:
        """The list as read, each task to stamp given its date and id."""
        doc = TodoDocument(self._todo.text)
        for index, fields in self.stamps.items():
            doc.set_fields(index, fields)
        return doc

    @property
    def stamps(self) -> dict[int, dict[str, str]]:
        """The fields each task to stamp gains, by its line.

        A task with no id gains one beside its add date.
        """
        stamps = {}
        for task in self.tasks:
            fields = {'ADDED': self.today.isoformat()}
            if not task.task_id:
                fields['ID'] = self.ids[task.raw_index]
            stamps[task.raw_index] = fields
        return stamps

    @property
    def tasks(self) -> list[TaskNode]:
        """The open top-level tasks to stamp, in file order."""
        return [
            task
            for task in self._todo.document.tasks
                if task.needs_added
        ]  # fmt: skip

    @cached_property
    def ids(self) -> dict[int, str]:
        """The id of each task to stamp, by its line.

        A task with no id takes a new one. Cached: a new id is drawn at
        random, so every read names one.
        """
        return {
            task.raw_index: task.task_id or self._source.draw_task_id()
            for task in self.tasks
        }

    @property
    def entries(self) -> list[str]:
        """None: a backfill logs no completed-log record."""
        return []

    @property
    def events(self) -> list['Event']:
        """One `TaskAdded` per task stamped.

        The date is the migration's, not the task's, so the payload says
        so: a replay must not read it as an observed fact.
        """
        return [
            Event(
                ADDED_EVENT,
                stream,
                {
                    'delta': self._delta,
                    'snapshot': snapshot,
                    'backfilled': True,
                },
                self.path.name,
            )
            for stream, snapshot in zip(self._streams, self._snapshots)
        ]

    @property
    def _delta(self) -> dict[str, list[str | None]]:
        """The delta of each stamp: no add date, then the migration's."""
        return {'ADDED': [None, self.today.isoformat()]}

    @property
    def _streams(self) -> list[str]:
        """The stream of each task to stamp, in file order."""
        return [f'task/{self.ids[task.raw_index]}' for task in self.tasks]

    @property
    def _snapshots(self) -> list[dict[str, Any]]:
        """The snapshot of each task to stamp, in file order."""
        return [task.listed_snapshot(self.path.stem) for task in self.tasks]
