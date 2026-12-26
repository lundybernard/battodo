"""A change to a stored task from the terminal UI. It imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import dataclass, field

from ..lib import CLEAR_TOKEN
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import Outcome


@dataclass(frozen=True)
class Edit:
    """A change to the fields of a stored task, as the user typed it.

    Parameters
    ----------
    list_name : str
        The raw name of the list that holds the task.
    task_id : str
        The id of the task. It is empty for a task without one.
    stored : _Texts
        The texts of the task as the UI last read them.
    title, due, priority, tags : str
        The raw text of each field of the form.
    rewritten : tuple[str, ...]
        The name of each field that a later read held with another text.
    """

    list_name: str
    task_id: str
    stored: '_Texts'
    title: str
    due: str
    priority: str
    tags: str
    # Two edits are equal by what one read holds and by what the user typed.
    rewritten: tuple[str, ...] = field(default=(), compare=False)

    @classmethod
    def of_task(cls, list_name: str, task: TaskNode) -> 'Edit':
        """The edit of a task before the user changes a text.

        Parameters
        ----------
        list_name : str
            The list that holds the task.
        task : TaskNode
            The task as one read of its list holds it.
        """
        raise NotImplementedError

    def over(self, list_name: str, task: TaskNode) -> 'Edit':
        """The same change to the task as another read holds it.

        A field that the user changed keeps its text. Every other field takes
        the new one, so the next write does not bring an old value back.

        Parameters
        ----------
        list_name : str
            The list that holds the task in this read.
        task : TaskNode
            The task as this read holds it.
        """
        raise NotImplementedError

    @property
    def is_changed(self) -> bool:
        """Whether a text differs from the stored one."""
        raise NotImplementedError

    def given(self, name: str, *, empty: str = CLEAR_TOKEN) -> str | None:
        """What a write gets for one field: None leaves the field as it is.

        Parameters
        ----------
        name : str
            The name of the field.
        empty : str
            What stands for a text that the user took away.
        """
        raise NotImplementedError

    @property
    def kind(self) -> str:
        """What the user changes, as one word."""
        raise NotImplementedError

    @property
    def refusal(self) -> str:
        """Why no form opens for the task, as raw text, or nothing."""
        raise NotImplementedError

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

    def after_change(self) -> Outcome:
        """The outcome for a task that changed after the UI last read it.

        This edit holds the texts of the new read, and the next send can
        write it.
        """
        raise NotImplementedError

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        raise NotImplementedError

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        raise NotImplementedError


@dataclass(frozen=True)
class _Texts:
    """The raw texts of a task that a form changes, in the order of the form.

    A field that the task does not have is empty.
    """

    title: str
    due: str
    priority: str
    tags: str

    @classmethod
    def of_task(cls, task: TaskNode) -> '_Texts':
        """The texts that the line of a task holds."""
        raise NotImplementedError
