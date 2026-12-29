"""The end of a task, or a change that keeps it open. It imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from ..parser import TaskNode, parse_date
from ..receipt import TaskReceipt
from .closing import Closing, repeats
from .edit import Edit
from .form_table import OUTCOMES, End
from .key_table import said
from .outcome import (
    AGAIN,
    Outcome,
    field_word,
    quoted,
    refusal_text,
    refused_field,
    unsure_text,
)
from .text import shortened

# The lines of the form that are no field of the task.
OWN = ('outcome', 'date', 'note', 'attrs')
# The most characters of a value in the message of a changed task. With the
# old and the new text of each value, it stays within the 500 characters that
# a banner shows.
_LIMIT = 28
# The words for a note and for details that a write adds.
_ADDED = {'note': 'a note', 'details': 'details'}


@dataclass(frozen=True)
class Managing:
    """What the user asks of one task: to close it, or to change it.

    Parameters
    ----------
    edit : Edit
        What names the task, and the change to its fields.
    subtasks : int
        How many tasks below it are open, at any depth.
    added : str or None
        The entry day of the task. A close of a repeating task rewrites it,
        also where the next due date is the old one.
    start, today : str
        The outcome and the day that the form shows at first.
    outcome : str
        The name of a row of `OUTCOMES`.
    date, note, attrs : str
        The raw texts for the record. `date` is the day of a close.
    before : Mapping[str, str]
        What the form showed of the task before the last read.
    above : tuple[str, ...]
        The titles of the tasks above a subtask, the nearest first. It is
        empty for a top-level task.
    """

    edit: Edit
    subtasks: int
    added: str | None
    start: str
    today: str
    outcome: str
    date: str
    note: str = ''
    attrs: str = ''
    # Two of them are equal by what one read holds and by what the user typed.
    before: Mapping[str, str] = field(default_factory=dict, compare=False)
    above: tuple[str, ...] = field(default=(), compare=False)
    others: int = field(default=0, compare=False)
    asked: Closing | None = field(default=None, compare=False)

    def below(self, tasks: Sequence[TaskNode]) -> 'Managing':
        """The same request, with what a read says of the tasks above it."""
        return self

    @classmethod
    def of_task(
        cls, list_name: str, task: TaskNode, outcome: str, today: str
    ) -> 'Managing':
        """The form of a task before the user changes a text.

        Parameters
        ----------
        list_name : str
            The list that holds the task.
        task : TaskNode
            The task as one read of its list holds it.
        outcome : str
            The name of a row of `OUTCOMES`.
        today : str
            The day of a close that the user does not date.
        """
        edit = Edit.of_task(list_name, task)
        subtasks = len(task.open_subtasks)
        return cls(edit, subtasks, task.added, outcome, today, outcome, today)

    def over(self, list_name: str, task: TaskNode) -> 'Managing':
        """The same request for the task as another read holds it.

        A text that the user changed stays, as in `Edit.over`.
        """
        return replace(
            self,
            edit=self.edit.over(list_name, task),
            subtasks=len(task.open_subtasks),
            added=task.added,
            before=self._shown,
        )

    @property
    def _shown(self) -> dict[str, str]:
        """What the form shows of the task, by the name of each label."""
        return {
            'title': self.title,
            'list_name': self.list_name,
            'due': self.edit.stored.due,
            'repeat': self.edit.stored.repeat,
            'subtasks': f'{self.subtasks} open',
        }

    def text(self, name: str) -> str:
        """The text of the line with this name."""
        text: str = getattr(self if name in OWN else self.edit, name)
        return text

    def stored_text(self, name: str) -> str:
        """What the line with this name holds before a change."""
        if name in OWN:
            return {'outcome': self.start, 'date': self.today}.get(name, '')
        text: str = getattr(self.edit.stored, name)
        return text

    def filled(self, texts: Mapping[str, str]) -> 'Managing':
        """The same request, with `texts` in the lines that they name."""
        own: dict[str, Any] = {}
        fields: dict[str, Any] = {}
        for name, text in texts.items():
            (own if name in OWN else fields)[name] = text
        return replace(self, edit=replace(self.edit, **fields), **own)

    @property
    def end(self) -> End:
        """The row of the outcome."""
        return OUTCOMES[self.outcome]

    @property
    def closing(self) -> Closing:
        """The close of the task, for an outcome that closes it."""
        return Closing(
            self.list_name,
            self.task_id,
            self.title,
            self.end.scratch,
            subtasks=self.subtasks,
        )

    @property
    def close_refusal(self) -> str:
        """Why the outcome does not close a subtask, as raw text, or nothing.

        The close of a top-level task takes its open subtasks with it, and so
        does a scratch.
        """
        if self.kind == 'task' or self.end.scratch:
            return ''
        return self.closing.refusal

    @property
    def refusal(self) -> str:
        """Why no form opens for the task, as raw text, or nothing."""
        return self.edit.refusal

    @property
    def given_note(self) -> str | None:
        """The note that the write gets, or None for one of white space."""
        return self.note if self.note.strip() else None

    @property
    def given_attrs(self) -> str | None:
        """The details that the write gets, or None for white space."""
        return self.attrs if self.attrs.strip() else None

    @property
    def has_change(self) -> bool:
        """Whether a write that keeps the task open has something to write."""
        return self.edit.is_changed or bool(
            self.given_note or self.given_attrs
        )

    @property
    def kind(self) -> str:
        """What the user changes, as one word."""
        return self.edit.kind

    @property
    def list_name(self) -> str:
        """The raw name of the list that holds the task."""
        return self.edit.list_name

    @property
    def task_id(self) -> str:
        """The id of the task."""
        return self.edit.task_id

    @property
    def title(self) -> str:
        """The title that the task holds."""
        return self.edit.stored.title

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        if self.end.closes:
            return self.closing.progress
        return self.edit.progress

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        name = refused_field(error)
        return Outcome(
            False,
            self.list_name,
            (f'{self._refused}: {refusal_text(error)}',),
            # The call that writes a note alone names the note `text`.
            field='note' if name == 'text' else name,
        )

    @property
    def _refused(self) -> str:
        """The start of the message of a write that did not happen."""
        done = 'closed' if self.end.closes else 'changed'
        return f'{quoted(self.title)} is not {done}'

    def after_change(self) -> Outcome:
        """The outcome for a task that changed after the UI last read it.

        `asks` holds the task of the new read, and the next send can write
        it.
        """
        message = (
            f'{self._refused}: another writer changed it{self._differences}. '
            f'{said(AGAIN)} to save this form'
        )
        return Outcome(False, self.list_name, (message,), asks=self)

    @property
    def _differences(self) -> str:
        """The old and the new text of each value that the form shows."""
        if self._changed_values:
            return f': {"; ".join(self._changed_values)}'
        return (
            ', but not its title, list, due date, repeat or count of open '
            'subtasks'
        )

    @property
    def _changed_values(self) -> list[str]:
        """The words for each shown value that the last read changed."""
        return [
            f'{field_word(name)} {_value(self.before[name])} is now '
            f'{_value(text)}'
            for name, text in self._shown.items()
                if self.before[name] != text
        ]  # fmt: skip

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        if self.end.closes:
            return self.closing.after_failure(error)
        if self.edit.is_changed:
            return self.edit.after_failure(error)
        names = ' and '.join(f'the {name}' for name in self._given)
        message = unsure_text(names, self.title, error)
        return Outcome(False, self.list_name, (message,))

    @property
    def _given(self) -> list[str]:
        """What the write adds to the journal, as words."""
        texts = {'note': self.given_note, 'details': self.given_attrs}
        return [name for name, text in texts.items() if text]

    def after_write(self, receipt: TaskReceipt, today: str) -> Outcome:
        """The outcome of a write that is done, with each of its warnings.

        Parameters
        ----------
        receipt : TaskReceipt
            The receipt of the write.
        today : str
            The day of the write. The form can be open since an earlier day.
        """
        messages = receipt.warnings
        if self.end.closes and receipt.task:
            was = self.edit.stored.due
            messages += (repeats(self.title, receipt.task, was),)
        summary = self._summary(receipt, today)
        return Outcome(True, self.list_name, messages, summary)

    def _summary(self, receipt: TaskReceipt, today: str) -> str:
        """What the write did on the day `today`."""
        if self.end.closes:
            return f'{self.closing.did}{self._other_day(today)}'
        if not self.edit.is_changed:
            return f'{self._added} to {quoted(self.title)}'
        changed = self.edit.after_write(receipt).summary
        return f'{changed}, and {self._added}' if self._given else changed

    def _other_day(self, today: str) -> str:
        """The words for the day of a close, if it is not `today`."""
        if self._day == today:
            return ''
        ahead = ', a day that lies ahead' if self._day > today else ''
        return f' for {self._day}{ahead}'

    @property
    def _day(self) -> str:
        """The day of a close in the form that `today` has."""
        return str(parse_date(self.date))

    @property
    def _added(self) -> str:
        """What the write added to the journal."""
        names = ' and '.join(_ADDED[name] for name in self._given)
        return f'{names} {"are" if self.given_attrs else "is"} added'


def _value(text: str) -> str:
    """A value of the task in quotes, cut to a length, or the word for none."""
    return quoted(shortened(text, _LIMIT)) if text else 'none'
