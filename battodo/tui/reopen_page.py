"""The question before a reopen. This module imports no Textual."""

from .labels import HEADINGS, counted, mark
from .question_page import writer_entries
from .reopening import Reopening
from .task_page import Entry
from .text import one_line


class ReopenPage:
    """What the user confirms before a ticked subtask opens again.

    Parameters
    ----------
    reopening : Reopening
        The reopen, which the answer writes.
    actor : str
        The name that the record gets.
    """

    def __init__(self, reopening: Reopening, actor: str) -> None:
        self._reopening = reopening
        self._actor = actor

    @property
    def heading(self) -> str:
        """What a yes does, without a title: one can read as other words."""
        count = len(self._reopening.groups)
        return counted('reopen', count) if count else HEADINGS['reopen']

    @property
    def entries(self) -> tuple[Entry, ...]:
        """What names the subtask, each task that opens too, and the writer."""
        return (
            Entry(mark('list_name'), one_line(self._reopening.list_name)),
            Entry(mark('task_id'), one_line(self._reopening.task_id)),
            Entry(mark('title'), one_line(self._reopening.title)),
            *(
                Entry(mark('also_opens'), one_line(title))
                for title in self._reopening.groups
            ),
            *writer_entries(self._actor),
        )
