"""The one object of battodo that a screen talks to.

A screen imports nothing else from battodo. This module does not import
Textual, so a change of screen library does not reach it. It reads the
JSON forms of `lib`, so its configuration sets `format` to `json`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime
from json import loads
from pathlib import Path
from typing import Any

from batconf import Configuration

from battodo.conf import time_zone
from battodo.lib import add_item, complete_item, get_item, get_view
from battodo.lists import discover_lists

# The first and the last code point of each range that can steer a
# terminal: the control characters and the direction marks.
UNSAFE = (
    (0x00, 0x08),
    (0x0B, 0x1F),
    (0x7F, 0x9F),
    (0x061C, 0x061C),
    (0x200E, 0x200F),
    (0x202A, 0x202E),
    (0x2066, 0x2069),
)
REPLACEMENTS = {
    code: '\N{REPLACEMENT CHARACTER}'
    for first, last in UNSAFE
    for code in range(first, last + 1)
}


class Refusal(Exception):
    """battodo refused a read or a write. The text says why."""


class Session:
    """The todo lists that one configuration names.

    Nothing is cached: each read is a new read of the disk. Every text
    that leaves a session went through `displayable`.
    """

    def __init__(self, conf: Configuration) -> None:
        self._conf = conf

    @property
    def lists(self) -> list[str]:
        """The names of the lists, parked and empty ones included."""
        with refusals():
            paths = discover_lists(self._source)
        return displayable([path.stem for path in paths])

    @property
    def _source(self) -> Path:
        """The source directory, `~` expanded."""
        return Path(self._conf.view.source_dir).expanduser()

    def ranking(self, *, show_all: bool) -> 'Ranking':
        """The ranked view.

        Parameters
        ----------
        show_all : bool
            Whether to show every task, as `btodo view --all` does.

        Raises
        ------
        Refusal
            battodo cannot read the view.
        """
        with refusals():
            form = get_view(self._conf, self._now, show_all=show_all)
        return Ranking.from_record(displayable(loads(form)))

    def item(self, selector: str) -> 'TodoItem':
        """The one open task that `selector` names.

        Raises
        ------
        Refusal
            The selector does not name exactly one open task, or battodo
            cannot read it.
        """
        with refusals():
            form = get_item(self._conf, self._now, selector=selector)
        return TodoItem.from_record(displayable(loads(form)))

    def add(
        self,
        list_name: str,
        title: str,
        *,
        priority: str = '',
        loe: str = '',
        due: str = '',
        repeat: str = '',
        tags: str = '',
        description: str = '',
    ) -> str:
        """Add a task, and return the line that battodo wrote.

        An empty value means that the input was not given.

        Parameters
        ----------
        list_name : str
            The list that receives the task.
        title : str
            The title of the task.
        priority, loe, due, repeat, tags : str
            The values of the `P`, `LOE`, `DUE`, `REPEAT` and `TAGS`
            fields.
        description : str
            The description, one description line per line.

        Raises
        ------
        Refusal
            The title is blank, or battodo refuses an input. Nothing is
            written.
        """
        # `lib.add_item` writes a task with no title.
        if not title.strip():
            raise Refusal('a task needs a title')
        with refusals():
            echo = add_item(
                self._conf,
                self._now,
                list_name=list_name,
                title=title,
                priority=priority or None,
                loe=loe or None,
                due=due or None,
                repeat=repeat or None,
                tags=tags or None,
                description=description or None,
            )
        return displayable(echo.partition('\n')[0])

    def complete(
        self,
        item: 'TodoItem',
        *,
        scratch: bool = False,
        note: str = '',
    ) -> str:
        """Complete or scratch a task, and return the record of the close.

        Parameters
        ----------
        item : TodoItem
            The task as the screen shows it.
        scratch : bool
            Close the task without completing it.
        note : str
            A note on the close. An empty note is not written.

        Raises
        ------
        Refusal
            Another writer closed or changed the task since `item` was
            read, or battodo refuses the close. Nothing is written.
        """
        self._refuse_stale(item)
        with refusals():
            echo = complete_item(
                self._conf,
                self._now,
                selector=item.selector,
                scratch=scratch,
                note=note or None,
            )
        return displayable(echo)

    def _refuse_stale(self, item: 'TodoItem') -> None:
        """Read the task again, and refuse a write on another state of it.

        After a close, the selector can reach another task: a longer
        title, a subtask with the title, or the next date of a recurring
        task.

        Raises
        ------
        Refusal
            The view does not hold the task, or not in the same state.
        """
        current = self.item(item.selector)
        rows = {
            (task.list_name, task.selector)
            for task in self.ranking(show_all=True).tasks
        }
        in_view = (item.list_name, item.selector) in rows
        if not (in_view and item.is_same(current)):
            raise Refusal(f'{item.title!r} changed since this page was read')

    @property
    def _now(self) -> datetime:
        """The clock, in the configured zone."""
        return datetime.now(time_zone(self._conf))


@contextmanager
def refusals() -> Iterator[None]:
    """Raise each error of battodo as a `Refusal` with the same text."""
    try:
        yield
    # Some error classes of battodo derive from Exception alone, and a
    # screen shows each refusal as text.
    except Exception as exp:
        raise Refusal(displayable(str(exp))) from exp


def displayable(value: Any) -> Any:
    """Replace each character that can steer a terminal, at any depth.

    A task holds text that another program can write. The screen library
    passes control characters and direction marks to the terminal. A
    line feed and a tab stay.

    Parameters
    ----------
    value : Any
        A text, or a value that a JSON document holds.
    """
    if isinstance(value, str):
        return value.translate(REPLACEMENTS)
    if isinstance(value, list):
        return [displayable(part) for part in value]
    if isinstance(value, dict):
        return {key: displayable(part) for key, part in value.items()}
    return value


@dataclass(frozen=True)
class Ranking:
    """The ranked view on one day: its tasks, list by list, best first.

    `hidden` counts the open tasks that the view leaves out.
    """

    day: date
    hidden: int
    tasks: tuple['RankedTask', ...]

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> 'Ranking':
        """Read the JSON form of a view."""
        lists = record['categories']
        return cls(
            day=date.fromisoformat(record['date']),
            hidden=sum(ranked['hidden'] for ranked in lists),
            tasks=tuple(
                RankedTask.from_record(task)
                for ranked in lists
                for task in ranked['tasks']
            ),
        )


@dataclass(frozen=True)
class RankedTask:
    """One task as a row of the view shows it."""

    list_name: str
    task_id: str | None
    title: str
    rank: float
    due: str | None
    subtasks: int

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> 'RankedTask':
        """Read one task of the JSON form of a view."""
        return cls(
            list_name=record['list'],
            task_id=record['id'],
            title=record['title'],
            rank=record['rank'],
            due=record['due'],
            subtasks=record['subtasks'],
        )

    @property
    def selector(self) -> str:
        """What names the task to battodo: its id, or else its title."""
        return self.task_id or self.title

    def due_label(self, day: date) -> str:
        """How the due date reads on `day`: a label, or the date.

        A due value that is not a date shows as written.
        """
        due_day = self._due_day
        if due_day is None or due_day > day:
            return self.due or ''
        return 'TODAY' if due_day == day else 'OVERDUE'

    @property
    def _due_day(self) -> date | None:
        """The due date, or None without one that reads as a date."""
        try:
            return date.fromisoformat(self.due or '')
        except ValueError:
            return None


@dataclass(frozen=True)
class TodoItem:
    """One open task with every field and its subtasks."""

    list_name: str
    task_id: str | None
    title: str
    rank: float
    priority: float
    loe: float | None
    due: str | None
    added: str | None
    repeat: str | None
    tags: tuple[str, ...]
    description: str | None
    subtasks: tuple['Subtask', ...]

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> 'TodoItem':
        """Read the JSON form of one item."""
        return cls(
            list_name=record['list'],
            task_id=record['id'],
            title=record['title'],
            rank=record['rank'],
            priority=record['priority'],
            loe=record['loe'],
            due=record['due'],
            added=record['added'],
            repeat=record['repeat'],
            tags=tuple(record['tags']),
            description=record['description'],
            subtasks=tuple(map(Subtask.from_record, record['subtasks'])),
        )

    @property
    def selector(self) -> str:
        """What names the task to battodo: its id, or else its title."""
        return self.task_id or self.title

    def is_same(self, other: 'TodoItem') -> bool:
        """Whether `other` is this task in this state, whatever its rank."""
        return replace(other, rank=self.rank) == self


@dataclass(frozen=True)
class Subtask:
    """One child of a task, open or done, with its own children."""

    title: str
    done: bool
    due: str | None
    subtasks: tuple['Subtask', ...]

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> 'Subtask':
        """Read one subtask of the JSON form of an item."""
        return cls(
            title=record['title'],
            done=record['done'],
            due=record['due'],
            subtasks=tuple(map(cls.from_record, record['subtasks'])),
        )
