"""The `HistoryEvent`: one event of the history of a task, as texts.

This module imports no Textual.
"""

from dataclasses import dataclass

from ..history import HistoryEntry


@dataclass(frozen=True)
class HistoryEvent:
    """One event of a task, with each stored value as btodo gives its text.

    A missing old or new value stays None. The page filters what it shows.
    """

    day: str
    kind: str
    reopen: bool
    closes: bool
    changes: dict[str, tuple[str | None, str | None]]
    attrs: dict[str, str]

    @classmethod
    def of_entry(cls, entry: HistoryEntry) -> 'HistoryEvent':
        """The texts of `entry`.

        A damaged record can hold a value of any type. A value that cannot
        become a text raises its error here, and not in a page.
        """
        raise NotImplementedError
