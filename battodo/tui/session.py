"""What the terminal UI reads of btodo. This module imports no Textual."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from functools import cached_property
from pathlib import Path
from typing import Generic, TypeVar

from batconf import Configuration

from ..conf import current_time
from ..lib import (
    RefusalError,
    get_history,
    get_journal_warning,
    get_list_warnings,
    get_view,
)

# battodo.lib gives no path of the source.
from ..lists import source_path
from ..view import Selection

T = TypeVar('T')


class Session:
    """The source that one configuration names, and the last read of it."""

    def __init__(self, conf: Configuration) -> None:
        self._conf = conf

    @property
    def source_dir(self) -> Path:
        """The absolute path of the source, with no link in it.

        Raises
        ------
        ValueError
            The configuration names the source by an old name.
        RuntimeError
            The path starts with `~`, and no home directory is known for it.
        """
        return source_path(self._conf).expanduser().resolve()

    @cached_property
    def view(self) -> 'Answer[Selection]':
        """Every list, and what a view shows of each.

        Every screen reads this one answer until `read_again`.
        """
        return self._answer('get_view', self._selection)

    def _selection(self, now: datetime) -> Selection:
        """The selection at `now`, with the rows of every list computed.

        A list that a view leaves out can hold an error too, and a screen
        that opens the list has no answer to carry it.
        """
        selection = get_view(self._conf, now, show_all=False)
        for category in selection.every_category:
            _ = category.rows
        return selection

    def read_again(self) -> None:
        """Drop the view, so that its next reader reads the source."""
        self.__dict__.pop('view', None)

    def notes(self, task_id: str | None) -> 'Answer[tuple[Note, ...]]':
        """The notes that the journal holds for one task, the newest first.

        Parameters
        ----------
        task_id : str or None
            The id of the task. A task without one has no notes.

        Returns
        -------
        Answer[tuple[Note, ...]]
            The notes of the task with exactly this id.
        """
        if not task_id:
            return Answer(())
        return self._answer(
            'get_history', lambda now: self._recorded_notes(now, task_id)
        )

    def _recorded_notes(
        self, now: datetime, task_id: str
    ) -> tuple['Note', ...]:
        """The notes at `now`, or none for a task that has no history."""
        try:
            history = get_history(
                self._conf, now, selector=task_id, exact_id=True
            )
        except RefusalError as error:
            if error.field == 'selector':
                return ()
            raise
        # A damaged record can hold a value that is no text.
        return tuple(
            Note(entry.day, f'{entry.attrs["note"]}')
            for entry in history.entries
                if 'note' in entry.attrs
        )  # fmt: skip

    def _answer(self, call: str, read: Callable[[datetime], T]) -> 'Answer[T]':
        """What `read` gives, after the warnings on `call`.

        `call` is the function of `battodo.lib` that `read` calls. An error
        of any type becomes the refusal of the answer, so no read ends the
        program with a traceback.
        """
        warnings: tuple[str, ...] = ()
        try:
            warnings = self._warnings(call)
            return Answer(read(self._now), warnings)
        except Exception as error:  # noqa: BLE001
            refusal = str(error) or type(error).__name__
            return Answer(None, warnings, refusal)

    @property
    def _now(self) -> datetime:
        """The time in the configured zone."""
        return current_time(self._conf)

    def _warnings(self, call: str) -> tuple[str, ...]:
        """The warnings that the library has for `call`, the journal first."""
        journal = get_journal_warning(self._conf, call=call)
        lists = get_list_warnings(self._conf, call=call)
        return (journal, *lists) if journal else tuple(lists)


@dataclass(frozen=True)
class Answer(Generic[T]):
    """One read of the source: a value, or the reason why there is none.

    Each text is as btodo gives it. The models filter what a screen shows.
    """

    value: T | None
    warnings: tuple[str, ...] = ()
    refusal: str | None = None


@dataclass(frozen=True)
class Note:
    """One note of a task, and the day of its event."""

    day: date
    text: str
