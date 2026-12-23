"""What a write reads of the task that it changes."""

from datetime import date, tzinfo
from pathlib import Path
from typing import Protocol

from ..lists import TodoSource
from ..parser import TaskNode, TodoDocument


class TaskReference(Protocol):
    """A selector in a source, and the open task that it names.

    `battodo.task.Task` is one. The open task is looked up when it is
    read, so a write can refuse a supplied value first. A reopen names a
    closed task, so it reads the inputs alone: the source, the selector
    and the zone.
    """

    @property
    def source(self) -> TodoSource:
        """The lists and the journal, as read once."""

    @property
    def selector(self) -> str:
        """The id of the task, or a part of its title."""

    @property
    def today(self) -> date:
        """The day of the command, which a close is logged under."""

    @property
    def zone(self) -> tzinfo | None:
        """The zone of the clock, or None for the zone of the host."""

    @property
    def path(self) -> Path:
        """The list file that holds the open task."""

    @property
    def doc(self) -> TodoDocument:
        """The parsed list file that holds the open task."""

    @property
    def ancestry(self) -> list[TaskNode]:
        """The open task and every task above it, outermost first."""

    @property
    def node(self) -> TaskNode:
        """The open task as the parser reads it."""
