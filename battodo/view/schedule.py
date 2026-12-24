"""The schedule of a view: when each category is open (ADR 0018)."""

import re
from typing import NamedTuple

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


def parse_windows(text: str) -> dict[str, list['Window']]:
    """Decode the windows of each category from `text`.

    Parameters
    ----------
    text : str
        `<category>=<window>[, <window>]...` entries, separated by `;`.
        An empty text schedules nothing.

    Raises
    ------
    ValueError
        An entry or a window does not read, or two entries name the
        same category.
    """
    schedule: dict[str, list[Window]] = {}
    entries = text.split(';') if text.strip() else []
    for entry in entries:
        name, mark, spans = (part.strip() for part in entry.partition('='))
        if not (name and mark and spans):
            raise ValueError(f'{ENTRY_ERROR}: {entry.strip()!r}')
        if name in schedule:
            raise ValueError(f'{NAME_ERROR}: {name!r}')
        schedule[name] = [parse_window(span) for span in spans.split(',')]
    return schedule


def parse_window(text: str) -> 'Window':
    """Decode one `<days> <start>-<end>` window.

    Raises
    ------
    ValueError
        The window does not read, its days run backwards, or its hours
        do not fall inside one day.
    """
    token = text.strip()
    found = WINDOW_RE.fullmatch(token)
    if found is None:
        raise ValueError(f'{WINDOW_ERROR}: {token!r}')
    last_day = found['last'] or found['first']
    first = WEEKDAYS.index(found['first'].lower())
    last = WEEKDAYS.index(last_day.lower())
    start, end = int(found['start']), int(found['end'])
    if first > last or not start < end <= DAY_HOURS:
        raise ValueError(f'{WINDOW_ERROR}: {token!r}')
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
