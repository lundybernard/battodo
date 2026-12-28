"""A new note on a task from the terminal UI. It imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import dataclass

from ..parser import TaskNode
from ..receipt import TaskReceipt
from .key_table import said
from .outcome import (
    AGAIN,
    NO_ID,
    Outcome,
    progress_text,
    quoted,
    refusal_text,
    refused_field,
)
from .text import error_text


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
    is_subtask : bool
        Whether the form is that of a note on a subtask.
    """

    list_name: str
    task_id: str
    title: str
    text: str = ''
    is_subtask: bool = False

    @classmethod
    def of_task(
        cls,
        list_name: str,
        task: TaskNode,
        text: str = '',
        *,
        is_subtask: bool = False,
    ) -> 'Annotation':
        """The note on a task as one read of its list holds the task."""
        return cls(
            list_name,
            task.task_id or '',
            task.title,
            text,
            is_subtask=is_subtask,
        )

    @property
    def kind(self) -> str:
        """What the user adds, as one word."""
        return 'note'

    @property
    def holder(self) -> str:
        """What gets the note, as one word."""
        return 'subtask' if self.is_subtask else 'task'

    @property
    def refusal(self) -> str:
        """Why no form opens for the task, as raw text, or nothing."""
        if self.task_id:
            return ''
        return f'{self._name} takes no note here: {NO_ID}'

    @property
    def has_text(self) -> bool:
        """Whether the note holds more than spaces."""
        return bool(self.text.strip())

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return progress_text(f'adding a note to {self._name}')

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        message = (
            f'the note is not added to {self._name}: {refusal_text(error)}'
        )
        return Outcome(
            False, self.list_name, (message,), field=refused_field(error)
        )

    def after_change(self) -> Outcome:
        """The outcome for a task that changed after the UI last read it.

        This note holds the task of the new read, and the next send can write
        it.
        """
        message = (
            'the note is not added: the title or the list of its '
            f'{self.holder} changed. {said(AGAIN)} to add it to the '
            f'{self.holder} {self._name} of the list {quoted(self.list_name)}'
        )
        return Outcome(False, self.list_name, (message,), asks=self)

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'the note on {self._name} can be in the journal or not: '
            f'{error_text(error)}; look at {self._record_place} before you '
            'send the form again'
        )
        return Outcome(False, self.list_name, (message,))

    @property
    def _record_place(self) -> str:
        """What shows the note. No page shows the notes of a subtask."""
        if self.is_subtask:
            return 'the history of the subtask on the command line'
        return 'the task'

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        summary = f'a note is added to {self._name}'
        return Outcome(True, self.list_name, receipt.warnings, summary)

    @property
    def _name(self) -> str:
        """The title of the task in quotes."""
        return quoted(self.title)
