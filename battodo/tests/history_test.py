from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..history import (
    HistoryEntry,
    HistoryJsonView,
    HistoryView,
    JournalEvent,
    StreamSelection,
    TaskHistory,
    TaskStream,
    _HistoryEntryJsonView,
    _HistoryEntryView,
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

    @patch.object(TaskHistory, '_stream', new_callable=PropertyMock)
    def test_task_id(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(spec=['task_id'], task_id='ab12cd')
        ret = t.th.task_id
        t.assertEqual(ret, 'ab12cd')

    @patch(f'{SRC}.StreamSelection', autospec=True)
    @patch.object(TaskHistory, '_streams', new_callable=PropertyMock)
    def test_stream(
        t,
        streams: PropertyMock,
        stream_selection: MagicMock,
    ) -> None:
        streams.return_value = sentinel.streams

        ret = t.th._stream

        stream_selection.assert_called_once_with(
            sentinel.streams, 'a selector'
        )
        t.assertIs(ret, stream_selection.return_value.stream)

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
        t.permit = a_stream('ab12cd', 'Renew the permit', 1)
        # The later event of a tie on 2026-09-30 is the sweep's.
        t.water = a_stream('qq11rr', 'Water the plants', 30)
        t.sweep = a_stream('dd44ee', 'Sweep the plants', 30)
        t.water.seq, t.sweep.seq = 5, 6
        t.ss = StreamSelection(sentinel.streams, 'a selector')

    @patch.object(StreamSelection, '_choices', 'the choices')
    @patch.object(StreamSelection, 'candidates', new_callable=PropertyMock)
    def test_stream(t, candidates: PropertyMock) -> None:
        with t.subTest('the one stream the selector names'):
            candidates.return_value = [t.water]
            ret = t.ss.stream
            t.assertIs(ret, t.water)

        refused = {
            'no stream': (
                [],
                "no task in the journal matches 'a selector'",
            ),
            'several streams, then the choices': (
                [t.permit, t.water, t.sweep],
                "'a selector' matches 3 tasks in the journal:\nthe choices",
            ),
        }
        for name, (found, message) in refused.items():
            with t.subTest(name):
                candidates.return_value = found

                with t.assertRaises(ValueError) as caught:
                    _ = t.ss.stream

                t.assertEqual(str(caught.exception), message)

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
        newest.return_value = [t.water, t.permit]

        ret = t.ss._choices

        t.assertEqual(
            ret,
            'qq11rr  2026-09-30  Water the plants\n'
            'ab12cd  2026-09-01  Renew the permit',
        )

    @patch.object(StreamSelection, 'candidates', new_callable=PropertyMock)
    def test__newest(t, candidates: PropertyMock) -> None:
        candidates.return_value = [t.permit, t.water, t.sweep]
        ret = t.ss._newest
        t.assertEqual(ret, [t.sweep, t.water, t.permit])


def a_stream(task_id: str, title: str, day: int) -> Any:
    """A stand-in for one stream whose last event falls on a September day.

    Its last event is the `day`-th of the journal.
    """
    stream = Mock(spec=['task_id', 'title', 'day', 'seq'])
    stream.task_id, stream.title = task_id, title
    stream.day, stream.seq = date(2026, 9, day), day
    return stream


class TaskStreamTests(TestCase):
    """Unit tests for battodo.history.TaskStream."""

    def setUp(t) -> None:
        t.ts = TaskStream('task/ab12cd', [], ZONE)

    def test_from_journal(t) -> None:
        journal = Mock(
            spec=['streams'],
            streams={
                'task/bb': sentinel.bb_events,
                'task/aa': sentinel.aa_events,
            },
        )

        first, last = TaskStream.from_journal(journal, sentinel.zone)

        t.assertEqual(first.task_id, 'bb')
        t.assertIs(first._raw_events, sentinel.bb_events)
        t.assertIs(first._zone, sentinel.zone)
        t.assertEqual(last.task_id, 'aa')
        t.assertIs(last._raw_events, sentinel.aa_events)
        t.assertIs(last._zone, sentinel.zone)

    def test_task_id(t) -> None:
        ret = t.ts.task_id
        t.assertEqual(ret, 'ab12cd')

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
        added = Mock(spec=['parent_id'], parent_id='pf11pf')
        noted = Mock(spec=['parent_id'], parent_id=None)

        with t.subTest('the parent its add names'):
            own_events.return_value = [noted, added, noted]
            ret = t.ts.parent_id
            t.assertEqual(ret, 'pf11pf')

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


class JournalEventTests(TestCase):
    """Unit tests for battodo.history.JournalEvent."""

    def setUp(t) -> None:
        t.payload: dict[str, Any] = {}
        t.raw = {
            'seq': 7,
            'type': 'TaskCompleted',
            'occurred_at': '2026-10-02T08:30:00+00:00',
            'payload': t.payload,
        }
        t.je = JournalEvent(t.raw)

    def test_raw(t) -> None:
        ret = t.je.raw
        t.assertIs(ret, t.raw)

    def test_own(t) -> None:
        with t.subTest('an event of the task'):
            ret = t.je.own
            t.assertIs(ret, True)

        with t.subTest('the close of a child in an old journal'):
            t.payload['checklist_item'] = True
            ret = t.je.own
            t.assertIs(ret, False)

    def test__payload(t) -> None:
        ret = t.je._payload
        t.assertIs(ret, t.payload)

    def test_seq(t) -> None:
        ret = t.je.seq
        t.assertEqual(ret, 7)

    def test_kind(t) -> None:
        ret = t.je.kind
        t.assertEqual(ret, 'TaskCompleted')

    def test_completed_on(t) -> None:
        with t.subTest('none where the record holds no day'):
            ret = t.je.completed_on
            t.assertIsNone(ret)

        with t.subTest('the recorded day'):
            t.payload['completed_on'] = '2026-09-30'
            ret = t.je.completed_on
            t.assertEqual(ret, date(2026, 9, 30))

    def test__raw_completed_on(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je._raw_completed_on
            t.assertIsNone(ret)

        with t.subTest('the day as recorded'):
            t.payload['completed_on'] = '2026-09-30'
            ret = t.je._raw_completed_on
            t.assertEqual(ret, '2026-09-30')

    def test_occurred_at(t) -> None:
        ret = t.je.occurred_at
        t.assertEqual(ret, datetime(2026, 10, 2, 8, 30, tzinfo=UTC))

    def test_attrs(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je.attrs
            t.assertEqual(ret, {})

        with t.subTest('the attributes in recorded order'):
            t.payload['attrs'] = {'k': 'v', 'a': 'b'}
            ret = t.je.attrs
            t.assertEqual(list(ret.items()), [('k', 'v'), ('a', 'b')])

    def test_reopen(t) -> None:
        cases: dict[str, tuple[dict[str, Any], bool]] = {
            'no delta': ({}, False),
            'a delta without done': ({'delta': {'P': ['1', '2']}}, False),
            'a completion': ({'delta': {'done': [False, True]}}, False),
            'done turns false': ({'delta': {'done': [True, False]}}, True),
        }
        for name, (payload, expected) in cases.items():
            with t.subTest(name):
                t.payload.clear()
                t.payload.update(payload)

                ret = t.je.reopen

                t.assertIs(ret, expected)

    def test__delta(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je._delta
            t.assertEqual(ret, {})

        with t.subTest('the recorded changes'):
            t.payload['delta'] = sentinel.delta
            ret = t.je._delta
            t.assertIs(ret, sentinel.delta)

    def test_title(t) -> None:
        snapshot = {'title': 'A first'}
        cases: dict[str, tuple[dict[str, Any], str]] = {
            'the snapshot title': ({}, 'A first'),
            'the title delta applied': (
                {'delta': {'title': ['A first', 'A second']}},
                'A second',
            ),
        }
        for name, (payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['payload'] = {'snapshot': snapshot, **payload}

                ret = t.je.title

                t.assertEqual(ret, expected)

    def test__title_delta(t) -> None:
        with t.subTest('none where the event renames nothing'):
            t.payload['delta'] = {'P': ['1', '2']}
            ret = t.je._title_delta
            t.assertIsNone(ret)

        with t.subTest('the old and the new title'):
            t.payload['delta'] = {'title': ['A first', 'A second']}
            ret = t.je._title_delta
            t.assertEqual(ret, ['A first', 'A second'])

    def test__snapshot_title(t) -> None:
        t.payload['snapshot'] = {'title': 'A first'}
        ret = t.je._snapshot_title
        t.assertEqual(ret, 'A first')

    def test_snapshot(t) -> None:
        t.payload['snapshot'] = sentinel.snapshot
        ret = t.je.snapshot
        t.assertIs(ret, sentinel.snapshot)

    def test_closes(t) -> None:
        reschedule = {'delta': {'DUE': ['a', 'b']}}
        cases: dict[str, tuple[str, dict[str, Any], bool]] = {
            'a completion closes the task': ('TaskCompleted', {}, True),
            'a completion that reschedules leaves it open': (
                'TaskCompleted',
                reschedule,
                False,
            ),
            'a scratch closes it': ('TaskScratched', {}, True),
            'a scratch closes it, whatever its delta': (
                'TaskScratched',
                reschedule,
                True,
            ),
            'any other event leaves it open': ('TaskUpdated', {}, False),
        }
        for name, (kind, payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['type'] = kind
                t.raw['payload'] = payload

                ret = t.je.closes

                t.assertIs(ret, expected)

    def test_list_name(t) -> None:
        t.payload['snapshot'] = {'list': 'chores'}
        ret = t.je.list_name
        t.assertEqual(ret, 'chores')

    def test_nested(t) -> None:
        cases: dict[str, tuple[str, dict[str, Any], bool]] = {
            'a path past its own title': (
                'A subtask',
                {'ancestry': 'A task > A subtask'},
                True,
            ),
            'its own title alone': (
                'A subtask',
                {'ancestry': 'A subtask'},
                False,
            ),
            'a title that holds the separator': (
                'A > B',
                {'ancestry': 'A > B'},
                False,
            ),
            'its own title before a rename': (
                'A first',
                {
                    'ancestry': 'A first',
                    'delta': {'title': ['A first', 'A second']},
                },
                False,
            ),
            'no ancestry recorded': ('A subtask', {}, False),
        }
        for name, (title, payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['payload'] = {'snapshot': {'title': title}, **payload}

                ret = t.je.nested

                t.assertIs(ret, expected)

    def test__ancestry(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je._ancestry
            t.assertIsNone(ret)

        with t.subTest('the recorded path'):
            t.payload['ancestry'] = 'A task > A subtask'
            ret = t.je._ancestry
            t.assertEqual(ret, 'A task > A subtask')

    def test_parent_id(t) -> None:
        with t.subTest('none where the record names no parent'):
            ret = t.je.parent_id
            t.assertIsNone(ret)

        with t.subTest('the parent the record names'):
            t.payload['parent'] = 'pf11pf'
            ret = t.je.parent_id
            t.assertEqual(ret, 'pf11pf')

    def test_parent_path(t) -> None:
        t.payload['snapshot'] = {'title': 'A subtask'}
        cases = {
            'the path without the title of the subtask': (
                'A task > A step > A subtask',
                'A task > A step',
            ),
            'a parent with the same title stays in it': (
                'A task > A subtask > A subtask',
                'A task > A subtask',
            ),
        }
        for name, (ancestry, expected) in cases.items():
            with t.subTest(name):
                t.payload['ancestry'] = ancestry
                ret = t.je.parent_path
                t.assertEqual(ret, expected)


class HistoryViewTests(TestCase):
    """Unit tests for battodo.history.HistoryView."""

    def setUp(t) -> None:
        t.history = Mock(spec=['task_id', 'title', 'entries'])
        t.history.task_id = 'ab12cd'
        t.history.title = 'A task title'
        t.hv = HistoryView(t.history)

    @patch.object(HistoryView, '_entry_lines', new_callable=PropertyMock)
    @patch.object(HistoryView, '_header', 'A header')
    def test_text(t, entry_lines: PropertyMock) -> None:
        with t.subTest('the header, then the lines of the entries'):
            entry_lines.return_value = ['  a day', '    k=v']
            ret = t.hv.text
            t.assertEqual(ret, 'A header\n  a day\n    k=v')

        with t.subTest('a history with no entries is its header'):
            entry_lines.reset_mock()
            entry_lines.return_value = []

            ret = t.hv.text

            t.assertEqual(ret, 'A header')

    @patch.object(HistoryView, '_marker', 'the marker')
    def test_header(t) -> None:
        with t.subTest('the title, then the id'):
            ret = t.hv._header
            t.assertEqual(ret, 'A task title the marker')

        with t.subTest('the id alone where no title is recorded'):
            t.history.title = None
            ret = t.hv._header
            t.assertEqual(ret, 'the marker')

    @patch.object(HistoryView, '_entries', new_callable=PropertyMock)
    def test__entry_lines(t, entries: PropertyMock) -> None:
        entries.return_value = [
            Mock(spec=['lines'], lines=['  a day', '    k=v']),
            Mock(spec=['lines'], lines=['  another day']),
        ]

        ret = t.hv._entry_lines

        t.assertEqual(ret, ['  a day', '    k=v', '  another day'])

    def test__marker(t) -> None:
        ret = t.hv._marker
        t.assertEqual(ret, '[ID:ab12cd]')

    @patch(f'{SRC}._HistoryEntryView', autospec=True)
    def test_entries(t, history_entry_view: MagicMock) -> None:
        t.history.entries = [sentinel.first, sentinel.second]
        history_entry_view.side_effect = [sentinel.shown, sentinel.next]

        ret = t.hv._entries

        t.assertEqual(ret, [sentinel.shown, sentinel.next])
        history_entry_view.assert_has_calls(
            [call(sentinel.first), call(sentinel.second)]
        )


class HistoryEntryViewTests(TestCase):
    """Unit tests for battodo.history._HistoryEntryView."""

    def setUp(t) -> None:
        t.entry = Mock(spec=['kind', 'day', 'attrs'])
        t.entry.kind = 'TaskCompleted'
        t.entry.day = date(2026, 9, 30)
        t.entry.attrs = {}
        t.hev = _HistoryEntryView(t.entry)

    @patch.object(_HistoryEntryView, '_day', 'the day')
    def test_lines(t) -> None:
        with t.subTest('the day and the kind'):
            ret = t.hev.lines
            t.assertEqual(ret, ['  the day  TaskCompleted'])

        with t.subTest('then each attribute, in recorded order'):
            t.entry.attrs = {'place': 'Main St, Suite 4', 'cost': '45.00'}

            ret = t.hev.lines

            t.assertEqual(
                ret,
                [
                    '  the day  TaskCompleted',
                    '    place=Main St, Suite 4',
                    '    cost=45.00',
                ],
            )

    def test__day(t) -> None:
        ret = t.hev._day
        t.assertEqual(ret, '2026-09-30')


class HistoryJsonViewTests(TestCase):
    """Unit tests for battodo.history.HistoryJsonView."""

    def setUp(t) -> None:
        t.history = Mock(spec=['task_id', 'title', 'entries'])
        t.history.task_id = 'ab12cd'
        t.history.title = 'A task title'
        t.hjv = HistoryJsonView(t.history)

    @patch.object(HistoryJsonView, '_data', new_callable=PropertyMock)
    def test_json(t, data: PropertyMock) -> None:
        data.return_value = {'id': 'ab12cd', 'entries': []}
        ret = t.hjv.json
        t.assertEqual(ret, '{\n  "id": "ab12cd",\n  "entries": []\n}')

    @patch.object(HistoryJsonView, '_entries', new_callable=PropertyMock)
    def test_data(t, entries: PropertyMock) -> None:
        entries.return_value = [Mock(spec=['data'], data={'k': 'v'})]

        with t.subTest('the id, the title and the entries'):
            ret = t.hjv._data
            t.assertEqual(
                ret,
                {
                    'id': 'ab12cd',
                    'title': 'A task title',
                    'entries': [{'k': 'v'}],
                },
            )

        with t.subTest('a title that is not recorded is null'):
            t.history.title = None
            ret = t.hjv._data
            t.assertIsNone(ret['title'])

    @patch(f'{SRC}._HistoryEntryJsonView', autospec=True)
    def test_entries(t, history_entry_json_view: MagicMock) -> None:
        t.history.entries = [sentinel.first, sentinel.second]
        history_entry_json_view.side_effect = [sentinel.shown, sentinel.next]

        ret = t.hjv._entries

        t.assertEqual(ret, [sentinel.shown, sentinel.next])
        history_entry_json_view.assert_has_calls(
            [call(sentinel.first), call(sentinel.second)]
        )


class HistoryEntryJsonViewTests(TestCase):
    """Unit tests for battodo.history._HistoryEntryJsonView."""

    def setUp(t) -> None:
        t.entry = Mock(spec=['kind', 'day', 'attrs'])
        t.entry.kind = 'TaskCompleted'
        t.entry.day = date(2026, 9, 30)
        t.entry.attrs = {'cost': '45.00'}
        t.hejv = _HistoryEntryJsonView(t.entry)

    def test_data(t) -> None:
        ret = t.hejv.data
        t.assertEqual(
            ret,
            {
                'kind': 'TaskCompleted',
                'day': '2026-09-30',
                'attrs': {'cost': '45.00'},
            },
        )
