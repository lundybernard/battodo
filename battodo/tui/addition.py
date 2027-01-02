"""A new task from the terminal UI. This module imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import dataclass, replace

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
class Addition:
    """A new task, as the user typed it.

    Parameters
    ----------
    list_name : str
        The raw name of the list that gets the task.
    title, due, priority, tags, loe, repeat, description : str
        The raw text of each field. A field that the user did not fill is
        empty. `loe` is the effort. A subtask takes no priority.
    parent : Parent or None
        The task that gets a new subtask. It is None for a top-level task.
    """

    list_name: str
    title: str = ''
    due: str = ''
    priority: str = ''
    tags: str = ''
    loe: str = ''
    repeat: str = ''
    description: str = ''
    parent: 'Parent | None' = None

    def below(self, list_name: str, task: TaskNode) -> 'Addition':
        """The same texts as a new subtask of `task`.

        Parameters
        ----------
        list_name : str
            The list that holds the task.
        task : TaskNode
            The task as one read of its list holds it.
        """
        parent = Parent(task.task_id or '', task.title)
        return replace(self, list_name=list_name, parent=parent)

    @property
    def kind(self) -> str:
        """What the user adds, as one word."""
        return 'subtask' if self.parent else 'task'

    @property
    def refusal(self) -> str:
        """Why no form opens for the task, as raw text, or nothing."""
        if self.parent is None or self.parent.task_id:
            return ''
        return f'{quoted(self.parent.title)} takes no subtask here: {NO_ID}'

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
        field = refused_field(error)
        message = f'{self._name} is not added: {self._reason(error, field)}'
        return Outcome(False, self.list_name, (message,), field=field)

    def _reason(self, error: Exception, field: str | None) -> str:
        """The text of an error, after the field or the parent at fault."""
        if self.parent and field == 'selector':
            return f'parent {quoted(self.parent.title)}: {error_text(error)}'
        return refusal_text(error)

    def after_change(self) -> Outcome:
        """The outcome for a parent that changed after the UI last read it.

        This addition holds the parent of the new read, and the next send can
        write it.
        """
        message = (
            f'{self._name} is not added: the title or the list of its parent '
            f'task changed. {said(AGAIN)} to add it to the {self._holder} '
            f'of the list {quoted(self.list_name)}'
        )
        return Outcome(False, self.list_name, (message,), asks=self)

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be in the {self._holder} or not: '
            f'{error_text(error)}; look at the {self._holder_kind} before you '
            'send the form again'
        )
        return Outcome(
            False,
            self.list_name,
            (message,),
            unsure=True,
            leave_row=self._leave_row,
        )

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        summary = (
            f'{self._name} is added to the {self._holder} with the id '
            f'{receipt.task_id}'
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
        return f'a new {self.kind} of the {self._holder}'

    @property
    def _holder(self) -> str:
        """What gets the new task: another task, or a list."""
        if self.parent:
            return f'task {quoted(self.parent.title)}'
        return f'list {quoted(self.list_name)}'

    @property
    def _holder_kind(self) -> str:
        """What gets the new task, as one word."""
        return 'task' if self.parent else 'list'

    @property
    def _leave_row(self) -> str:
        """The start of the name of each leave row after an unknown result."""
        return 'unsure' if self.parent else 'unsure_list'


@dataclass(frozen=True)
class Parent:
    """The task that gets a new subtask, by its raw id and its raw title.

    `task_id` is empty for a task without an id.
    """

    task_id: str
    title: str
