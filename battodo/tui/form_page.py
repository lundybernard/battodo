"""The pages of the forms. This module imports no Textual.

Each text of a page is ready for a screen, as in `models.py`.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Self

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


@dataclass(frozen=True)
class Lack:
    """What a form needs before the user can send it.

    Parameters
    ----------
    field : str
        The name of the field to mark.
    hint : str
        What the form says of it.
    """

    field: str
    hint: str


class FormPage(ABC):
    """What a form shows and sends, for one kind of change per subclass.

    Parameters
    ----------
    change : Addition
        The change that the form sends. The fields of the form give its
        texts.
    actor : str
        The name that the record gets.
    write : Callable[[Addition], Outcome]
        The call that writes a change.
    """

    def __init__(
        self,
        change: Addition,
        actor: str,
        write: Callable[[Addition], Outcome],
    ) -> None:
        self.change = change
        self._actor = actor
        self._write = write

    @property
    @abstractmethod
    def fields(self) -> tuple[Field, ...]:
        """The fields, from the top down."""

    @property
    @abstractmethod
    def target(self) -> Block:
        """The heading of the form, and what the change applies to."""

    @property
    def writer(self) -> Block:
        """The name that the record gets, and what the name is worth."""
        return Block('Writer', writer_entries(self._actor))

    @property
    @abstractmethod
    def enter_again(self) -> str:
        """What the form says of an Enter that can be a part of a paste."""

    @property
    def replaced(self) -> str:
        """What the form says of a field that shows another character."""
        return (
            'A field shows \N{REPLACEMENT CHARACTER} for each character that '
            f'a screen cannot show. The {self.change.kind} gets the '
            'character that you typed.'
        )

    def filled(self, texts: Mapping[str, Any]) -> Self:
        """The page with `texts` in the fields that they name."""
        return self._with(replace(self.change, **texts))

    def _with(self, change: Addition) -> Self:
        """The same kind of page, for another change."""
        return type(self)(change, self._actor, self._write)

    @property
    @abstractmethod
    def lack(self) -> Lack | None:
        """What the change needs first, or None if the form can send it."""

    @property
    @abstractmethod
    def is_touched(self) -> bool:
        """Whether the user would lose a text with the form."""

    def write(self) -> Outcome:
        """Write the change. It can run in a thread beside the screens."""
        return self._write(self.change)

    def after(self, outcome: Outcome) -> Self:
        """The page for the next send: a refusal can hold another change."""
        if isinstance(outcome.asks, type(self.change)):
            return self._with(outcome.asks)
        return self


class AdditionPage(FormPage):
    """The page of the form for a new task."""

    @property
    def fields(self) -> tuple[Field, ...]:
        """The fields, without the priority for a subtask, which has none."""
        priority = Field('priority', 'Priority', 'a whole number')
        return (
            Field('title', 'Title', 'needed'),
            Field('due', 'Due', 'such as 2026-08-31'),
            *([] if self.change.parent else [priority]),
            Field('tags', 'Tags', 'such as home,garden'),
        )

    @property
    def target(self) -> Block:
        """The heading of the form, and what gets the new task."""
        entry = Entry('List         ', one_line(self.change.list_name))
        return Block(f'New {self.change.kind}', (*self._parent, entry))

    @property
    def _parent(self) -> tuple[Entry, ...]:
        """What names the task that gets a new subtask."""
        parent = self.change.parent
        if parent is None:
            return ()
        return (Entry('Parent       ', one_line(parent.title)),)

    @property
    def enter_again(self) -> str:
        """What the form says of an Enter that can be a part of a paste."""
        return f'press enter again to add the {self.change.kind}'

    @property
    def lack(self) -> Lack | None:
        """The title, if it holds no more than spaces."""
        if self.change.has_title:
            return None
        return Lack('title', 'a title is needed: type one, then press enter')

    @property
    def is_touched(self) -> bool:
        """Whether a field holds a text."""
        return any(getattr(self.change, field.name) for field in self.fields)
