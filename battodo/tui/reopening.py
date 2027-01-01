"""The reopen of one ticked subtask. This module imports no Textual.

Each message is raw text. `models.py` filters it, and cuts it to a length.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from ..lib import RefusalError
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import Outcome, progress_text, quoted, refusal_text
from .text import error_text

# No note gives a ticked line an id: a note takes an open task only.
_NO_ID = 'it has no id, and a reopen needs one: add a new subtask instead'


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
        *above, task = ancestry
        groups = tuple(each.title for each in reversed(above) if each.done)
        return cls(list_name, task.task_id or '', task.title, groups)

    def require_id(self) -> None:
        """Refuse a line without an id, which an imported list can hold.

        Raises
        ------
        RefusalError
            The subtask has no id.
        """
        if not self.task_id:
            raise RefusalError(_NO_ID)

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return progress_text(f'opening {self._name} again')

    def after_change(self) -> Outcome:
        """The outcome for a line that changed after the UI last read it."""
        return self._refused(
            'its title, its list or a ticked task above it changed after the '
            'UI last read the line'
        )

    def _refused(self, reason: str) -> Outcome:
        """The outcome of a reopen that did not happen."""
        message = f'{self._name} is not open again: {reason}'
        return Outcome(False, self.list_name, (message,))

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        return self._refused(refusal_text(error))

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be open again or not: {error_text(error)}; '
            'look at the task before you repeat the change'
        )
        return Outcome(False, self.list_name, (message,))

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        return Outcome(
            True, self.list_name, receipt.warnings, self._summary, stays=True
        )

    @property
    def _summary(self) -> str:
        """What the write did, also to the ticked tasks above."""
        summary = f'{self._name} is open again'
        if self.groups:
            names = ', '.join(map(quoted, self.groups))
            return f'{summary}, and with it {names}'
        return summary

    @property
    def _name(self) -> str:
        """The title in quotes, cut to a length."""
        return quoted(self.title)
