"""The completed log of a source: its file, its marks and its statuses.

A write appends a record to the log, and a digest reads the records back.
Both read the names from here.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from .append import append_to, write_all
from .text_file import read_utf8

COMPLETED_LOG = 'completed.md'
# Opens the attribute block that ends a completed-log record.
ATTRIBUTES_MARK = '[attrs:'
DONE_STATUS = 'DONE'
SCRATCHED_STATUS = 'SCRATCHED'


class CompletedLog:
    """The completed log of a source, which is append-only (SCHEMA.md)."""

    def __init__(self, source: Path) -> None:
        self.source = source

    @property
    def path(self) -> Path:
        """The log file in the source directory."""
        return self.source / COMPLETED_LOG

    @property
    def lead(self) -> str:
        """What precedes a new record: a newline if the log ends mid-line."""
        existing = read_utf8(self.path) if self.path.exists() else ''
        return '\n' if existing and not existing.endswith('\n') else ''

    @contextmanager
    def appended(self, entries: Sequence[str]) -> Iterator[None]:
        """Append `entries`, one per line, then run the block.

        An error of the write or of the block takes the entries out again.
        No entry leaves the log as it was, absent or not.

        Raises
        ------
        RefusalError
            The log is not UTF-8.
        OSError
            The log cannot be opened, read or written.
        """
        if not entries:
            yield
            return
        text = self.lead + '\n'.join(entries) + '\n'
        with append_to(self.path) as handle:
            write_all(handle, text)
            yield
