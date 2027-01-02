"""The close of one task from the terminal UI. This module imports no Textual.

Each message is raw text. `models.py` filters it, and cuts it to a length.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from ..lib import LastSubtaskError, RefusalError
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import NO_ID, Outcome, progress_text, quoted, refusal_text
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
        groups that hold the subtask, and without the tasks below it.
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
        above: tuple[str, ...] = (),
    ) -> 'Closing':
        """The completion of a task as one read of its list holds it."""
        return cls(
            list_name,
            task.task_id or '',
            task.title,
            False,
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
        if not tasks:
            return self
        groups = sum(not task.done for task in tasks[1:])
        own = groups + 1 + self.subtasks
        return replace(
            self,
            above=tuple(task.title for task in reversed(tasks)),
            others=len(tasks[0].open_subtasks) - own,
        )

    def require_id(self) -> None:
        """Refuse a task without an id: a title can name another task.

        Raises
        ------
        RefusalError
            The task has no id.
        """
        if not self.task_id:
            raise RefusalError(NO_ID)

    @property
    def refusal(self) -> str:
        """Why no tick completes the subtask, as raw text, or nothing."""
        if self.subtasks == 1:
            return f'{self._name} has 1 open subtask: tick it first'
        if self.subtasks:
            return (
                f'{self._name} has {self.subtasks} open subtasks: '
                'tick them first'
            )
        return ''

    def confirms(self, found: 'Closing', error: LastSubtaskError) -> bool:
        """Whether the user confirmed the question that `error` asks.

        Parameters
        ----------
        found : Closing
            The same close, by a new read.
        error : LastSubtaskError
            The refusal of that close.
        """
        return self.question == replace(found, last=error).question

    @property
    def question(self) -> tuple[object, ...] | None:
        """What the close of a last subtask does to the tasks above it.

        The write also records each task between the two, open or ticked. The
        count of all subtasks matters only for a task that repeats.
        """
        if self.last is None:
            return None
        return (
            self.last.task_id,
            self.last.title,
            self.last.repeats,
            self.last.subtask_count if self.last.repeats else None,
            self.above[:-1],
            self.others,
        )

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
        if isinstance(error, LastSubtaskError):
            return self._after_last(error, again)
        message = self._refused(refusal_text(error))
        return Outcome(False, self.list_name, (message,))

    def _after_last(self, error: LastSubtaskError, again: bool) -> Outcome:
        """The outcome for a last subtask: the user can still confirm."""
        message = self._refused(
            f'its close also completes {quoted(str(error.title))}'
        )
        asks = replace(self, last=error, again=again)
        return Outcome(False, self.list_name, (message,), asks=asks)

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be closed or not: {error_text(error)}; look at '
            'the task before you repeat the change'
        )
        return Outcome(False, self.list_name, (message,), unsure=True)

    def after_write(
        self,
        receipt: TaskReceipt,
        reopened: TaskNode | None = None,
        *,
        was: str = '',
        day: str = '',
    ) -> Outcome:
        """The outcome of a write that is done, with each of its warnings.

        Parameters
        ----------
        receipt : TaskReceipt
            The receipt of the write.
        reopened : TaskNode or None
            The top-level task of a last subtask, if it is open after the
            write.
        was : str
            The due date before the write, or nothing to leave it out.
        day : str
            The words for the day of the close, or nothing to leave them out.
        """
        # The receipt has an entry for each task that the write closed.
        stays = len(receipt.entries) <= len(self.above)
        messages = receipt.warnings
        if receipt.task:
            messages += (repeats(self.title, receipt.task, was),)
        if reopened and not stays:
            messages += (repeats(self.above[-1], reopened),)
        titles = self.above[: len(receipt.entries) - 1]
        summary = f'{self._did}{day}{_with_it(titles)}'
        return Outcome(True, self.list_name, messages, summary, stays=stays)

    @property
    def _did(self) -> str:
        """What the close did to its own task."""
        return (
            f'{self._name} is {"scratched" if self.scratch else "completed"}'
        )

    @property
    def _name(self) -> str:
        """The title in quotes, cut to a length."""
        return quoted(self.title)


def _with_it(titles: tuple[str, ...]) -> str:
    """The words for the tasks above that the close completed too."""
    return f', and with it {", ".join(map(quoted, titles))}' if titles else ''


def repeats(title: str, task: TaskNode, was: str = '') -> str:
    """The message of a closed task that is open again.

    Parameters
    ----------
    title : str
        The raw title of the task.
    task : TaskNode
        The task after the write.
    was : str
        The due date before the write, or nothing to leave it out.
    """
    old = f' (it was due {was})' if was else ''
    return (
        f'{quoted(title)} repeats: it is open again, and due {task.due}{old}'
    )
