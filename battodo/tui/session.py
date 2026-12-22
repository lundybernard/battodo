"""The one object of battodo that a screen talks to.

A screen imports nothing else from battodo. This module does not import
Textual, so a change of screen library does not reach it. It reads the
JSON forms of `lib`, so its configuration sets `format` to `json`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from batconf import Configuration

from battodo.conf import time_zone
from battodo.lib import get_view
from battodo.lists import discover_lists


class Refusal(Exception):
    """battodo refused a read or a write. The text says why."""


class Session:
    """The todo lists that one configuration names.

    Nothing is cached: each read is a new read of the disk.
    """

    def __init__(self, conf: Configuration) -> None:
        self._conf = conf

    @property
    def lists(self) -> list[str]:
        """The names of the lists, parked and empty ones included."""
        raise NotImplementedError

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
        raise NotImplementedError

    @property
    def _now(self) -> datetime:
        """The clock, in the configured zone."""
        raise NotImplementedError


@contextmanager
def refusals() -> Iterator[None]:
    """Raise each error of battodo as a `Refusal` with the same text."""
    raise NotImplementedError
    yield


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
        raise NotImplementedError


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
        raise NotImplementedError

    @property
    def selector(self) -> str:
        """What names the task to battodo: its id, or else its title."""
        raise NotImplementedError

    def due_label(self, day: date) -> str:
        """How the due date reads on `day`: a label, or the date.

        A due value that is not a date shows as written.
        """
        raise NotImplementedError
