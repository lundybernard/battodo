"""A new task from the terminal UI. This module imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import dataclass

from ..receipt import TaskReceipt
from .outcome import (
    Outcome,
    progress_text,
    quoted,
    refusal_text,
    refused_field,
)
from .text import error_text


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
        return bool(self.title.strip())

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return progress_text(f'adding {self._name}')

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        message = f'{self._name} is not added: {refusal_text(error)}'
        return Outcome(
            False, self.list_name, (message,), field=refused_field(error)
        )

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be in the list {quoted(self.list_name)} or '
            f'not: {error_text(error)}; look at the list before you send the '
            'form again'
        )
        return Outcome(False, self.list_name, (message,))

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        summary = (
            f'{self._name} is added to the list {quoted(self.list_name)} '
            f'with the id {receipt.task_id}'
        )
        return Outcome(
            True,
            self.list_name,
            receipt.warnings,
            summary,
            task_id=receipt.task_id,
        )

    @property
    def _name(self) -> str:
        """The title in quotes, or other words before there is one."""
        if self.title:
            return quoted(self.title)
        return f'a new task of the list {quoted(self.list_name)}'
