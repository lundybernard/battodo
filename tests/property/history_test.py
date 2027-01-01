"""Property tests for the history read, driven by Hypothesis.

Each case writes a journal drawn in the shapes the writes record, then
asserts what each presenter lays out of the answer of
`battodo.lib.get_history` for a drawn selector: the document, the text,
or the error. The expected answer derives from the drawn events and the
zone of the clock, never from the code under test.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from json import loads
from pathlib import Path
from typing import Any, NamedTuple
from unittest import TestCase
from unittest.mock import Mock

from hypothesis import given
from hypothesis import strategies as st

from battodo.lib import get_history
from battodo.present import HistoryJsonView, HistoryView
from battodo.refusal import RefusalError
from tests.environment import TZ
from tests.journals import ENVELOPE, write_journal
from tests.sources import temporary_source

from .filter_model import replaced
from .mutate.model import refusal

# The clock every read runs at. Its zone decides each local day.
NOW = datetime(2026, 10, 5, 10, 30, tzinfo=TZ)
# The streams a drawn journal spreads its events over.
STREAM_IDS = ('aa11aa', 'bb22bb', 'cc33cc')
# The characters a drawn title holds: few, so titles share parts.
TITLE_ALPHABET = 'abAB '
COMPLETED = 'TaskCompleted'
SCRATCHED = 'TaskScratched'
# The writes that close a task. In an old journal, each records a child
# with no field on the stream of a task above it.
CLOSES = (COMPLETED, SCRATCHED)
WRITES = ('TaskAdded', 'TaskUpdated', 'TaskAnnotated', *CLOSES)
# Any character a JSON journal holds, a line break excluded.
VALUE_CHARACTERS = st.characters(codec='utf-8', exclude_characters='\n\r')
INDENT = '  '
# The span the drawn days and instants fall in: a few days, so that
# entries often share a day, and some instants cross local midnight.
EARLIEST = date(2026, 9, 28)
LATEST = date(2026, 10, 2)


class GetHistoryTests(TestCase):
    """Property tests for battodo.lib.get_history."""

    maxDiff = None

    @given(st.data())
    def test_json(t, data: st.DataObject) -> None:
        events = data.draw(journals())
        selector = data.draw(history_selectors(events))
        expected = foreseen(published, events, selector)

        with journaled(events) as directory:
            ret = observed(directory, selector, 'json')

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_text(t, data: st.DataObject) -> None:
        events = data.draw(journals())
        selector = data.draw(history_selectors(events))
        expected = foreseen(rendered, events, selector)

        with journaled(events) as directory:
            ret = observed(directory, selector, 'text')

        t.assertEqual(ret, expected)


def journals() -> st.SearchStrategy[list['Recorded']]:
    """The events of a journal, in the order it holds them."""
    return st.lists(recorded_events(), max_size=8)


class Recorded(NamedTuple):
    """One drawn event: its type, its task id, payload and instant."""

    type: str
    task_id: str
    payload: dict[str, Any]
    occurred_at: datetime


@st.composite
def recorded_events(draw: st.DrawFn) -> Recorded:
    """One event in the shape a write records it.

    An update may rename the task, and may reopen it. A completion or a
    scratch may be a child's in an old journal, which carries no
    attributes. An update or a close may carry the day that it is for,
    and an old close carries it as `completed_on`. A note always carries
    attributes.
    """
    kind = draw(st.sampled_from(WRITES))
    title = draw(titles())
    payload: dict[str, Any] = {'snapshot': {'title': title}}
    if kind == 'TaskUpdated':
        delta: dict[str, Any] = {}
        if draw(st.booleans()):
            delta['title'] = [title, draw(titles())]
        if draw(st.booleans()):
            delta['done'] = [True, False]
        payload['delta'] = delta
        if draw(st.booleans()):
            day = draw(st.dates(EARLIEST, LATEST))
            payload['date'] = day.isoformat()
    child = kind in CLOSES and draw(st.booleans())
    if child:
        payload['checklist_item'] = True
    if kind in CLOSES and draw(st.booleans()):
        key = draw(st.sampled_from(('date', 'completed_on')))
        payload[key] = draw(st.dates(EARLIEST, LATEST)).isoformat()
    noted = 1 if kind == 'TaskAnnotated' else 0
    attrs = {} if child else draw(attribute_maps(noted))
    if attrs:
        payload['attrs'] = attrs
    midnight = time()
    instants = st.datetimes(
        datetime.combine(EARLIEST, midnight),
        datetime.combine(LATEST, midnight),
        timezones=st.just(UTC),
    )
    occurred_at = draw(instants)
    task_id = draw(st.sampled_from(STREAM_IDS))
    return Recorded(kind, task_id, payload, occurred_at)


def titles() -> st.SearchStrategy[str]:
    """A title from a few characters, so that titles share parts."""
    return st.text(TITLE_ALPHABET, min_size=1, max_size=4)


def attribute_maps(least: int) -> st.SearchStrategy[dict[str, str]]:
    """At least `least` attributes: a lowercase key against any value."""
    return st.dictionaries(
        st.from_regex(r'[a-z][a-z0-9_]{0,3}', fullmatch=True),
        st.text(VALUE_CHARACTERS, min_size=1, max_size=6),
        min_size=least,
        max_size=3,
    )


def history_selectors(events: list[Recorded]) -> st.SearchStrategy[str]:
    """An id, a part of a drawn title, or other text of the alphabet.

    Never spaces alone: every command refuses that selector as empty.
    """
    named = [title for event in events for title in event_titles(event)]
    parts = st.sampled_from(named or ['a']).flatmap(title_parts)
    return st.one_of(
        st.sampled_from(STREAM_IDS),
        parts,
        st.text(TITLE_ALPHABET, min_size=1, max_size=3),
    ).filter(str.strip)


def event_titles(event: Recorded) -> list[str]:
    """Every title an event names: its snapshot's, and a new one."""
    found = [event.payload['snapshot']['title']]
    found.extend(event.payload.get('delta', {}).get('title', [])[1:])
    return found


@st.composite
def title_parts(draw: st.DrawFn, title: str) -> str:
    """A part of `title`, in either case."""
    starts = st.integers(0, len(title) - 1)
    start = draw(starts)
    ends = st.integers(start + 1, len(title))
    end = draw(ends)
    part = title[start:end]
    return part.swapcase() if draw(st.booleans()) else part


def foreseen(
    model: Any,
    events: list[Recorded],
    selector: str,
) -> Any:
    """What `model` answers, or the error a selector is refused with."""
    try:
        return model(events, selector)
    except RefusalError as error:
        return refusal(error)


def published(events: list[Recorded], selector: str) -> dict[str, Any]:
    """The history as the JSON form publishes it."""
    task_id = stream_of(events, selector)
    return {
        'id': task_id,
        'title': current_title(events, task_id),
        'entries': [
            {
                'kind': event.type,
                'day': day_of(event).isoformat(),
                'attrs': event.payload.get('attrs', {}),
            }
            for event in entries_of(events, task_id)
        ],
    }


def rendered(events: list[Recorded], selector: str) -> str:
    """The history as the text form lays it out."""
    task_id = stream_of(events, selector)
    title = current_title(events, task_id)
    header = f'[ID:{task_id}]'
    lines = [f'{title} {header}' if title else header]
    for event in entries_of(events, task_id):
        day = day_of(event).isoformat()
        lines.append(f'{INDENT}{day}{INDENT}{event.type}')
        attrs = event.payload.get('attrs', {})
        lines.extend(
            f'{INDENT * 2}{key}={value}' for key, value in attrs.items()
        )
    return '\n'.join(replaced(line) for line in lines)


def stream_of(events: list[Recorded], selector: str) -> str:
    """The task id the selector names.

    Raises
    ------
    RefusalError
        The selector names no task in the journal, or several. Several
        are named one per line, newest last event first.
    """
    if any(event.task_id == selector for event in events):
        return selector
    # Each task with a title, in the order the journal first titles it.
    titled: list[str] = []
    for event in events:
        own = 'checklist_item' not in event.payload
        if own and event.task_id not in titled:
            titled.append(event.task_id)
    titles = {
        task_id: current_title(events, task_id) or '' for task_id in titled
    }
    matched = [
        (task_id, title)
        for task_id, title in titles.items()
            if selector.lower() in title.lower()
    ]  # fmt: skip
    if not matched:
        raise RefusalError(f'no task in the journal matches {selector!r}')
    if len(matched) > 1:
        newest = sorted(
            matched,
            key=lambda pair: last_of(events, pair[0]),
            reverse=True,
        )
        lines = '\n'.join(
            f'{task_id}{INDENT}{last_of(events, task_id)[0]}{INDENT}{title}'
            for task_id, title in newest
        )
        raise RefusalError(
            f'{selector!r} matches {len(matched)} tasks in the journal:\n'
            f'{lines}'
        )
    return matched[0][0]


def last_of(events: list[Recorded], task_id: str) -> tuple[date, int]:
    """The day of the last event of a task, and its place in the journal."""
    position, last = max(
        (position, event)
        for position, event in enumerate(events)
            if event.task_id == task_id
    )  # fmt: skip
    return day_of(last), position


def current_title(events: list[Recorded], task_id: str) -> str | None:
    """The title the last event of the task's own leaves it with."""
    for event in reversed(events):
        if event.task_id != task_id or 'checklist_item' in event.payload:
            continue
        renamed = event.payload.get('delta', {}).get('title')
        return renamed[1] if renamed else event.payload['snapshot']['title']
    return None


def entries_of(events: list[Recorded], task_id: str) -> list[Recorded]:
    """The closes, the reopens and the events with attributes.

    Newest first: a later event in the journal comes before an earlier
    one of its day.
    """
    listed = [
        (position, event)
        for position, event in enumerate(events)
            if event.task_id == task_id
                and 'checklist_item' not in event.payload
            if event.type in CLOSES
                or event.payload.get('delta', {}).get('done') == [True, False]
                or event.payload.get('attrs')
    ]  # fmt: skip
    ordered = sorted(
        listed,
        key=lambda pair: (-day_of(pair[1]).toordinal(), -pair[0]),
    )
    return [event for _, event in ordered]


def day_of(event: Recorded) -> date:
    """The day the event is for, or the local day of the event."""
    for key in ('date', 'completed_on'):
        if key in event.payload:
            return date.fromisoformat(event.payload[key])
    return event.occurred_at.astimezone(TZ).date()


@contextmanager
def journaled(events: list[Recorded]) -> Iterator[Path]:
    """A source directory whose journal holds `events`, in order.

    The records are written as they are, because an old journal can hold
    times that go back, and `Journal.append` raises such a time.
    """
    records = [
        ENVELOPE
        | {
            'seq': seq,
            'type': event.type,
            'stream_id': f'task/{event.task_id}',
            'payload': event.payload,
            'occurred_at': event.occurred_at.isoformat(),
        }
        for seq, event in enumerate(events, start=1)
    ]
    with temporary_source() as directory:
        write_journal(directory, records)
        yield directory


def observed(directory: Path, selector: str, form: str) -> Any:
    """The history of `get_history` in `form`: JSON read back, or text."""
    conf = Mock(spec=['view', 'source_dir'])
    conf.view = Mock(spec=[])
    conf.source_dir = str(directory)
    try:
        history = get_history(conf, NOW, selector=selector)
    except RefusalError as error:
        return refusal(error)
    if form == 'json':
        return loads(HistoryJsonView(history).json)
    return HistoryView(history).text
