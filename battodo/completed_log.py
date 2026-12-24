"""The completed log of a source: its file, its marks and its statuses.

A write appends a record to the log, and a digest reads the records back.
Both read the names from here.
"""

from collections.abc import Sequence
from pathlib import Path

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
        existing = self.path.read_text() if self.path.exists() else ''
        return '\n' if existing and not existing.endswith('\n') else ''

    def append(self, entries: Sequence[str]) -> None:
        """Append `entries`, one per line.

        No entry leaves the log as it was, absent or not.
        """
        if not entries:
            return
        lead = self.lead
        with self.path.open('a', encoding='utf-8') as handle:
            handle.write(lead + '\n'.join(entries) + '\n')
