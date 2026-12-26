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

    def __init__(self, addition: Addition, actor: str) -> None:
        self._addition = addition
        self._actor = actor

    @property
    def fields(self) -> tuple[Field, ...]:
        """The fields, without the priority for a subtask, which has none."""
        priority = Field('priority', 'Priority', 'a whole number')
        return (
            Field('title', 'Title', 'needed'),
            Field('due', 'Due', 'such as 2026-08-31'),
            *([] if self._addition.parent else [priority]),
            Field('tags', 'Tags', 'such as home,garden'),
        )

    @property
    def target(self) -> Block:
        """The heading of the form, and what gets the new task."""
        entry = Entry('List         ', one_line(self._addition.list_name))
        return Block(f'New {self._addition.kind}', (*self._parent, entry))

    @property
    def _parent(self) -> tuple[Entry, ...]:
        """What names the task that gets a new subtask."""
        parent = self._addition.parent
        if parent is None:
            return ()
        return (Entry('Parent       ', one_line(parent.title)),)

    @property
    def writer(self) -> Block:
        """The name that the record gets, and what the name is worth."""
        return Block('Writer', writer_entries(self._actor))

    @property
    def enter_again(self) -> str:
        """What the form says of an Enter that can be a part of a paste."""
        return f'press enter again to add the {self._addition.kind}'

    @property
    def replaced(self) -> str:
        """What the form says of a field that shows another character."""
        return (
            'A field shows \N{REPLACEMENT CHARACTER} for each character that '
            f'a screen cannot show. The {self._addition.kind} gets the '
            'character that you typed.'
        )

    def filled(self, texts: Mapping[str, Any]) -> Addition:
        """The new task with `texts` in the fields that they name."""
        return replace(self._addition, **texts)

    def after(self, outcome: Outcome) -> 'FormPage':
        """The page for the next send: a refusal can hold a changed parent."""
        if isinstance(outcome.asks, Addition):
            return FormPage(outcome.asks, self._actor)
        return self
