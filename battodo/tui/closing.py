"""The close of one task from the terminal UI. This module imports no Textual.

Each message is raw text. `models.py` filters it, and cuts it to a length.
"""

from dataclasses import dataclass

from ..lib import RefusalError
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .text import error_text, shortened

# The most characters of a title inside a message.
_NAME_LIMIT = 60
# The field of a refusal, where the terminal UI has another word for it.
_FIELD_NAMES = {'selector': 'id'}


@dataclass(frozen=True)
class Closing:
    """The close of one task, by the raw values of its last read.

    Parameters
    ----------
    list_name, task_id, title : str
        What names the task. `task_id` is empty for a task without an id.
    scratch : bool
        Whether the close drops the task, and does not complete it.
    due : str or None
        The due date of the task, as its line holds it.
    subtasks : int
        How many tasks below it are open, at any depth.
    added : str or None
        The entry day of the task. A close of a repeating task rewrites it,
        also where the next due date is the old one.
    """

    list_name: str
    task_id: str
    title: str
    scratch: bool
    due: str | None = None
    subtasks: int = 0
    added: str | None = None

    @classmethod
    def of_task(
        cls, list_name: str, task: TaskNode, *, scratch: bool
    ) -> 'Closing':
        """The close of a task as one read of its list holds it."""
        return cls(
            list_name,
            task.task_id or '',
            task.title,
            scratch,
            task.due,
            len(task.open_subtasks),
            task.added,
        )

    def require_id(self) -> None:
        """Refuse a task without an id: a title can name another task.

        Raises
        ------
        RefusalError
            The task has no id.
        """
        if not self.task_id:
            raise RefusalError(
                'it has no id. On the command line, a note gives it one: '
                "btodo task '<a part of its title>' note '<a note>'"
            )

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return (
            f'closing {self._name}: a quit waits for the end of this write, '
            'and no other write starts before it'
        )

    @property
    def summary(self) -> str:
        """The message after a write that is done."""
        return (
            f'{self._name} is {"scratched" if self.scratch else "completed"}'
        )

    def after_change(self, list_name: str) -> 'Outcome':
        """The outcome for a task that changed after the UI last read it.

        Parameters
        ----------
        list_name : str
            The name of the list that holds the task in a new read.
        """
        reason = (
            'its title, its list, a date or the count of open subtasks '
            'changed after the UI last read the task'
        )
        return Outcome(False, list_name, (self._refused(reason),))

    def _refused(self, reason: str) -> str:
        """The message of a close that did not happen."""
        return f'{self._name} is not closed: {reason}'

    def after_refusal(self, error: Exception) -> 'Outcome':
        """The outcome of an error before the write: nothing is written."""
        field = error.field if isinstance(error, RefusalError) else None
        prefix = f'{_FIELD_NAMES.get(field, field)}: ' if field else ''
        message = self._refused(f'{prefix}{error_text(error)}')
        return Outcome(False, self.list_name, (message,))

    def after_failure(self, error: Exception) -> 'Outcome':
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be closed or not: {error_text(error)}; look at '
            'the task before you repeat the change'
        )
        return Outcome(False, self.list_name, (message,))

    def after_write(self, receipt: TaskReceipt) -> 'Outcome':
        """The outcome of a write that is done, with each of its warnings."""
        messages = receipt.warnings
        if receipt.task:
            due = receipt.task.due
            messages += (
                f'{self._name} repeats: it is open again, and due {due}',
            )
        return Outcome(True, self.list_name, messages)

    @property
    def _name(self) -> str:
        """The title in quotes, cut to a length."""
        return f"'{shortened(self.title, _NAME_LIMIT)}'"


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
        What the user must know. A plain close has none.
    """

    closed: bool
    list_name: str
    messages: tuple[str, ...]
