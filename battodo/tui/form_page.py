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
from .form_table import FORMS, OUTCOMES
from .key_table import said
from .labels import HEADINGS, LABELS, mark
from .managing import OWN, Managing
from .outcome import Outcome
from .question_page import writer_entries
from .task_page import Block, Entry
from .text import one_line

# The change of a form.
C = TypeVar('C', Addition, Annotation, Edit, Managing)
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
    choices : tuple[tuple[str, str], ...]
        The text and the word of each choice, in their order. A field without
        one takes the text that the user types.
    """

    name: str
    label: str
    hint: str
    text: str
    stored: str = ''
    choices: tuple[tuple[str, str], ...] = ()

    def chosen(self, text: str, count: int) -> str:
        """The text of the choice `count` places after the one of `text`.

        It stops at the first choice and at the last one.
        """
        place = max(self._texts.index(text) + count, 0)
        return self._texts[min(place, len(self._texts) - 1)]

    @property
    def _texts(self) -> list[str]:
        """The text of each choice."""
        return [text for text, _ in self.choices]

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


# The hint of each field, by its name. A hint passes `said`.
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
    'outcome': '',
    'date': 'such as 2026-08-31',
    'note': 'none',
    'attrs': 'such as order=12, cost=4.50',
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
_ONLY_OPEN = '{label} changes only a {kind} that stays open'
_ONLY_CLOSED = '{label} is the day of a close, and the {kind} stays open'


class FormPage(ABC, Generic[C]):
    """What a form shows and sends, for one kind of change per subclass.

    Parameters
    ----------
    change : Addition, Annotation, Edit or Managing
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
    def closes(self) -> bool:
        """Whether a choice of the form can close its task."""
        return False

    @property
    def fields(self) -> tuple[Field, ...]:
        """The fields, from the top down."""
        return tuple(self._field(name) for name in FORMS[self._row])

    @property
    @abstractmethod
    def _row(self) -> str:
        """The name of the row of the form in `FORMS` and in `HEADINGS`."""

    def _field(self, name: str) -> Field:
        """The field with this name, and with the text of the change."""
        return Field(
            name,
            LABELS[name],
            said(_HINTS[name]),
            text=self._text(name),
            stored=self._stored_text(name),
        )

    def _text(self, name: str) -> str:
        """The text of the change for the field with this name."""
        text: str = getattr(self.change, name)
        return text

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

    def unasked(self) -> Self:
        """The page without a question that a save would confirm."""
        return self


class AdditionPage(FormPage[Addition]):
    """The page of the form for a new task."""

    @property
    def _row(self) -> str:
        """The row of a new task, or the one of a new subtask."""
        return f'new_{self.change.kind}'

    @property
    def target(self) -> Block:
        """The heading of the form, and what gets the new task."""
        return Block(HEADINGS[self._row], (*self._parent, self._list))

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


class EditPage(FormPage[Edit]):
    """The page of the form for the fields of a stored task."""

    _verb = 'save'

    @property
    def starts_in_edit(self) -> bool:
        """No: the user goes to the line to change first."""
        return False

    @property
    def _row(self) -> str:
        """The row of a stored task, or the one of a stored subtask."""
        return f'edit_{self.change.kind}'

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
        return Block(HEADINGS[self._row], self._stored)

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
    def _row(self) -> str:
        """The row of a new note, on a task or on a subtask."""
        return 'new_note'

    @property
    def target(self) -> Block:
        """The heading of the form, and the task that gets the note."""
        return Block(HEADINGS[self._row], self._holder)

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


class ManagingPage(FormPage[Managing]):
    """The page of the form that closes a task, or keeps it open."""

    _verb = 'save'

    @property
    def starts_in_edit(self) -> bool:
        """No: the first line has a choice, and no field to edit."""
        return False

    @property
    def closes(self) -> bool:
        """Yes, also where the first outcome is one that btodo refuses."""
        return True

    @property
    def _row(self) -> str:
        """The row of a stored task, or the one of a stored subtask."""
        return f'manage_{self.change.kind}'

    def _field(self, name: str) -> Field:
        """The line with this name: the outcome has a choice."""
        field = super()._field(name)
        if name == 'outcome':
            return replace(field, choices=self._choices)
        return field

    @property
    def _choices(self) -> tuple[tuple[str, str], ...]:
        """The name and the word of each outcome."""
        return tuple((name, end.word) for name, end in OUTCOMES.items())

    def _text(self, name: str) -> str:
        """The text of the change for the line with this name."""
        return self.change.text(name)

    def _stored_text(self, name: str) -> str:
        """What the line with this name holds before a change."""
        return self.change.stored_text(name)

    def filled(self, texts: Mapping[str, Any]) -> Self:
        """The page with `texts` in the lines that they name."""
        written = {
            name: self._field(name).written(text)
            for name, text in texts.items()
        }
        return self._with(self.change.filled(written))

    @property
    def target(self) -> Block:
        """The heading of the form, and the task as btodo holds it."""
        return Block(HEADINGS[self._row], self._stored)

    @property
    def _stored(self) -> tuple[Entry, ...]:
        """What names the task, and what a close takes with it."""
        return (
            Entry(
                mark(self.change.kind),
                one_line(self.change.title),
                is_cut=True,
            ),
            *self._parent,
            self._list,
            Entry(
                mark('subtasks'), f'{self.change.subtasks} open{self._gone}'
            ),
        )

    @property
    def _parent(self) -> tuple[Entry, ...]:
        """What names the task directly above a subtask."""
        return tuple(
            Entry(mark('parent'), one_line(title), is_cut=True)
            for title in self.change.above[:1]
        )

    @property
    def _gone(self) -> str:
        """The words for the open subtasks that go with a scratched subtask."""
        if self.change.kind == 'task' or not self.change.subtasks:
            return ''
        them = 'it' if self.change.subtasks == 1 else 'them'
        return f'. A scratch removes {them} too'

    @property
    def lack(self) -> Lack | None:
        """The line that the outcome does not write, or else a change."""
        if self.change.end.closes:
            return self._lack_of_close
        return self._lack_of_change

    def after(self, outcome: Outcome) -> Self:
        """The page for the next send: only a shown question stays asked.

        A message without a question takes the place of the last one.
        """
        if outcome.asks is None:
            return self.unasked()
        return super().after(outcome)

    def unasked(self) -> Self:
        """The page without the question of a last subtask."""
        if self.change.asked is None:
            return self
        return self._with(replace(self.change, asked=None))

    @property
    def _lack_of_close(self) -> Lack | None:
        """The first changed line that a close would drop without a word."""
        for field in self.fields:
            if field.name not in OWN and field.is_changed(field.text):
                return self._lack(field.name, _ONLY_OPEN)
        return None

    def _lack(self, name: str, hint: str) -> Lack:
        """What the form says of a line that does not fit the outcome."""
        text = hint.format(label=LABELS[name], kind=self.change.kind)
        return Lack(name, text)

    @property
    def _lack_of_change(self) -> Lack | None:
        """What a task that stays open does not take, or needs."""
        if self.change.date != self.change.today:
            return self._lack('date', _ONLY_CLOSED)
        if not self.change.has_change:
            return Lack(None, said(_NO_CHANGE))
        return None
