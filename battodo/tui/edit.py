"""A change to a stored task from the terminal UI. It imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from dataclasses import asdict, astuple, dataclass, field, replace
from typing import Any

from ..lib import CLEAR_TOKEN
from ..parser import TaskNode
from ..receipt import TaskReceipt
from .outcome import (
    NO_ID,
    Outcome,
    field_word,
    progress_text,
    quoted,
    refusal_text,
    refused_field,
)
from .text import error_text, shortened

# The most characters of a stored text in the message of a refused save. With
# seven such texts, it stays within the 500 characters that a banner shows.
_LIMIT = 28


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
    title, due, priority, tags, loe, repeat, description : str
        The raw text of each field of the form. `loe` is the effort.
    is_subtask : bool
        Whether the form is that of a subtask, which takes no priority.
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
    loe: str
    repeat: str
    description: str
    is_subtask: bool
    # Two edits are equal by what one read holds and by what the user typed.
    rewritten: tuple[str, ...] = field(default=(), compare=False)

    @classmethod
    def of_task(
        cls, list_name: str, task: TaskNode, *, is_subtask: bool = False
    ) -> 'Edit':
        """The edit of a task before the user changes a text.

        Parameters
        ----------
        list_name : str
            The list that holds the task.
        task : TaskNode
            The task as one read of its list holds it.
        is_subtask : bool
            Whether another task holds the task.
        """
        stored = _Texts.of_task(task)
        return cls(
            list_name,
            task.task_id or '',
            stored,
            **asdict(stored),
            is_subtask=is_subtask,
        )

    def over(self, list_name: str, task: TaskNode) -> 'Edit':
        """The same change to the task as another read holds it.

        A field that the user changed keeps its text. Every other field takes
        the new one, so the next write does not bring an old value back. The
        form keeps its fields, also where the subtask is a top-level task.

        Parameters
        ----------
        list_name : str
            The list that holds the task in this read.
        task : TaskNode
            The task as this read holds it.
        """
        new = Edit.of_task(list_name, task, is_subtask=self.is_subtask)
        rewritten = replace(new, stored=self.stored)._changed
        return replace(
            new, rewritten=(*self.rewritten, *rewritten), **self._typed
        )

    @property
    def _typed(self) -> dict[str, Any]:
        """The text of each field that the user changed, by its name."""
        return {name: getattr(self, name) for name in self._changed}

    @property
    def _changed(self) -> tuple[str, ...]:
        """The name of each field whose text differs from the stored one."""
        return tuple(
            name
            for name, text in asdict(self.stored).items()
                if getattr(self, name) != text
        )  # fmt: skip

    @property
    def is_changed(self) -> bool:
        """Whether a text differs from the stored one."""
        return bool(self._changed)

    def given(self, name: str, *, empty: str = CLEAR_TOKEN) -> str | None:
        """What a write gets for one field: None leaves the field as it is.

        Parameters
        ----------
        name : str
            The name of the field.
        empty : str
            What stands for a text that the user took away.
        """
        return getattr(self, name) or empty if name in self._changed else None

    @property
    def kind(self) -> str:
        """What the user changes, as one word."""
        return 'subtask' if self.is_subtask else 'task'

    @property
    def refusal(self) -> str:
        """Why no form opens for the task, as raw text, or nothing."""
        return (
            ''
            if self.task_id
            else f'{self._name} takes no change here: {NO_ID}'
        )

    @property
    def has_title(self) -> bool:
        """Whether the title holds more than spaces."""
        return bool(self.title.strip())

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return progress_text(f'changing {self._name}')

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        message = f'{self._name} is not changed: {refusal_text(error)}'
        return Outcome(
            False, self.list_name, (message,), field=refused_field(error)
        )

    def after_change(self) -> Outcome:
        """The outcome for a task that changed after the UI last read it.

        This edit holds the texts of the new read, and the next send can
        write it.
        """
        message = (
            f'{self._name} is not changed: another writer changed it.'
            f'{self._held} The fields that you did not change show the new '
            'values. Save again to write yours'
        )
        return Outcome(False, self.list_name, (message,), asks=self)

    @property
    def _held(self) -> str:
        """What the task holds where the next save replaces another writer."""
        if not self._replacing:
            return ''
        values = _values(self._replacing, self._joined.short)
        return f' Where you typed, it holds {values}.'

    @property
    def _replacing(self) -> tuple[str, ...]:
        """The name of each field that both writers changed."""
        return tuple(name for name in self._changed if name in self.rewritten)

    @property
    def _joined(self) -> '_Texts':
        """The stored texts, with every line of the description on one."""
        return replace(
            self.stored,
            description=self.stored.description.replace('\n', ' / '),
        )

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        message = (
            f'{self._name} can be changed or not: {error_text(error)}; look '
            'at the task before you send the form again'
        )
        return Outcome(False, self.list_name, (message,), unsure=True)

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done, with each of its warnings."""
        summary, renewed = f'{self._name} is changed', None
        if receipt.task:
            renewed = Edit.of_task(
                self.list_name, receipt.task, is_subtask=self.is_subtask
            )
            summary += f': {_values(self._changed, renewed.stored)}'
        return Outcome(
            True, self.list_name, receipt.warnings, summary, renewed=renewed
        )

    @property
    def _name(self) -> str:
        """The stored title in quotes."""
        return quoted(self.stored.title)


def _values(names: tuple[str, ...], texts: '_Texts') -> str:
    """Each of the fields that `names` holds, as `texts` holds it."""
    return ', '.join(_value(name, getattr(texts, name)) for name in names)


def _value(name: str, text: str) -> str:
    """A field with its new text, or the words for a cleared one.

    A message is one line, so of a longer text it shows the first line.
    """
    word = field_word(name)
    if not text:
        return f'no {word}'
    first, *more = text.split('\n')
    return f'{word} {quoted(f"{first}…" if more else first)}'


@dataclass(frozen=True)
class _Texts:
    """The raw texts of a task that a form changes, in the order of the form.

    A field that the task does not have is empty.
    """

    title: str
    due: str
    priority: str
    tags: str
    loe: str
    repeat: str
    description: str

    @classmethod
    def of_task(cls, task: TaskNode) -> '_Texts':
        """The texts that the lines of a task hold."""
        due, priority, tags, loe, repeat = (
            task.fields.get(name, '')
            for name in ('DUE', 'P', 'TAGS', 'LOE', 'REPEAT')
        )
        return cls(
            task.title,
            due,
            priority,
            tags,
            loe,
            repeat,
            task.description or '',
        )

    @property
    def short(self) -> '_Texts':
        """The same texts, so short that one message has room for them all."""
        return _Texts(*(shortened(text, _LIMIT) for text in astuple(self)))
