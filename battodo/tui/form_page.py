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
from .labels import HEADINGS, LABELS, mark
from .outcome import Outcome
from .question_page import writer_entries
from .task_page import Block, Entry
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
    stored : str
        The raw text that the task holds. It is empty for a new task or note.
    """

    name: str
    label: str
    hint: str
    text: str
    stored: str = ''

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

    def is_changed(self, text: str) -> bool:
        """Whether a save of `text` gives the task another text.

        A task keeps no outer space of its title.
        """
        return self._trimmed(self.written(text)) != self.stored

    def _trimmed(self, text: str) -> str:
        """The text without the spaces that a save drops from a title."""
        return text.strip() if self.name == 'title' else text

    def written(self, text: str) -> str:
        """The text as its list keeps it.

        The stored one stays as it is, with each tab that it holds.
        """
        if not self.has_lines or text == self.stored:
            return text
        return written_lines(text)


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


# The hint of each field, by its name, in the order of a form from the top down.
# A hint passes `said`.
_HINTS = {
    'title': 'needed',
    'due': 'such as 2026-08-31',
    'priority': 'a whole number',
    'tags': 'such as home,garden',
    'loe': 'a whole number of 1 or more',
    'repeat': 'such as 7d or weekly:mon',
    'description': 'enter starts a line, {save} saves',
    # btodo refuses a line break in a note, so this is a field of one line.
    'text': 'needed',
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


_NO_TITLE = 'a title is needed: type one, then press {save}'
_NO_NOTE = 'a note is needed: type one, then press {save}'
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

    # What a save does with the change.
    _verb = 'add'

    def __init__(
        self, change: C, actor: str, write: Callable[[C], Outcome]
    ) -> None:
        self.change: C = change
        self._actor = actor
        self._write: Callable[[C], Outcome] = write

    @property
    def starts_in_edit(self) -> bool:
        """Whether the form opens in its first field, to type at once."""
        return True

    @property
    def fields(self) -> tuple[Field, ...]:
        """The fields, from the top down."""
        return tuple(
            self._field(name)
            for name in _HINTS
                if name in self._names
        )  # fmt: skip

    @property
    @abstractmethod
    def _names(self) -> set[str]:
        """The name of each field."""

    def _field(self, name: str) -> Field:
        """The field with this name, and with the text of the change."""
        return Field(
            name,
            LABELS[name],
            said(_HINTS[name]),
            text=getattr(self.change, name),
            stored=self._stored_text(name),
        )

    def _stored_text(self, name: str) -> str:
        """What the task holds in the field with this name."""
        return ''

    @property
    @abstractmethod
    def target(self) -> Block:
        """The heading of the form, and what the change applies to."""

    @property
    def _list(self) -> Entry:
        """What names the list of the change."""
        return Entry(mark('list_name'), one_line(self.change.list_name))

    @property
    def writer(self) -> Block:
        """The name that the record gets, and what the name is worth."""
        return Block(HEADINGS['writer'], writer_entries(self._actor))

    def save_again(self, key: str) -> str:
        """What the form says of a save that can be a part of a paste."""
        return f'press {key} again to {self._verb} the {self.change.kind}'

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
            name: self._field(name).written(text)
            for name, text in texts.items()
        }
        return self._with(replace(self.change, **written))

    def _with(self, change: C) -> Self:
        """The same kind of page, for another change."""
        return type(self)(change, self._actor, self._write)

    @property
    @abstractmethod
    def lack(self) -> Lack | None:
        """What the change needs first, or None if the form can send it."""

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
    def _names(self) -> set[str]:
        """The name of each field of the new task."""
        return _task_names(is_subtask=bool(self.change.parent))

    @property
    def target(self) -> Block:
        """The heading of the form, and what gets the new task."""
        return Block(
            HEADINGS[f'new_{self.change.kind}'], (*self._parent, self._list)
        )

    @property
    def _parent(self) -> tuple[Entry, ...]:
        """What names the task that gets a new subtask."""
        parent = self.change.parent
        if parent is None:
            return ()
        return (Entry(mark('parent'), one_line(parent.title)),)

    @property
    def lack(self) -> Lack | None:
        """The title, if it holds no more than spaces."""
        if self.change.has_title:
            return None
        return Lack('title', said(_NO_TITLE))


def _task_names(*, is_subtask: bool) -> set[str]:
    """The name of each field of a task. A subtask takes no priority."""
    priority = () if is_subtask else ('priority',)
    return {'title', 'due', *priority, 'tags', 'loe', 'repeat', 'description'}


class EditPage(FormPage[Edit]):
    """The page of the form for the fields of a stored task."""

    _verb = 'save'

    @property
    def starts_in_edit(self) -> bool:
        """No: the user goes to the line to change first."""
        return False

    @property
    def _names(self) -> set[str]:
        """The name of each field of the stored task."""
        return _task_names(is_subtask=self.change.is_subtask)

    def _stored_text(self, name: str) -> str:
        """What the task holds in the field with this name."""
        text: str = getattr(self.change.stored, name)
        return text

    @property
    def replaced(self) -> str:
        """What the form says of a field that shows another character."""
        return (
            f'{super().replaced} A description can show a line break instead, '
            'and an edit of the description stores the line break.'
        )

    @property
    def target(self) -> Block:
        """The heading of the form, and the task as btodo holds it."""
        return Block(HEADINGS[f'edit_{self.change.kind}'], self._stored)

    @property
    def _stored(self) -> tuple[Entry, ...]:
        """What names the task, before the user changes its title."""
        return (
            Entry(
                mark(self.change.kind),
                one_line(self.change.stored.title),
                is_cut=True,
            ),
            self._list,
        )

    @property
    def lack(self) -> Lack | None:
        """The title, if it holds no more than spaces, or else a change."""
        if not self.change.has_title:
            return Lack('title', said(_NO_TITLE))
        if not self.change.is_changed:
            return Lack(None, said(_NO_CHANGE))
        return None


class AnnotationPage(FormPage[Annotation]):
    """The page of the form for a new note on a stored task."""

    @property
    def _names(self) -> set[str]:
        """The name of the one field."""
        return {'text'}

    @property
    def target(self) -> Block:
        """The heading of the form, and the task that gets the note."""
        return Block(HEADINGS['new_note'], self._holder)

    @property
    def _holder(self) -> tuple[Entry, ...]:
        """What names the task."""
        return (
            Entry(
                mark(self.change.holder),
                one_line(self.change.title),
                is_cut=True,
            ),
            self._list,
        )

    @property
    def lack(self) -> Lack | None:
        """The note, if it holds no more than spaces."""
        if self.change.has_text:
            return None
        return Lack('text', said(_NO_NOTE))
