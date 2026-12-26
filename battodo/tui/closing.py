"""The close of one task from the terminal UI. This module imports no Textual.

Each message is raw text. `models.py` filters it, and cuts it to a length.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from ..lib import LastSubtaskError, RefusalError
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import Outcome, progress_text, quoted, refusal_text
from .text import error_text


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
    above : tuple[str, ...]
        The titles of the tasks above a subtask, the nearest first. It is
        empty for a top-level task.
    others : int
        How many other subtasks of the top-level task are open, without the
        groups that hold the subtask.
    last : LastSubtaskError or None
        The refusal that the user confirmed: the close also completes the
        top-level task.
    again : bool
        Whether the question of a last subtask comes back, because the
        source changed after the user confirmed another one.
    """

    list_name: str
    task_id: str
    title: str
    scratch: bool
    due: str | None = None
    subtasks: int = 0
    added: str | None = None
    # Two closes are equal by their own task, not by the tasks above it.
    above: tuple[str, ...] = field(default=(), compare=False)
    others: int = field(default=0, compare=False)
    last: LastSubtaskError | None = field(default=None, compare=False)
    again: bool = field(default=False, compare=False)

    @classmethod
    def of_task(
        cls,
        list_name: str,
        task: TaskNode,
        *,
        scratch: bool,
        above: tuple[str, ...] = (),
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
            above,
        )

    def below(self, tasks: Sequence[TaskNode]) -> 'Closing':
        """The same close, with what a read says of the tasks above it.

        Parameters
        ----------
        tasks : Sequence[TaskNode]
            The tasks above the subtask, the top-level one first. It is empty
            for a top-level task.
        """
        raise NotImplementedError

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

    def confirms(self, found: 'Closing', error: LastSubtaskError) -> bool:
        """Whether the user confirmed the question that `error` asks.

        Parameters
        ----------
        found : Closing
            The same close, by a new read.
        error : LastSubtaskError
            The refusal of that close.
        """
        raise NotImplementedError

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return progress_text(f'closing {self._name}')

    def after_change(self, list_name: str) -> Outcome:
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

    def after_refusal(
        self, error: Exception, *, again: bool = False
    ) -> Outcome:
        """The outcome of an error before the write: nothing is written.

        Parameters
        ----------
        error : Exception
            The error.
        again : bool
            Whether the user confirmed a question of this close before.
        """
        message = self._refused(refusal_text(error))
        return Outcome(False, self.list_name, (message,))

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be closed or not: {error_text(error)}; look at '
            'the task before you repeat the change'
        )
        return Outcome(False, self.list_name, (message,))

    def after_write(
        self, receipt: TaskReceipt, reopened: TaskNode | None = None
    ) -> Outcome:
        """The outcome of a write that is done, with each of its warnings.

        Parameters
        ----------
        receipt : TaskReceipt
            The receipt of the write.
        reopened : TaskNode or None
            The top-level task of a last subtask, if it is open after the
            write.
        """
        messages = receipt.warnings
        if receipt.task:
            due = receipt.task.due
            messages += (
                f'{self._name} repeats: it is open again, and due {due}',
            )
        return Outcome(True, self.list_name, messages, self._summary)

    @property
    def _summary(self) -> str:
        """What the close did."""
        return (
            f'{self._name} is {"scratched" if self.scratch else "completed"}'
        )

    @property
    def _name(self) -> str:
        """The title in quotes, cut to a length."""
        return quoted(self.title)
