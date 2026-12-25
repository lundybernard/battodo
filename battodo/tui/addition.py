"""A new task from the terminal UI. This module imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import dataclass

from ..receipt import TaskReceipt
from .outcome import Outcome


@dataclass(frozen=True)
class Addition:
    """A new task, as the user typed it.

    Parameters
    ----------
    list_name : str
        The raw name of the list that gets the task.
    title, due, priority, tags : str
        The raw text of each field. A field that the user did not fill is
        empty.
    """

    list_name: str
    title: str = ''
    due: str = ''
    priority: str = ''
    tags: str = ''

    @property
    def has_title(self) -> bool:
        """Whether the title holds more than spaces."""
        raise NotImplementedError

    @property
    def progress(self) -> str:
        """The message while the write runs."""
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
