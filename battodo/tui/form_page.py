"""The pages of the forms. This module imports no Textual.

Each text of a page is ready for a screen, as in `models.py`.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Generic, Self, TypeVar

from .addition import Addition
from .annotation import Annotation
from .edit import Edit
from .key_table import said
from .outcome import Outcome
from .task_page import Block, Entry, writer_entries
from .text import one_line

# The change of a form.
C = TypeVar('C', Addition, Annotation, Edit)
# A box draws a tab up to the next multiple of this column. It counts two for
# a wide character, and this module counts one.
_TAB_SIZE = 4


@dataclass(frozen=True)
class Field:
    """One field of the form.

    Parameters
    ----------
    name : str
        The name of the field in a change and in a refusal.
    label, hint : str
        The word before the field, and what the field shows while it is
        empty.
    text : str
        The raw text of the change, which a widget must filter.
    """

    name: str
    label: str
    hint: str
    text: str

    def reduces(self, text: str) -> bool:
        """Whether a save changes the lines or the spaces of `text`.

        A last line without a text does not count: the user can still type it.
        """
        if not self.has_lines or text == self.text:
            return False
        *lines, last = (
            line if _holds_unit_separator(line) else line.rstrip()
            for line in text.split('\n')
        )
        typed = [*lines, last] if last else lines
        return typed != _kept(text)

    @property
    def has_lines(self) -> bool:
        """Whether the text can hold several lines."""
        return self.name == 'description'


def written_lines(text: str) -> str:
    """A new description as the form saves it: no blank line, indent or tab."""
    return '\n'.join(_kept(text))


def _kept(text: str) -> list[str]:
    """Each line that the form saves, with spaces for each tab."""
    lines = (line.expandtabs(_TAB_SIZE) for line in text.split('\n'))
    kept = (
        line if _holds_unit_separator(line) else line.strip() for line in lines
    )
    return [line for line in kept if line]


def _holds_unit_separator(line: str) -> bool:
    """Whether the line holds U+001F, which a strip can take away.

    Such a line stays as it is, so that btodo refuses it.
    """
    return '\x1f' in line


# The label and the hint of each field, by its name. A hint passes `said`.
_FIELDS = {
    'title': ('Title', 'needed'),
    'due': ('Due', 'such as 2026-08-31'),
    'priority': ('Priority', 'a whole number'),
    'tags': ('Tags', 'such as home,garden'),
    'loe': ('Effort', 'a whole number of 1 or more'),
    'repeat': ('Repeat', 'such as 7d or weekly:mon'),
    'description': ('Description', 'enter starts a line, {save} saves'),
    # btodo refuses a line break in a note, so this is a field of one line.
    'text': ('Note', 'needed'),
}


@dataclass(frozen=True)
class Lack:
    """What a form needs before the user can send it.

    Parameters
    ----------
    field : str or None
        The name of the field to mark, if one is at fault.
    hint : str
        What the form says of it.
    """

    field: str | None
    hint: str


_NO_TITLE = 'a title is needed: type one, then press {save_line}'
_NO_NOTE = 'a note is needed: type one, then press {save_line}'
_NO_CHANGE = 'nothing is changed: change a field, or press {leave} to go back'


class FormPage(ABC, Generic[C]):
    """What a form shows and sends, for one kind of change per subclass.

    Parameters
    ----------
    change : Addition, Annotation or Edit
        The change that the form sends. The fields of the form give its
        texts.
    actor : str
        The name that the record gets.
    write : Callable[[C], Outcome]
        The call that writes a change.
    """

    def __init__(
        self, change: C, actor: str, write: Callable[[C], Outcome]
    ) -> None:
        self.change: C = change
        self._actor = actor
        self._write: Callable[[C], Outcome] = write

    @property
    def fields(self) -> tuple[Field, ...]:
        """The fields, from the top down."""
        return tuple(self._field(name) for name in self._names)

    @property
    @abstractmethod
    def _names(self) -> tuple[str, ...]:
        """The name of each field, from the top down."""

    def _field(self, name: str) -> Field:
        """The field with this name, and with the text of the change."""
        label, hint = _FIELDS[name]
        return Field(name, label, said(hint), getattr(self.change, name))

    @property
    @abstractmethod
    def target(self) -> Block:
        """The heading of the form, and what the change applies to."""

    @property
    def writer(self) -> Block:
        """The name that the record gets, and what the name is worth."""
        return Block('Writer', writer_entries(self._actor))

    @abstractmethod
    def save_again(self, key: str) -> str:
        """What the form says of a save that can be a part of a paste."""

    @property
    def replaced(self) -> str:
        """What the form says of a field that shows another character."""
        return (
            'A field shows \N{REPLACEMENT CHARACTER} for each character that '
            f'a screen cannot show. The text of the {self.change.kind} keeps '
            'the character itself, unless btodo refuses it: then delete the '
            '\N{REPLACEMENT CHARACTER}.'
        )

    def filled(self, texts: Mapping[str, Any]) -> Self:
        """The page with `texts` in the fields that they name."""
        written: dict[str, Any] = {
            name: self._written(text) if name == 'description' else text
            for name, text in texts.items()
        }
        return self._with(replace(self.change, **written))

    def _written(self, description: str) -> str:
        """The description as its list keeps it."""
        return written_lines(description)

    def _with(self, change: C) -> Self:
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


class AdditionPage(FormPage[Addition]):
    """The page of the form for a new task."""

    @property
    def _names(self) -> tuple[str, ...]:
        """The names, without the priority for a subtask, which has none."""
        priority = () if self.change.parent else ('priority',)
        return ('title', 'due', *priority, 'tags', 'description')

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

    def save_again(self, key: str) -> str:
        """What the form says of a save that can be a part of a paste."""
        return f'press {key} again to add the {self.change.kind}'

    @property
    def lack(self) -> Lack | None:
        """The title, if it holds no more than spaces."""
        if self.change.has_title:
            return None
        return Lack('title', said(_NO_TITLE))

    @property
    def is_touched(self) -> bool:
        """Whether a field holds a text."""
        return any(getattr(self.change, field.name) for field in self.fields)


class EditPage(FormPage[Edit]):
    """The page of the form for the fields of a stored task."""

    @property
    def _names(self) -> tuple[str, ...]:
        """The names, without the priority for a subtask, which has none."""
        priority = () if self.change.is_subtask else ('priority',)
        return (
            'title',
            'due',
            *priority,
            'tags',
            'loe',
            'repeat',
            'description',
        )

    @property
    def replaced(self) -> str:
        """What the form says of a field that shows another character."""
        return (
            f'{super().replaced} A description can show a line break instead, '
            'and an edit of the description stores the line break.'
        )

    def _written(self, description: str) -> str:
        """The description as its list keeps it.

        The stored one stays as it is, with each tab that it holds.
        """
        if description == self.change.stored.description:
            return description
        return super()._written(description)

    @property
    def target(self) -> Block:
        """The heading of the form, and the task as btodo holds it."""
        return Block(f'Edit {self.change.kind}', self._stored)

    @property
    def _stored(self) -> tuple[Entry, ...]:
        """What names the task, before the user changes its title."""
        return (
            Entry(self._mark, one_line(self.change.stored.title), is_cut=True),
            Entry('List         ', one_line(self.change.list_name)),
        )

    @property
    def _mark(self) -> str:
        """The kind of the task, as wide as the other marks."""
        return f'{self.change.kind.capitalize():<13}'

    def save_again(self, key: str) -> str:
        """What the form says of a save that can be a part of a paste."""
        return f'press {key} again to save the {self.change.kind}'

    @property
    def lack(self) -> Lack | None:
        """The title, if it holds no more than spaces, or else a change."""
        if not self.change.has_title:
            return Lack('title', said(_NO_TITLE))
        if not self.change.is_changed:
            return Lack(None, said(_NO_CHANGE))
        return None

    @property
    def is_touched(self) -> bool:
        """Whether a text differs from the stored one."""
        return self.change.is_changed


class AnnotationPage(FormPage[Annotation]):
    """The page of the form for a new note on a stored task."""

    @property
    def _names(self) -> tuple[str, ...]:
        """The name of the one field."""
        return ('text',)

    @property
    def target(self) -> Block:
        """The heading of the form, and the task that gets the note."""
        return Block(f'New {self.change.kind}', self._holder)

    @property
    def _holder(self) -> tuple[Entry, ...]:
        """What names the task."""
        return (
            Entry('Task         ', one_line(self.change.title), is_cut=True),
            Entry('List         ', one_line(self.change.list_name)),
        )

    def save_again(self, key: str) -> str:
        """What the form says of a save that can be a part of a paste."""
        return f'press {key} again to add the {self.change.kind}'

    @property
    def lack(self) -> Lack | None:
        """The note, if it holds no more than spaces."""
        if self.change.has_text:
            return None
        return Lack('text', said(_NO_NOTE))

    @property
    def is_touched(self) -> bool:
        """Whether the field holds a text."""
        return bool(self.change.text)
