"""The `HistoryPage` of one task: a block for each event of the journal.

This module imports no Textual. Each text of a page is ready for a screen, as
in `models.py`.
"""

from dataclasses import dataclass

from .history_event import HistoryEvent
from .session import Answer, History
from .task_page import Entry


class HistoryPage:
    """The events of one task, open or closed, the newest first.

    Parameters
    ----------
    history : Answer[History]
        The history of the task, or the refusal of its read.
    """

    def __init__(self, history: Answer[History]) -> None:
        self._history = history

    @property
    def banner(self) -> str:
        """The refusal of the read, then each warning."""
        raise NotImplementedError

    @property
    def heading(self) -> str:
        """What the page is, and the title of the task."""
        raise NotImplementedError

    @property
    def note(self) -> str:
        """What stands in place of events where the page has none."""
        raise NotImplementedError

    @property
    def blocks(self) -> tuple['EventBlock', ...]:
        """A block for each event that says something to the user."""
        raise NotImplementedError


@dataclass(frozen=True)
class EventBlock:
    """One event: its day, what it did, and the lines of its details."""

    day: str
    headline: str
    details: tuple[Entry, ...]


class _Event:
    """One event of a history, as the block of a page."""

    def __init__(self, event: HistoryEvent) -> None:
        self._event = event
