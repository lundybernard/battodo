from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..history import (
    HistoryEntry,
    RefusalError,
    StreamSelection,
    TaskHistory,
    TaskStream,
    _edited,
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

    @patch.object(TaskHistory, '_own_entries', new_callable=PropertyMock)
    def test_every_entry(t, own_entries: PropertyMock) -> None:
        added = an_entry('TaskAdded', date(2026, 9, 1), {})
        updated = an_entry('TaskUpdated', date(2026, 9, 30), {})
        backdated = an_entry('TaskCompleted', date(2026, 9, 2), {})
        reopened = an_entry('TaskUpdated', date(2026, 9, 30), {})
        own_entries.return_value = [added, updated, backdated, reopened]

        ret = t.th.every_entry

        # Newest first by day, and the later event first in a tie.
        t.assertEqual(ret, [reopened, updated, backdated, added])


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

    @patch(f'{SRC}.shown_lines', autospec=True)
    @patch.object(StreamSelection, '_newest', new_callable=PropertyMock)
    def test__choices(t, newest: PropertyMock, shown_lines: MagicMock) -> None:
        newest.return_value = [t.tied, t.early]

        ret = t.ss._choices

        shown_lines.assert_called_once_with(
            [
                'tt01ab  2026-09-30  The tied task',
                'et01ab  2026-09-01  An early task',
            ]
        )
        t.assertEqual(ret, shown_lines.return_value)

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

    @patch.object(TaskStream, '_last_transition', new_callable=PropertyMock)
    def test_closed(t, last_transition: PropertyMock) -> None:
        with t.subTest('the last transition closes the task'):
            last_transition.return_value = Mock(spec=['closes'], closes=True)
            ret = t.ts.closed
            t.assertIs(ret, True)

        with t.subTest('the last transition reopens it'):
            last_transition.return_value = Mock(spec=['closes'], closes=False)
            ret = t.ts.closed
            t.assertIs(ret, False)

        with t.subTest('a stream with no transition'):
            last_transition.return_value = None
            ret = t.ts.closed
            t.assertIs(ret, False)

    @patch.object(TaskStream, '_changes', new_callable=PropertyMock)
    def test__last_transition(t, changes: PropertyMock) -> None:
        close = a_change('TaskCompleted', transition=True)
        reopen = a_change('TaskUpdated', transition=True)
        note = a_change('TaskAnnotated')

        with t.subTest('a close, before a note'):
            changes.return_value = [reopen, close, note]
            ret = t.ts._last_transition
            t.assertIs(ret, close.event)

        with t.subTest('a close, before a completion that reschedules'):
            changes.return_value = [close, a_change('TaskCompleted')]
            ret = t.ts._last_transition
            t.assertIs(ret, close.event)

        with t.subTest('a reopen, after a close'):
            changes.return_value = [close, reopen]
            ret = t.ts._last_transition
            t.assertIs(ret, reopen.event)

        with t.subTest('none among other events'):
            changes.return_value = [note]
            ret = t.ts._last_transition
            t.assertIsNone(ret)

    @patch(f'{SRC}.TaskChange', autospec=True)
    @patch.object(TaskStream, 'own_events', new_callable=PropertyMock)
    def test__changes(
        t, own_events: PropertyMock, task_change: MagicMock
    ) -> None:
        early, late = Mock(spec=['key'], key=1), Mock(spec=['key'], key=2)
        own_events.return_value = [sentinel.late, sentinel.early]
        task_change.side_effect = [late, early]

        ret = t.ts._changes

        t.assertEqual(ret, [early, late])
        t.assertEqual(
            task_change.call_args_list,
            [call(sentinel.late), call(sentinel.early)],
        )

    @patch(f'{SRC}._edited', autospec=True)
    @patch.object(TaskStream, '_changes', new_callable=PropertyMock)
    def test_snapshot(t, changes: PropertyMock, edited: MagicMock) -> None:
        close = a_change('TaskCompleted', transition=True)
        reopen = a_change('TaskUpdated', transition=True)
        update, add = a_change('TaskUpdated'), a_change('TaskAdded')
        note = a_change('TaskAnnotated')

        with t.subTest('the last transition, without an earlier update'):
            changes.return_value = [add, reopen, update, close, note]
            ret = t.ts.snapshot
            t.assertIs(ret, close.event.snapshot)

        with t.subTest('a later completion that reschedules'):
            changes.return_value = [close, a_change('TaskCompleted')]
            ret = t.ts.snapshot
            t.assertIs(ret, close.event.snapshot)

        with t.subTest('each later update and add changes it in turn'):
            edited.reset_mock()
            edited.side_effect = [sentinel.once, sentinel.twice]
            changes.return_value = [close, update, note, add]

            ret = t.ts.snapshot

            t.assertIs(ret, sentinel.twice)
            t.assertEqual(
                edited.call_args_list,
                [call(close.event.snapshot, update), call(sentinel.once, add)],
            )

        with t.subTest('none without a transition'):
            changes.return_value = [add, update]
            ret = t.ts.snapshot
            t.assertIsNone(ret)

    @patch.object(TaskStream, 'snapshot', new_callable=PropertyMock)
    def test_list_name(t, snapshot: PropertyMock) -> None:
        snapshot.return_value = {'list': 'chores'}
        ret = t.ts.list_name
        t.assertEqual(ret, 'chores')

    @patch.object(TaskStream, '_last_transition', new_callable=PropertyMock)
    def test_nested(t, last_transition: PropertyMock) -> None:
        with t.subTest('the last transition is of a subtask'):
            last_transition.return_value = Mock(spec=['nested'], nested=True)
            ret = t.ts.nested
            t.assertIs(ret, True)

        with t.subTest('the last transition is of a top-level task'):
            last_transition.return_value = Mock(spec=['nested'], nested=False)
            ret = t.ts.nested
            t.assertIs(ret, False)

        with t.subTest('a stream with no transition'):
            last_transition.return_value = None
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

    @patch.object(TaskStream, '_last_transition', new_callable=PropertyMock)
    def test_parent_path(t, last_transition: PropertyMock) -> None:
        with t.subTest('the path that the last transition records'):
            last_transition.return_value = Mock(
                spec=['parent_path'], parent_path='A last task'
            )

            ret = t.ts.parent_path

            t.assertEqual(ret, 'A last task')

        with t.subTest('empty without a transition'):
            last_transition.return_value = None
            ret = t.ts.parent_path
            t.assertEqual(ret, '')


def a_change(kind: str, *, transition: bool = False) -> Mock:
    """A stand-in for the change of one event of the type `kind`."""
    event = Mock(spec=['kind', 'transition', 'snapshot'])
    event.kind, event.transition = kind, transition
    return Mock(spec=['event'], event=event)


class EditedTests(TestCase):
    """Unit tests for battodo.history._edited."""

    @patch(f'{SRC}.ListState', autospec=True)
    @patch(f'{SRC}.TaskState', autospec=True)
    def test_change(t, task_state: MagicMock, list_state: MagicMock) -> None:
        state = Mock(spec=['edit', 'title', 'fields', 'description'])
        task_state.from_snapshot.return_value = state
        change = Mock(spec=['delta', 'moves', 'list_name'])
        change.list_name = 'a-new-list'
        listed, unlisted = {'done': True, 'list': 'a-list'}, {'done': True}
        cases: dict[str, tuple[dict[str, Any], bool, dict[str, Any]]] = {
            'the list of the snapshot stays': (listed, False, listed),
            'an old snapshot names no list': (unlisted, False, unlisted),
            'a move names the new list': (
                listed,
                True,
                {'done': True, 'list': 'a-new-list'},
            ),
        }

        for name, (snapshot, moves, kept) in cases.items():
            with t.subTest(name):
                for mock in (task_state, list_state, state):
                    mock.reset_mock()
                change.moves = moves

                ret = _edited(snapshot, change)

                t.assertEqual(
                    ret,
                    {
                        **kept,
                        'title': state.title,
                        'fields': state.fields,
                        'description': state.description,
                    },
                )
                list_state.assert_called_once_with('', [], [])
                task_state.from_snapshot.assert_called_once_with(
                    snapshot, list_state.return_value
                )
                state.edit.assert_called_once_with(change.delta)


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
            spec=[
                'kind',
                'day',
                'occurred_at',
                'attrs',
                'reopen',
                'closes',
                'delta',
                'first_description',
            ]
        )
        t.event.day = None
        t.event.occurred_at = datetime(2026, 10, 2, 8, 30, tzinfo=UTC)
        t.event.first_description = None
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

        with t.subTest('the day the record holds'):
            t.event.day = date(2026, 9, 30)
            ret = t.he.day
            t.assertEqual(ret, date(2026, 9, 30))

    def test_actor(t) -> None:
        t.he._event = Mock(spec=['actor'])
        ret = t.he.actor
        t.assertIs(ret, t.he._event.actor)

    def test_front_end(t) -> None:
        t.he._event = Mock(spec=['front_end'])
        ret = t.he.front_end
        t.assertIs(ret, t.he._event.front_end)

    def test_attrs(t) -> None:
        ret = t.he.attrs
        t.assertIs(ret, t.event.attrs)

    def test_reopen(t) -> None:
        ret = t.he.reopen
        t.assertIs(ret, t.event.reopen)

    def test_closes(t) -> None:
        ret = t.he.closes
        t.assertIs(ret, t.event.closes)

    def test_changes(t) -> None:
        with t.subTest('no change'):
            t.event.delta = {}
            ret = t.he.changes
            t.assertEqual(ret, {})

        with t.subTest('each field in recorded order'):
            t.event.delta = {
                'P': ['3', '4'],
                'done': [True, False],
                'removed': [False, True],
                'DUE': [None, '2026-10-02'],
            }

            ret = t.he.changes

            changes = [('P', ('3', '4')), ('DUE', (None, '2026-10-02'))]
            t.assertEqual([*ret.items()], changes)

        with t.subTest('the first description, after each recorded change'):
            t.event.delta = {'P': [None, '3']}
            t.event.first_description = 'A first description'

            ret = t.he.changes

            first = ('description', (None, 'A first description'))
            t.assertEqual([*ret.items()], [('P', (None, '3')), first])

        # `done` is no field, and its record can be damaged too.
        for name, values in (
            ('P', 'ab'),
            ('P', 5),
            ('P', ['3']),
            ('P', ['3', '4', '5']),
            ('done', 'ab'),
        ):
            with t.subTest('no list of two values', name=name, values=values):
                t.event.delta = {name: values}

                with t.assertRaises(ValueError) as caught:
                    _ = t.he.changes

                t.assertEqual(
                    str(caught.exception),
                    f"the change of '{name}' is not a list of two values",
                )
