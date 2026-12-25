"""The schedule of a view: when each category is open (ADR 0018)."""

import re
from datetime import datetime
from functools import cached_property
from typing import NamedTuple

from ..refusal import RefusalError
from ..repeat import WEEKDAYS

# A window names a day or a run of days, then a span of whole hours.
WINDOW_RE = re.compile(
    rf'(?P<first>{"|".join(WEEKDAYS)})'
    rf'(?:\s*-\s*(?P<last>{"|".join(WEEKDAYS)}))?'
    r'\s+(?P<start>\d{1,2})\s*-\s*(?P<end>\d{1,2})',
    re.IGNORECASE,
)
# A window's end hour can reach the end of the day, and no further.
DAY_HOURS = 24
ENTRY_ERROR = 'a view.windows entry must read <category>=<window>'
WINDOW_ERROR = 'a view.windows window must read <days> <start>-<end>'
NAME_ERROR = 'view.windows names a category twice'


class Schedule:
    """The windows and the always-open names of a view, read at one moment."""

    def __init__(
        self,
        now: datetime,
        *,
        windows: str,
        always_active: str,
    ) -> None:
        self._now = now
        self._raw_windows = windows
        self._raw_always_active = always_active

    @property
    def active(self) -> set[str]:
        """The categories open at `now`: the always-open names, and each
        category with a window that holds now.
        """
        return self._always_open | self._in_window

    @property
    def _always_open(self) -> set[str]:
        """The categories no window shuts."""
        return {
            name.strip() for name in self._raw_always_active.split(',')
        } - {''}

    @property
    def _in_window(self) -> set[str]:
        """The categories with a window that holds now."""
        return {
            category
            for category, windows in self._windows.items()
                if any(
                    window.holds(self._day, self._hour) for window in windows
                )
        }  # fmt: skip

    @cached_property
    def _windows(self) -> dict[str, list['Window']]:
        """The windows of each category that has any.

        Raises
        ------
        RefusalError
            The configured windows do not read.
        """
        return parse_windows(self._raw_windows)

    @property
    def _day(self) -> int:
        """Which day of the week the clock falls on. Monday is 0."""
        return self._now.weekday()

    @property
    def _hour(self) -> int:
        """The hour of the day the clock reads."""
        return self._now.hour

    def shuts(self, category: str) -> bool:
        """Whether `category` has windows and is not active.

        A category with no window has no window to be outside of.
        """
        return category in self._windows and category not in self.active


def parse_windows(text: str) -> dict[str, list['Window']]:
    """Decode the windows of each category from `text`.

    Parameters
    ----------
    text : str
        `<category>=<window>[, <window>]...` entries, separated by `;`.
        An empty text schedules nothing.

    Raises
    ------
    RefusalError
        An entry or a window does not read, or two entries name the
        same category.
    """
    schedule: dict[str, list[Window]] = {}
    entries = text.split(';') if text.strip() else []
    for entry in entries:
        name, mark, spans = (part.strip() for part in entry.partition('='))
        if not (name and mark and spans):
            raise RefusalError(
                f'{ENTRY_ERROR}: {entry.strip()!r}', field='view.windows'
            )
        if name in schedule:
            raise RefusalError(f'{NAME_ERROR}: {name!r}', field='view.windows')
        schedule[name] = [parse_window(span) for span in spans.split(',')]
    return schedule


def parse_window(text: str) -> 'Window':
    """Decode one `<days> <start>-<end>` window.

    Raises
    ------
    RefusalError
        The window does not read, its days run backwards, or its hours
        do not fall inside one day.
    """
    token = text.strip()
    found = WINDOW_RE.fullmatch(token)
    if found is None:
        raise RefusalError(f'{WINDOW_ERROR}: {token!r}', field='view.windows')
    last_day = found['last'] or found['first']
    first = WEEKDAYS.index(found['first'].lower())
    last = WEEKDAYS.index(last_day.lower())
    start, end = int(found['start']), int(found['end'])
    if first > last or not start < end <= DAY_HOURS:
        raise RefusalError(f'{WINDOW_ERROR}: {token!r}', field='view.windows')
    return Window(first, last, start, end)


class Window(NamedTuple):
    """The hours a category is open on a run of days of the week.

    Days count from Monday as 0. `end` is the first hour past the window.
    """

    first: int
    last: int
    start: int
    end: int

    def holds(self, day: int, hour: int) -> bool:
        """Whether the window is open on `day` at `hour`."""
        return self.first <= day <= self.last and self.start <= hour < self.end
