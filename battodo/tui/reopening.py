"""The reopen of one ticked subtask. This module imports no Textual.

Each message is raw text. `models.py` filters it, and cuts it to a length.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from ..lib import RefusalError  # noqa: F401
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import Outcome


@dataclass(frozen=True)
class Reopening:
    """The reopen of one subtask, by the raw values of its last read.

    Parameters
    ----------
    list_name, task_id, title : str
        What names the subtask. `task_id` is empty for one without an id.
    groups : tuple[str, ...]
        The titles of the ticked tasks above it, the nearest first. The
        library opens each of them too.
    """

    list_name: str
    task_id: str
    title: str
    groups: tuple[str, ...] = ()

    @classmethod
    def of_task(
        cls, list_name: str, ancestry: Sequence[TaskNode]
    ) -> 'Reopening':
        """The reopen of the last task of `ancestry`, the top-level one first.

        Parameters
        ----------
        list_name : str
            The name of the list that holds the task.
        ancestry : Sequence[TaskNode]
            The task, after each task above it.
        """
        raise NotImplementedError

    def require_id(self) -> None:
        """Refuse a line without an id, which an imported list can hold.

        Raises
        ------
        RefusalError
            The subtask has no id.
        """
        raise NotImplementedError

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        raise NotImplementedError

    def after_change(self) -> Outcome:
        """The outcome for a line that changed after the UI last read it."""
        raise NotImplementedError

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        raise NotImplementedError

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        raise NotImplementedError

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        raise NotImplementedError
