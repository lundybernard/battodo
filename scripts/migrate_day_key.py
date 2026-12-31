#!/usr/bin/env python
"""Rename the payload key `completed_on` to `date` in a journal, one time.

Usage: scripts/migrate_day_key.py <source>
"""


def main() -> None:
    """Show how many records change."""
    raise NotImplementedError


class JournalLine:
    """One line of the journal, and what the migration makes of it."""

    def __init__(self, number: int, text: str) -> None:
        self._number = number
        self._raw_text = text

    def check(self) -> None:
        """Refuse a line that changes and has another form than btodo's."""
        raise NotImplementedError

    @property
    def text(self) -> str:
        """The line after the migration."""
        raise NotImplementedError

    @property
    def changes(self) -> bool:
        """Whether the migration changes the line."""
        raise NotImplementedError

    @property
    def report(self) -> str | None:
        """Why the line stays as it is, or None where nothing is wrong."""
        raise NotImplementedError


if __name__ == '__main__':
    main()
