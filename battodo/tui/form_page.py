"""The page of the form for a new task. This module imports no Textual.

Each text of the page is ready for a screen, as in `models.py`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from .addition import Addition
from .outcome import Outcome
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
    addition : Addition
        The new task. The fields of the form give its texts.
    actor : str
        The name that the record gets.
    """

    fields = (
        Field('title', 'Title', 'needed'),
        Field('due', 'Due', 'such as 2026-08-31'),
        Field('priority', 'Priority', 'a whole number'),
        Field('tags', 'Tags', 'such as home,garden'),
    )

    def __init__(self, addition: Addition, actor: str) -> None:
        self._addition = addition
        self._actor = actor

    @property
    def target(self) -> Block:
        """The heading of the form, and the name of the list."""
        entry = Entry('List         ', one_line(self._addition.list_name))
        return Block('New task', (entry,))

    @property
    def writer(self) -> Block:
        """The name that the record gets, and what the name is worth."""
        return Block('Writer', writer_entries(self._actor))

    @property
    def enter_again(self) -> str:
        """What the form says of an Enter that can be a part of a paste."""
        raise NotImplementedError

    @property
    def replaced(self) -> str:
        """What the form says of a field that shows another character."""
        raise NotImplementedError

    def filled(self, texts: Mapping[str, Any]) -> Addition:
        """The new task with `texts` in the fields that they name."""
        return replace(self._addition, **texts)

    def after(self, outcome: Outcome) -> 'FormPage':
        """The page for the next send: a refusal can hold a changed parent."""
        raise NotImplementedError
