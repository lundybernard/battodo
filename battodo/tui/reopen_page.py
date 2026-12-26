"""The question before a reopen. This module imports no Textual."""

from .reopening import Reopening
from .task_page import Entry, QuestionPage, writer_entries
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

    keys = QuestionPage.keys
    prompt = QuestionPage.prompt

    def __init__(self, reopening: Reopening, actor: str) -> None:
        self._reopening = reopening
        self._actor = actor

    @property
    def heading(self) -> str:
        """What a yes does, without a title: one can read as other words."""
        count = len(self._reopening.groups)
        if not count:
            return 'Open this subtask again?'
        groups = 'ticked task' if count == 1 else f'{count} ticked tasks'
        return f'Open this subtask again, and the {groups} above it?'

    @property
    def entries(self) -> tuple[Entry, ...]:
        """What names the subtask, each task that opens too, and the writer."""
        return (
            Entry('List         ', one_line(self._reopening.list_name)),
            Entry('ID           ', one_line(self._reopening.task_id)),
            Entry('Title        ', one_line(self._reopening.title)),
            *(
                Entry('Also opens   ', one_line(title))
                for title in self._reopening.groups
            ),
            *writer_entries(self._actor),
        )
