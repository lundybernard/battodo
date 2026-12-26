"""The text presenters of the receipts that the writes return.

No presenter shows the warnings of its receipt: the UI chooses where they
go.
"""

from ..receipt import (
    BackfillReceipt,
    ListReceipt,
    SourceReceipt,
    TaskReceipt,
)
from ..shown_text import one_line, shown_lines


class TaskReceiptView:
    """The written task line and the file that holds it, one per line.

    The day given for a change or a note leads the task line, as the day
    of a close leads its log record.
    """

    def __init__(self, receipt: TaskReceipt) -> None:
        self._receipt = receipt

    @property
    def text(self) -> str:
        """The receipt as printed."""
        return f'{self._day}{self._lines}'

    @property
    def _day(self) -> str:
        """The lead of the entry: the day and a separator, or nothing."""
        if self._receipt.day is None:
            return ''
        return f'{self._receipt.day} | '

    @property
    def _lines(self) -> str:
        """The entry, then the path."""
        return shown_lines([*self._receipt.entries, str(self._receipt.path)])


class CloseReceiptView:
    """The log records of a close, one per line."""

    def __init__(self, receipt: TaskReceipt) -> None:
        self._receipt = receipt

    @property
    def text(self) -> str:
        """The records, without the path of the list."""
        return shown_lines(self._receipt.entries)


class ListCreationView:
    """One line that names the file of a new list."""

    def __init__(self, receipt: ListReceipt) -> None:
        self._receipt = receipt

    @property
    def text(self) -> str:
        """The line."""
        return one_line(f'created {self._receipt.path}')


class ListUpdateView:
    """One line that names the file of a changed list."""

    def __init__(self, receipt: ListReceipt) -> None:
        self._receipt = receipt

    @property
    def text(self) -> str:
        """The line."""
        return one_line(f'updated {self._receipt.path}')


class BackfillReceiptView:
    """The count of each list that a backfill changed, one per line."""

    def __init__(self, receipt: BackfillReceipt) -> None:
        self._receipt = receipt

    @property
    def text(self) -> str:
        """The counts, or one line that says that no task lacked a date."""
        if not self._receipt.stamped:
            return 'nothing to backfill'
        return shown_lines(
            [
                f'{name}: stamped {count}'
                for name, count in self._receipt.stamped.items()
            ]
        )


class SourceReceiptView:
    """One line that names the directory of an initialization."""

    def __init__(self, receipt: SourceReceipt) -> None:
        self._receipt = receipt

    @property
    def text(self) -> str:
        """The line, which says whether the directory was a source before."""
        if not self._receipt.created:
            return one_line(f'{self._receipt.path} is already initialized')
        return one_line(f'initialized {self._receipt.path}')
