"""The page of the form for a new task. This module imports no Textual.

Each text of the page is ready for a screen, as in `models.py`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from .addition import Addition
from .outcome import Change
from .task_page import Block, Entry, writer_entries
from .text import one_line


@dataclass(frozen=True)
class Field:
    """One field of the form.

    Parameters
    ----------
    name : str
        The name of the field in an `Addition` and in a refusal.
    label, hint : str
        The word before the field, and the text of the field while it is
        empty.
    """

    name: str
    label: str
    hint: str


class FormPage:
    """The fields of the form, and the texts around them.

    Parameters
    ----------
    list_name : str
        The list that gets the task.
    actor : str
        The name that the record gets.
    """

    fields = (
        Field('title', 'Title', 'needed'),
        Field('due', 'Due', 'such as 2026-08-31'),
        Field('priority', 'Priority', 'a whole number'),
        Field('tags', 'Tags', 'such as home,garden'),
    )

    def __init__(self, list_name: str, actor: str) -> None:
        self._list_name = list_name
        self._actor = actor

    @property
    def target(self) -> Block:
        """The heading of the form, and the name of the list."""
        entry = Entry('List         ', one_line(self._list_name))
        return Block('New task', (entry,))

    @property
    def writer(self) -> Block:
        """The name that the record gets, and what the name is worth."""
        return Block('Writer', writer_entries(self._actor))

    def change(self, texts: Mapping[str, str]) -> Addition:
        """The new task with `texts` in the fields that they name."""
        return Addition(self._list_name, **texts)


class FormChange(Change, Protocol):
    """A change that a form sends, as `FormScreen` reads it."""

    @property
    def has_title(self) -> bool:
        """Whether the title holds more than spaces."""
