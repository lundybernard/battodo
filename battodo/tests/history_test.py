from datetime import UTC, date, datetime, timedelta, timezone
from os import environ
from time import tzset
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..history import (
    HistoryEntry,
    RefusalError,
    StreamSelection,
    TaskHistory,
    TaskStream,
)

SRC = 'battodo.history'
# A zone ten hours behind UTC, which reads from no disk.
ZONE = timezone(timedelta(hours=-10))
# A zone thirteen hours ahead of UTC, on the next day from ZONE.
AHEAD = timezone(timedelta(hours=13))


class TaskHistoryTests(TestCase):
    """Unit tests for battodo.history.TaskHistory."""

    def setUp(t) -> None:
        t.journal = Mock(spec=['streams'])
        t.th = TaskHistory(t.journal, 'a selector', sentinel.zone)

    @patch(f'{SRC}.TodoSource', autospec=True)
    def test_from_config(t, todo_source: MagicMock) -> None:
        source = Mock(spec=['journal'], journal=t.journal)
        todo_source.from_config.return_value = source
        conf = sentinel.conf
        now = Mock(spec=datetime)
        now.tzinfo = sentinel.zone

        ret = TaskHistory.from_config(conf, now, selector='a selector')

        todo_source.from_config.assert_called_once_with(conf)
        t.assertIs(ret._journal, t.journal)
        t.assertEqual(ret._selector, 'a selector')
        t.assertIs(ret._zone, sentinel.zone)

    def test_require_id(t):
        t.th._selection = Mock(spec=['require_id'])
        t.th.require_id()
        t.th._selection.require_id.assert_called_once_with()

    @patch.object(TaskHistory, '_stream', new_callable=PropertyMock)
    def test_task_id(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(spec=['task_id'], task_id='ta01ab')
        ret = t.th.task_id
        t.assertEqual(ret, 'ta01ab')

    @patch(f'{SRC}.StreamSelection', autospec=True)
    @patch.object(TaskHistory, '_streams', new_callable=PropertyMock)
    def test_selection(
        t,
        streams: PropertyMock,
        stream_selection: MagicMock,
    ) -> None:
        streams.return_value = sentinel.streams

        ret = t.th._selection
        again = t.th._selection

        stream_selection.assert_called_once_with(
            sentinel.streams, 'a selector'
        )
        t.assertIs(ret, stream_selection.return_value)
        t.assertIs(again, ret)

    def test_stream(t):
        t.th._selection = Mock(spec=['stream'])
        ret = t.th._stream
        t.assertIs(ret, t.th._selection.stream)

    @patch(f'{SRC}.TaskStream', autospec=True)
    def test_streams(t, task_stream: MagicMock) -> None:
        from_journal = task_stream.from_journal

        ret = t.th._streams

        from_journal.assert_called_once_with(t.journal, sentinel.zone)
        t.assertIs(ret, from_journal.return_value)

    @patch.object(TaskHistory, '_stream', new_callable=PropertyMock)
    def test_title(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(spec=['title'], title='A task title')
        ret = t.th.title
        t.assertEqual(ret, 'A task title')

    @patch.object(TaskHistory, '_listed', new_callable=PropertyMock)
    def test_entries(t, listed: PropertyMock) -> None:
        completed = an_entry('TaskCompleted', date(2026, 9, 30), {})
        annotated = an_entry('TaskAnnotated', date(2026, 9, 30), {'k': 'v'})
        backdated = an_entry('TaskCompleted', date(2026, 9, 2), {})
        scratched = an_entry('TaskScratched', date(2026, 10, 2), {})
        listed.return_value = [scratched, backdated, annotated, completed]

        ret = t.th.entries

        # Newest first by day. A tie keeps its order.
        t.assertEqual(ret, [scratched, annotated, completed, backdated])

    @patch.object(TaskHistory, '_own_entries', new_callable=PropertyMock)
    def test__listed(t, own_entries: PropertyMock) -> None:
        added = an_entry('TaskAdded', date(2026, 9, 1), {})
        updated = an_entry('TaskUpdated', date(2026, 9, 2), {'k': 'v'})
        completed = an_entry('TaskCompleted', date(2026, 9, 30), {})
        reopened = an_entry('TaskUpdated', date(2026, 10, 1), {})
        reopened.reopen = True
        scratched = an_entry('TaskScratched', date(2026, 10, 2), {})
        own_entries.return_value = [
            added,
            updated,
            completed,
            reopened,
            scratched,
        ]

        ret = t.th._listed

        # The last in the journal first, without the plain add.
        t.assertEqual(ret, [scratched, reopened, completed, updated])

    @patch(f'{SRC}.HistoryEntry', autospec=True)
    @patch.object(TaskHistory, '_stream', new_callable=PropertyMock)
    def test__own_entries(
        t, stream: PropertyMock, history_entry: MagicMock
    ) -> None:
        stream.return_value = Mock(spec=['own_events'])
        stream.return_value.own_events = [sentinel.first, sentinel.last]
        history_entry.side_effect = [sentinel.shown, sentinel.next]

        ret = t.th._own_entries

        t.assertEqual(ret, [sentinel.shown, sentinel.next])
        t.assertEqual(
            history_entry.call_args_list,
            [
                call(sentinel.first, sentinel.zone),
                call(sentinel.last, sentinel.zone),
            ],
        )


class StreamSelectionTests(TestCase):
    """Unit tests for battodo.history.StreamSelection."""

    def setUp(t) -> None:
        t.early = a_stream('et01ab', 'An early task', 1)
        # `later` holds the later event of a tie on 2026-09-30.
        t.tied = a_stream('tt01ab', 'The tied task', 30)
        t.later = a_stream('lt01ab', 'The later tied task', 30)
        t.tied.seq, t.later.seq = 5, 6
        t.ss = StreamSelection(sentinel.streams, 'a selector')

    @patch.object(StreamSelection, 'candidates', new_callable=PropertyMock)
    def test_require_id(t, candidates: PropertyMock) -> None:
        selection = StreamSelection(sentinel.streams, 'tt01ab')

        with t.subTest('the stream with the id'):
            candidates.return_value = [t.tied]
            selection.require_id()

        for name, found in {
            'no stream answers': [],
            'titles alone hold the text': [t.early, t.later],
        }.items():
            with t.subTest(name):
                candidates.reset_mock()
                candidates.return_value = found

                with t.assertRaises(RefusalError) as caught:
                    selection.require_id()

                t.assertEqual(
                    type(caught.exception).__name__, 'SelectionError'
                )
                t.assertEqual(
                    str(caught.exception),
                    "no task in the journal has the id 'tt01ab'",
                )
                t.assertEqual(caught.exception.field, 'selector')

    @patch.object(StreamSelection, '_choices', 'the choices')
    @patch.object(StreamSelection, 'candidates', new_callable=PropertyMock)
    def test_stream(t, candidates: PropertyMock) -> None:
        with t.subTest('the one stream the selector names'):
            candidates.return_value = [t.tied]
            ret = t.ss.stream
            t.assertIs(ret, t.tied)

        refused = {
            'no stream': (
                [],
                "no task in the journal matches 'a selector'",
            ),
            'several streams, then the choices': (
                [t.early, t.tied, t.later],
                "'a selector' matches 3 tasks in the journal:\nthe choices",
            ),
        }
        for name, (found, message) in refused.items():
            with t.subTest(name):
                candidates.return_value = found

                with t.assertRaises(RefusalError) as caught:
                    _ = t.ss.stream

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'selector')

    @patch(f'{SRC}.Selector', autospec=True)
    def test_candidates(t, selector: MagicMock) -> None:
        matches = selector.return_value.matches

        # Two reads: the streams are searched once.
        ret = t.ss.candidates
        again = t.ss.candidates

        selector.assert_called_once_with('a selector')
        matches.assert_called_once_with(sentinel.streams)
        t.assertIs(ret, matches.return_value)
        t.assertIs(again, ret)

    @patch.object(StreamSelection, '_newest', new_callable=PropertyMock)
    def test__choices(t, newest: PropertyMock) -> None:
        newest.return_value = [t.tied, t.early]

        ret = t.ss._choices

        t.assertEqual(
            ret,
            'tt01ab  2026-09-30  The tied task\n'
            'et01ab  2026-09-01  An early task',
        )

    @patch.object(StreamSelection, 'candidates', new_callable=PropertyMock)
    def test__newest(t, candidates: PropertyMock) -> None:
        candidates.return_value = [t.early, t.tied, t.later]
        ret = t.ss._newest
        t.assertEqual(ret, [t.later, t.tied, t.early])


def a_stream(task_id: str, title: str, day: int) -> Any:
    """A stand-in for one stream whose last event falls on a September day.

    Its last event is the `day`-th of the journal.
    """
    stream = Mock(spec=['task_id', 'title', 'day', 'seq', 'closed'])
    stream.task_id, stream.title = task_id, title
    stream.day, stream.seq = date(2026, 9, day), day
    return stream


class TaskStreamTests(TestCase):
    """Unit tests for battodo.history.TaskStream."""

    def setUp(t) -> None:
        t.ts = TaskStream('task/ta01ab', [], ZONE)

    @patch.object(TaskStream, 'from_journal', autospec=True)
    def test_closed_from_journal(t, from_journal: MagicMock) -> None:
        early, late = a_stream('et01ab', '', 1), a_stream('lt01ab', '', 2)
        still_open = a_stream('ot01ab', '', 3)
        early.closed, late.closed, still_open.closed = True, True, False
        from_journal.return_value = [early, still_open, late]

        ret = TaskStream.closed_from_journal(sentinel.journal, sentinel.zone)

        t.assertEqual(ret, [late, early])
        from_journal.assert_called_once_with(sentinel.journal, sentinel.zone)

    def test_from_journal(t) -> None:
        journal = Mock(
            spec=['streams'],
            streams={
                'task/bb': sentinel.bb_events,
                'list/cc': sentinel.cc_events,
                'task/aa': sentinel.aa_events,
            },
        )

        ret = TaskStream.from_journal(journal, sentinel.zone)

        # The stream of a list is not a task.
        t.assertEqual([stream.task_id for stream in ret], ['bb', 'aa'])
        t.assertEqual(
            [stream._raw_events for stream in ret],
            [sentinel.bb_events, sentinel.aa_events],
        )
        t.assertEqual([stream._zone for stream in ret], [sentinel.zone] * 2)

    def test_task_id(t) -> None:
        ret = t.ts.task_id
        t.assertEqual(ret, 'ta01ab')

    @patch.object(TaskStream, '_last_own', new_callable=PropertyMock)
    def test_title(t, last_own: PropertyMock) -> None:
        with t.subTest('the title the last event of its own leaves'):
            last_own.return_value = Mock(spec=['title'], title='A title')
            ret = t.ts.title
            t.assertEqual(ret, 'A title')

        with t.subTest('none without an event of its own'):
            last_own.return_value = None
            ret = t.ts.title
            t.assertIsNone(ret)

    @patch.object(TaskStream, 'own_events', new_callable=PropertyMock)
    def test__last_own(t, own_events: PropertyMock) -> None:
        with t.subTest('the last event of its own'):
            own_events.return_value = [sentinel.first, sentinel.last]
            ret = t.ts._last_own
            t.assertIs(ret, sentinel.last)

        with t.subTest('none without an event of its own'):
            own_events.return_value = []
            ret = t.ts._last_own
            t.assertIsNone(ret)

    @patch.object(TaskStream, '_events', new_callable=PropertyMock)
    def test_own_events(t, events: PropertyMock) -> None:
        added = Mock(spec=['own'], own=True)
        child_close = Mock(spec=['own'], own=False)
        noted = Mock(spec=['own'], own=True)
        events.return_value = [added, child_close, noted]

        ret = t.ts.own_events

        t.assertEqual(ret, [added, noted])

    @patch(f'{SRC}.JournalEvent', autospec=True)
    def test__events(t, journal_event: MagicMock) -> None:
        t.ts._raw_events = [sentinel.first_raw, sentinel.last_raw]
        journal_event.side_effect = [sentinel.first, sentinel.last]

        ret = t.ts._events

        t.assertEqual(ret, [sentinel.first, sentinel.last])
        t.assertEqual(
            journal_event.call_args_list,
            [call(sentinel.first_raw), call(sentinel.last_raw)],
        )

    @patch(f'{SRC}.HistoryEntry', autospec=True)
    @patch.object(TaskStream, '_events', new_callable=PropertyMock)
    def test_day(t, events: PropertyMock, history_entry: MagicMock) -> None:
        events.return_value = [sentinel.first, sentinel.last]

        ret = t.ts.day

        history_entry.assert_called_once_with(sentinel.last, ZONE)
        t.assertIs(ret, history_entry.return_value.day)

    @patch.object(TaskStream, '_events', new_callable=PropertyMock)
    def test_seq(t, events: PropertyMock) -> None:
        events.return_value = [
            Mock(spec=['seq'], seq=3),
            Mock(spec=['seq'], seq=7),
        ]

        ret = t.ts.seq

        t.assertEqual(ret, 7)

    @patch.object(TaskStream, '_last_own', new_callable=PropertyMock)
    def test_closed(t, last_own: PropertyMock) -> None:
        with t.subTest('the last event of its own closes the task'):
            last_own.return_value = Mock(spec=['closes'], closes=True)
            ret = t.ts.closed
            t.assertIs(ret, True)

        with t.subTest('the last event of its own leaves it open'):
            last_own.return_value = Mock(spec=['closes'], closes=False)
            ret = t.ts.closed
            t.assertIs(ret, False)

        with t.subTest('a stream with no event of its own'):
            last_own.return_value = None
            ret = t.ts.closed
            t.assertIs(ret, False)

    @patch.object(TaskStream, '_last_own', new_callable=PropertyMock)
    def test_snapshot(t, last_own: PropertyMock) -> None:
        with t.subTest('the snapshot of the last event of its own'):
            last_own.return_value = Mock(spec=['snapshot'])
            ret = t.ts.snapshot
            t.assertIs(ret, last_own.return_value.snapshot)

        with t.subTest('none without an event of its own'):
            last_own.return_value = None
            ret = t.ts.snapshot
            t.assertIsNone(ret)

    @patch.object(TaskStream, 'own_events', new_callable=PropertyMock)
    def test_list_name(t, own_events: PropertyMock) -> None:
        own_events.return_value = [
            Mock(spec=['list_name'], list_name='a-list'),
            Mock(spec=['list_name'], list_name='chores'),
        ]

        ret = t.ts.list_name

        t.assertEqual(ret, 'chores')

    @patch.object(TaskStream, '_last_own', new_callable=PropertyMock)
    def test_nested(t, last_own: PropertyMock) -> None:
        with t.subTest('the last event of its own is a subtask'):
            last_own.return_value = Mock(spec=['nested'], nested=True)
            ret = t.ts.nested
            t.assertIs(ret, True)

        with t.subTest('the last event of its own is a top-level task'):
            last_own.return_value = Mock(spec=['nested'], nested=False)
            ret = t.ts.nested
            t.assertIs(ret, False)

        with t.subTest('a stream with no event of its own'):
            last_own.return_value = None
            ret = t.ts.nested
            t.assertIs(ret, False)

    @patch.object(TaskStream, 'own_events', new_callable=PropertyMock)
    def test_parent_id(t, own_events: PropertyMock) -> None:
        added = Mock(spec=['parent_id'], parent_id='pt01ab')
        noted = Mock(spec=['parent_id'], parent_id=None)

        with t.subTest('the parent its add names'):
            own_events.return_value = [noted, added, noted]
            ret = t.ts.parent_id
            t.assertEqual(ret, 'pt01ab')

        with t.subTest('none where no event names one'):
            own_events.return_value = [noted]
            ret = t.ts.parent_id
            t.assertIsNone(ret)

    @patch.object(TaskStream, 'own_events', new_callable=PropertyMock)
    def test_parent_path(t, own_events: PropertyMock) -> None:
        own_events.return_value = [
            Mock(spec=['parent_path'], parent_path='A first task'),
            Mock(spec=['parent_path'], parent_path='A last task'),
        ]

        ret = t.ts.parent_path

        t.assertEqual(ret, 'A last task')


def an_entry(kind: str, day: date, attrs: dict[str, str]) -> Mock:
    """A stand-in for one entry of a history that reopens nothing."""
    entry = Mock(spec=['kind', 'day', 'attrs', 'reopen'])
    entry.kind, entry.day, entry.attrs = kind, day, attrs
    entry.reopen = False
    return entry


def set_host_zone(t: TestCase, rules: str) -> None:
    """Give the process the zone of `rules` until the end of the test.

    A POSIX rule needs no time zone database.
    """
    # Cleanups run last first: the variable goes back before the last tzset.
    t.addCleanup(tzset)
    t.enterContext(patch.dict(environ, {'TZ': rules}))
    tzset()


class HistoryEntryTests(TestCase):
    """Unit tests for battodo.history.HistoryEntry."""

    def setUp(t) -> None:
        t.event = Mock(
            spec=['kind', 'completed_on', 'occurred_at', 'attrs', 'reopen']
        )
        t.event.completed_on = None
        t.event.occurred_at = datetime(2026, 10, 2, 8, 30, tzinfo=UTC)
        t.he = HistoryEntry(t.event, ZONE)

    def test_kind(t) -> None:
        ret = t.he.kind
        t.assertIs(ret, t.event.kind)

    def test_day(t) -> None:
        with t.subTest('the local day of occurred_at, in the zone'):
            ret = t.he.day
            t.assertEqual(ret, date(2026, 10, 1))

        with t.subTest('the same instant falls on another day elsewhere'):
            t.he._zone = AHEAD
            ret = t.he.day
            t.assertEqual(ret, date(2026, 10, 2))

        # UTC-7, and UTC-6 from March to November.
        set_host_zone(t, 'MST7MDT,M3.2.0,M11.1.0')
        t.he._zone = None
        host_days = {
            'summer': (
                datetime(2026, 8, 5, 6, 30, tzinfo=UTC),
                date(2026, 8, 5),
            ),
            'winter': (
                datetime(2026, 12, 5, 6, 30, tzinfo=UTC),
                date(2026, 12, 4),
            ),
        }
        for season, (instant, expected) in host_days.items():
            with t.subTest(f'with no zone, the day of the host in {season}'):
                t.event.occurred_at = instant
                ret = t.he.day
                t.assertEqual(ret, expected)

        with t.subTest('the day the completion is for'):
            t.event.completed_on = date(2026, 9, 30)
            ret = t.he.day
            t.assertEqual(ret, date(2026, 9, 30))

    def test_attrs(t) -> None:
        ret = t.he.attrs
        t.assertIs(ret, t.event.attrs)

    def test_reopen(t) -> None:
        ret = t.he.reopen
        t.assertIs(ret, t.event.reopen)
