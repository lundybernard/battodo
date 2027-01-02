"""What a write of the terminal UI leaves behind, and the words for it.

This module imports no Textual. Each message is raw text: `models.py` filters
it, and cuts it to a length.
"""

from dataclasses import dataclass
from typing import Protocol

from ..lib import RefusalError
from .labels import LABELS
from .text import error_text, shortened

# Why a write needs an id: a title can name another task.
NO_ID = (
    'it has no id. On the command line, a note gives it one: '
    "btodo task '<a part of its title>' note '<a note>'"
)
# What sends a form again after its task changed. A message passes it to `said`.
AGAIN = 'Press {save} again'
# The most characters of a title inside a message.
_NAME_LIMIT = 60


class Change(Protocol):
    """What the user asks to write, as `Session` reads it."""

    @property
    def progress(self) -> str:
        """The message while the write runs."""

    def after_refusal(self, error: Exception) -> 'Outcome':
        """The outcome of an error before the write: nothing is written."""


@dataclass(frozen=True)
class Outcome:
    """What a write leaves behind.

    Parameters
    ----------
    written : bool
        Whether the write is done.
    list_name : str
        The name of the list that holds the task, or held it.
    messages : tuple[str, ...]
        What the user must know. A plain write has none.
    summary : str
        What the write did. It is empty for a write that is not done.
    task_id : str
        The id of a new task.
    field : str or None
        The field that a refusal names.
    stays : bool
        Whether the page that asked stays: the write closed a subtask, and
        the task of the page is still open.
    asks : Change or None
        The change to write instead, if the user confirms it.
    renewed : Change or None
        The change without a new text, for the task as the write left it. Only
        the edit of a task that is still open has one.
    unsure : bool
        Whether nobody knows if the write is done: the error can follow it.
    leave_row : str
        The start of the name of each row in `HEADINGS` for a leave after an
        unknown result. The rows name the place that shows the write.
    """

    written: bool
    list_name: str
    messages: tuple[str, ...]
    summary: str = ''
    task_id: str = ''
    field: str | None = None
    stays: bool = False
    asks: Change | None = None
    renewed: Change | None = None
    unsure: bool = False
    leave_row: str = 'unsure'

    @property
    def notices(self) -> tuple[str, ...]:
        """What the write did, then each message."""
        if self.summary:
            return (self.summary, *self.messages)
        return self.messages


def quoted(name: str) -> str:
    """A title or a name in quotes, cut to a length."""
    return f"'{shortened(name, _NAME_LIMIT)}'"


def progress_text(action: str) -> str:
    """The message while a write runs."""
    return (
        f'{action}: a quit waits for the end of this write, '
        'and no other write starts before it'
    )


def refusal_text(error: Exception) -> str:
    """The text of an error, after the field that a refusal names."""
    field = refused_field(error)
    prefix = f'{field_word(field)}: ' if field else ''
    return f'{prefix}{error_text(error)}'


def unsure_record(
    list_name: str,
    added: str,
    title: str,
    error: Exception,
    *,
    is_subtask: bool,
) -> Outcome:
    """The outcome of an error that can follow the write of a record.

    Parameters
    ----------
    list_name : str
        The raw name of the list that holds the task.
    added : str
        The words for what the write adds to the journal.
    title : str
        The raw title of the task.
    error : Exception
        The error.
    is_subtask : bool
        Whether the task is a subtask. Only its history shows its records.
    """
    raise NotImplementedError


def unsure_text(
    added: str, title: str, error: Exception, place: str = 'the task'
) -> str:
    """The message of an error that can follow the write of an addition.

    Parameters
    ----------
    added : str
        The words for what the write adds to the journal.
    title : str
        The raw title of the task.
    error : Exception
        The error.
    place : str
        The words for the page that shows the addition.
    """
    return (
        f'{added} on {quoted(title)} can be in the journal or not: '
        f'{error_text(error)}; look at {place} before you send the form again'
    )


def field_word(field: str) -> str:
    """The word of the terminal UI for a field of the library."""
    # The terminal UI selects a task by its id alone.
    name = 'task_id' if field == 'selector' else field
    return LABELS.get(name, name).lower()


def refused_field(error: Exception) -> str | None:
    """The field that a refusal names, or None for any other error."""
    return error.field if isinstance(error, RefusalError) else None
