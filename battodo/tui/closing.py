"""The close of one task from the terminal UI. This module imports no Textual.

Each message is raw text on one line or more. The models filter it, and cut
it to a length.
"""

from dataclasses import dataclass

from ..lib import RefusalError
from ..receipt import TaskReceipt


@dataclass(frozen=True)
class Closing:
    """The close of one task, by the raw values of its last read.

    Parameters
    ----------
    list_name, task_id, title : str
        What names the task. `task_id` is empty for a task without an id.
    scratch : bool
        Whether the close drops the task, and does not complete it.
    """

    list_name: str
    task_id: str
    title: str
    scratch: bool

    def require_id(self) -> None:
        """Refuse a task without an id: a title can name another task.

        Raises
        ------
        RefusalError
            The task has no id.
        """
        raise NotImplementedError

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        raise NotImplementedError

    def after_change(self, list_name: str) -> 'Outcome':
        """The outcome for a task that is not as the question showed it.

        Parameters
        ----------
        list_name : str
            The name of the list that holds the task in a new read.
        """
        raise NotImplementedError

    def after_refusal(self, error: Exception) -> 'Outcome':
        """The outcome where btodo refuses, and nothing is written."""
        raise NotImplementedError

    def after_failure(self, error: Exception) -> 'Outcome':
        """The outcome of any other error, which can follow the write."""
        raise NotImplementedError

    def after_write(self, receipt: TaskReceipt) -> 'Outcome':
        """The outcome of a write that is done, with each of its warnings."""
        raise NotImplementedError


@dataclass(frozen=True)
class Outcome:
    """What a close leaves behind.

    Parameters
    ----------
    closed : bool
        Whether the write is done, also where the task repeats.
    list_name : str
        The name of the list that holds the task, or held it.
    messages : tuple[str, ...]
        What the user must know, the empty tuple for a plain close.
    """

    closed: bool
    list_name: str
    messages: tuple[str, ...] = ()
