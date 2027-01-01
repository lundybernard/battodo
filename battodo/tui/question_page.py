"""The question before a last tick, and the lines that name a writer.

This module imports no Textual.
"""

from typing import cast

from ..lib import LastSubtaskError
from .closing import Closing
from .labels import HEADINGS, LABEL_WIDTH, counted, mark
from .task_page import Entry
from .text import one_line

# What the name of a writer is worth (ADR 0038).
_LABEL = (
    'The name is a label that the writing program supplied.',
    'It does not prove who wrote the record.',
)


class QuestionPage:
    """What the user confirms before the tick of a last subtask.

    Parameters
    ----------
    closing : Closing
        The close, which the answer writes. It holds the refusal of a last
        subtask.
    actor : str
        The name that the record gets.
    """

    def __init__(self, closing: Closing, actor: str) -> None:
        self._closing = closing
        self._actor = actor

    @property
    def heading(self) -> str:
        """What a yes does."""
        return self._change + _last_question(self._last, self._closing.others)

    @property
    def _change(self) -> str:
        """The first line of a question that comes back, or nothing."""
        return f'{HEADINGS["changed"]}\n' if self._closing.again else ''

    @property
    def _last(self) -> LastSubtaskError:
        """The refusal that names the top-level task."""
        # The type argument of cast() has no run-time effect.
        last = self._closing.last
        return cast('LastSubtaskError', last)  # pragma: no mutate

    @property
    def entries(self) -> tuple['Entry', ...]:
        """What names the task and the writer, each on a line of its own."""
        return (
            *self._parent,
            Entry(mark('list_name'), one_line(self._closing.list_name)),
            Entry(mark('task_id'), one_line(self._closing.task_id)),
            Entry(mark('title'), one_line(self._closing.title)),
            Entry(mark('due'), one_line(self._closing.due or '-')),
            Entry(mark('subtasks'), f'{self._closing.subtasks} open'),
            *writer_entries(self._actor),
        )

    @property
    def _parent(self) -> tuple['Entry', ...]:
        """What names the top-level task that a last subtask completes too."""
        return (
            Entry(mark('parent'), one_line(self._last.title or '-')),
            Entry(mark('parent_id'), one_line(self._last.task_id or '-')),
        )


def _last_question(last: LastSubtaskError, others: int) -> str:
    """What a yes does to the task above a last subtask (ADR 0045).

    No title stands in it, because a title can read as words of the program.
    `others` counts the open subtasks below ticked ones, which the library
    does not see as open.
    """
    question = _question_with(others)
    if not last.repeats:
        return question
    return f'{question} {counted("repeats", last.subtask_count)}'


def _question_with(others: int) -> str:
    """The question alone, or with what goes besides the last subtask."""
    if not others:
        return HEADINGS['last']
    return f'{HEADINGS["last_with_others"]} {counted("removed", others)}'


def writer_entries(actor: str) -> tuple['Entry', ...]:
    """The name that a record gets, and what the name is worth."""
    worth = (Entry(' ' * LABEL_WIDTH, line) for line in _LABEL)
    return Entry(mark('writer'), one_line(actor)), *worth
