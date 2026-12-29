"""The end of a task, or a change that keeps it open. It imports no Textual.

Each message is raw text, as in `outcome.py`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from ..parser import TaskNode
from ..receipt import TaskReceipt
from .closing import Closing
from .edit import Edit
from .form_table import OUTCOMES, End
from .outcome import Outcome


@dataclass(frozen=True)
class Managing:
    """The outcome of one task, as the user typed it."""

    edit: Edit
    subtasks: int
    added: str | None
    start: str
    today: str
    outcome: str
    date: str
    note: str = ''
    attrs: str = ''
    before: Mapping[str, str] = field(default_factory=dict, compare=False)

    @classmethod
    def of_task(
        cls, list_name: str, task: TaskNode, outcome: str, today: str
    ) -> 'Managing':
        """The outcome of a task before the user changes a text."""
        edit = Edit.of_task(list_name, task)
        return cls(edit, 0, None, outcome, today, outcome, today)

    def over(self, list_name: str, task: TaskNode) -> 'Managing':
        """The same outcome of the task as another read holds it."""
        return self

    def text(self, name: str) -> str:
        """The text of the line with this name."""
        return ''

    def stored_text(self, name: str) -> str:
        """What the line with this name holds before a change."""
        return ''

    def filled(self, texts: Mapping[str, str]) -> 'Managing':
        """The same outcome, with `texts` in the lines that they name."""
        return self

    @property
    def end(self) -> End:
        """The row of the outcome."""
        return OUTCOMES['done']

    @property
    def closing(self) -> Closing:
        """The close of the task."""
        return Closing('', '', '', scratch=False)

    @property
    def given_note(self) -> str | None:
        """The note that the write gets."""
        return None

    @property
    def given_attrs(self) -> str | None:
        """The details that the write gets."""
        return None

    @property
    def has_change(self) -> bool:
        """Whether a write that keeps the task open has something to write."""
        return False

    @property
    def kind(self) -> str:
        """What the user changes, as one word."""
        return ''

    @property
    def list_name(self) -> str:
        """The raw name of the list that holds the task."""
        return ''

    @property
    def task_id(self) -> str:
        """The id of the task."""
        return ''

    @property
    def title(self) -> str:
        """The title of the task."""
        return ''

    @property
    def progress(self) -> str:
        """The message while the write runs."""
        return ''

    def after_refusal(self, error: Exception) -> Outcome:
        """The outcome of an error before the write: nothing is written."""
        return Outcome(False, '', ())

    def after_change(self) -> Outcome:
        """The outcome for a task that changed after the UI last read it."""
        return Outcome(False, '', ())

    def after_failure(self, error: Exception) -> Outcome:
        """The outcome of any other error, which can follow the write."""
        return Outcome(False, '', ())

    def after_write(self, receipt: TaskReceipt) -> Outcome:
        """The outcome of a write that is done."""
        return Outcome(False, '', ())
