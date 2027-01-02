"""The page of the form that manages a task. This module imports no Textual."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any, Self

from .form_page import NO_CHANGE, Field, FormPage, Lack, LeaveLines
from .form_table import OUTCOMES
from .key_table import said
from .labels import HEADINGS, LABELS, mark
from .managing import OWN, Managing
from .outcome import Outcome, quoted
from .task_page import Block, Entry
from .text import one_line

_ONLY_OPEN = '{label} changes only a {kind} that stays open'
_DAY_ALONE = (
    '{label} alone is no change: change another field, or press {leave} to go '
    'back'
)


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
    def is_bare_scratch(self) -> bool:
        """Whether the outcome is a scratch, and no other line is changed."""
        return self.change.end.scratch and self._is_bare

    @property
    def _is_bare(self) -> bool:
        """Whether no line but the outcome is changed."""
        return {*self._changed} <= {'outcome'}

    @property
    def save_question(self) -> str:
        """The task and the outcome of a save, as raw text in one line."""
        return HEADINGS['save_question'].format(
            end_line=said('{end_line}'),
            outcome=self.change.end.word,
            kind=LABELS[self.change.kind],
            task=one_line(quoted(self.change.title)),
        )

    @property
    def leave(self) -> LeaveLines:
        """What the form says of a leave: a shown close is not saved yet.

        After a save that can have closed the task, no line says that it did,
        or that it did not.
        """
        if self.change.unsure:
            return LeaveLines(
                said(HEADINGS['unsure_leave']),
                said(HEADINGS['unsure_refused']),
                quit=said(HEADINGS['unsure_quit']),
            )
        if self.change.end.closes and self._is_bare:
            return LeaveLines(
                said(HEADINGS['leave_close']),
                said(HEADINGS['close_not_saved']),
                HEADINGS['close_left'],
            )
        return super().leave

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
        if outcome.unsure:
            return self._with(replace(self.change, asked=None, unsure=True))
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
        for name in self._changed:
            if name not in OWN:
                return self._lack(name)
        return None

    @property
    def _changed(self) -> tuple[str, ...]:
        """The name of each line with a change."""
        return tuple(
            field.name
            for field in self.fields
                if field.is_changed(field.text)
        )  # fmt: skip

    def _lack(self, name: str) -> Lack:
        """What the form says of a line that does not fit the outcome."""
        text = _ONLY_OPEN.format(label=LABELS[name], kind=self.change.kind)
        return Lack(name, text)

    @property
    def _lack_of_change(self) -> Lack | None:
        """What a save lacks where the task stays open: a change."""
        if self.change.has_change:
            return None
        if self.change.date == self.change.today:
            return Lack(None, said(NO_CHANGE))
        return Lack(None, self._day_alone)

    @property
    def _day_alone(self) -> str:
        """What the form says of a new day without another change."""
        return _DAY_ALONE.format(label=LABELS['date'], leave=said('{leave}'))
