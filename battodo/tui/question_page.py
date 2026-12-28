"""The question before a close, and the lines that name a writer.

This module imports no Textual.
"""

from ..lib import LastSubtaskError
from .closing import Closing
from .labels import LABEL_WIDTH, mark
from .task_page import Entry
from .text import one_line

# What the name of a writer is worth (ADR 0038).
_LABEL = (
    'The name is a label that the writing program supplied.',
    'It does not prove who wrote the record.',
)
# What a question says first if it comes back after a yes.
_CHANGED = 'The task changed: read this question again.'


class QuestionPage:
    """What the user confirms before a close.

    Parameters
    ----------
    closing : Closing
        The close, which the answer writes.
    actor : str
        The name that the record gets.
    """

    def __init__(self, closing: Closing, actor: str) -> None:
        self._closing = closing
        self._actor = actor

    @property
    def heading(self) -> str:
        """What a yes does."""
        if self._closing.last:
            return self._change + _last_question(
                self._closing.last, self._closing.others
            )
        if self._closing.scratch:
            return 'Scratch this task? It then closes without a completion.'
        return 'Complete this task?'

    @property
    def _change(self) -> str:
        """The first line of a question that comes back, or nothing."""
        return f'{_CHANGED}\n' if self._closing.again else ''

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
        last = self._closing.last
        if last is None:
            return ()
        return (
            Entry(mark('parent'), one_line(last.title or '-')),
            Entry(mark('parent_id'), one_line(last.task_id or '-')),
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
    one = last.subtask_count == 1
    subtasks = '1 subtask is' if one else f'{last.subtask_count} subtasks are'
    return (
        f'{question} The parent task opens again with its next due date, and '
        f'its {subtasks} removed.'
    )


def _question_with(others: int) -> str:
    """The question alone, or with what goes besides the last subtask."""
    if not others:
        return (
            'This is the last open subtask. Tick it and complete the parent '
            'task?'
        )
    lost = (
        '1 open subtask below a ticked one is'
        if others == 1
        else f'{others} open subtasks below ticked ones are'
    )
    return (
        f'Tick this subtask and complete the parent task? {lost} removed too.'
    )


def writer_entries(actor: str) -> tuple['Entry', ...]:
    """The name that a record gets, and what the name is worth."""
    worth = (Entry(' ' * LABEL_WIDTH, line) for line in _LABEL)
    return Entry(mark('writer'), one_line(actor)), *worth
