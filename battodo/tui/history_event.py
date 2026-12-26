"""The `HistoryEvent`: one event of the history of a task, as texts.

This module imports no Textual.
"""

from dataclasses import dataclass
from typing import Any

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
    actor: str | None
    front_end: str | None

    @classmethod
    def of_entry(cls, entry: HistoryEntry) -> 'HistoryEvent':
        """The texts of `entry`.

        A damaged record can hold a value of any type. A value that cannot
        become a text raises its error here, and not in a page.
        """
        return cls(
            day=f'{entry.day}',
            kind=f'{entry.kind}',
            reopen=entry.reopen,
            closes=entry.closes,
            changes={
                name: _texts(*step) for name, step in entry.changes.items()
            },
            attrs={name: f'{value}' for name, value in entry.attrs.items()},
            actor=entry.actor,
            front_end=entry.front_end,
        )


def _texts(old: Any, new: Any) -> tuple[str | None, str | None]:
    """The text of the old and of the new value, None for a missing one."""
    return _text(old), _text(new)


def _text(value: Any) -> str | None:
    """The text of a value, or None for a missing one."""
    return None if value is None else f'{value}'
