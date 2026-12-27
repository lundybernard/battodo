"""A new note on a task from the terminal UI. It imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import dataclass

from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import Outcome


@dataclass(frozen=True)
class Annotation:
    """A new note on a stored task, as the user typed it.

    Parameters
    ----------
    list_name : str
        The raw name of the list that holds the task.
    task_id, title : str
        What names the task. `task_id` is empty for a task without an id.
    text : str
        The raw text of the note.
    """

    list_name: str
    task_id: str
    title: str
    text: str = ''

    @classmethod
    def of_task(
        cls, list_name: str, task: TaskNode, text: str = ''
    ) -> 'Annotation':
        """The note on a task as one read of its list holds the task."""
        raise NotImplementedError

    @property
    def kind(self) -> str:
        """What the user adds, as one word."""
        raise NotImplementedError

    @property
    def refusal(self) -> str:
        """Why no form opens for the task, as raw text, or nothing."""
        raise NotImplementedError

    @property
    def has_text(self) -> bool:
        """Whether the note holds more than spaces."""
        raise NotImplementedError

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        raise NotImplementedError

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        raise NotImplementedError

    def after_change(self) -> Outcome:
        """The outcome for a task that changed after the UI last read it.

        This note holds the task of the new read, and the next send can write
        it.
        """
        raise NotImplementedError

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        raise NotImplementedError

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        raise NotImplementedError
