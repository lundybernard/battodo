import json
from datetime import UTC, datetime
from io import TextIOWrapper
from pathlib import Path
from unittest import TestCase
from unittest.mock import (
    MagicMock,
    Mock,
    PropertyMock,
    call,
    patch,
    sentinel,
)

from ..journal import (
    JOURNAL_DIRNAME,
    JOURNAL_FILENAME,
    LOCK_EX,
    LOCK_UN,
    SCHEMA_VERSION,
    Event,
    Journal,
    _event,
    new_task_id,
)

SRC = 'battodo.journal'
# The instant the mocked clock reports.
STAMP = '2026-08-05T17:30:00+00:00'
# The least that a line holds to be an event.
EVENT = {'stream_id': 'task/aa', 'occurred_at': STAMP}


class NewTaskIdTests(TestCase):
    """Unit tests for battodo.journal.new_task_id."""

    def test_shape(t) -> None:
        for _ in range(20):
            value = new_task_id()

            t.assertEqual(len(value), 6)
            t.assertTrue(
                all(c in '0123456789abcdefghijklmnopqrstuvwxyz' for c in value)
            )

    def test_varies(t) -> None:
        ids = {new_task_id() for _ in range(20)}
        another = {new_task_id()}
        t.assertNotEqual(ids, another)


class EventTests(TestCase):
    """Unit tests for battodo.journal._event."""

    def test_object(t) -> None:
        ret = _event(json.dumps(EVENT))
        t.assertEqual(ret, EVENT)

    def test_unreadable_line(t) -> None:
        whole = json.dumps(EVENT)
        cases = {
            'a cut line': whole[:-1],
            'two records on one line': whole + whole,
            'a value that is no object': '5',
            'an object with no stream': json.dumps({'occurred_at': STAMP}),
            # A byte that is not UTF-8, as `Journal.text` holds it.
            'a byte that is not UTF-8': whole.replace('aa', '\udcff'),
            'an object with no time': '{"stream_id": "task/aa"}',
            'a time that is no text': json.dumps(EVENT | {'occurred_at': 5}),
            'a time that does not parse': whole.replace(STAMP, 'soon'),
            'a time with no offset': whole.replace('+00:00', ''),
        }
        for name, line in cases.items():
            with t.subTest(f'{name}: none'):
                ret = _event(line)
                t.assertIsNone(ret)


class JournalTests(TestCase):
    """Unit tests for battodo.journal.Journal.

    The journal with its file, its lock and its clock stood in for.
    """

    Path: MagicMock
    flock: MagicMock
    fsync: MagicMock
    uuid4: MagicMock
    datetime: MagicMock

    def setUp(t) -> None:
        for target in ('Path', 'flock', 'fsync', 'uuid4', 'datetime'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.uuid4.return_value = 'ffff-1'
        t.datetime.now.return_value.isoformat.return_value = STAMP
        t.datetime.fromisoformat.side_effect = datetime.fromisoformat

        t.file = MagicMock(spec=Path)
        t.source = t.Path.return_value.expanduser.return_value
        t.journal_dir = MagicMock(spec=Path)
        t.source.__truediv__.return_value = t.journal_dir
        t.journal_dir.__truediv__.return_value = t.file
        t.handle = MagicMock(spec=TextIOWrapper)
        t.file.open.return_value.__enter__.return_value = t.handle

        t.journal = Journal(sentinel.source_dir)

    def test_path(t) -> None:
        with t.subTest('the constructor derives nothing'):
            t.Path.assert_not_called()

        with t.subTest('the log sits in the journal directory of the source'):
            ret = t.journal.path

            t.assertEqual(ret, t.file)
            t.source.__truediv__.assert_called_once_with(JOURNAL_DIRNAME)
            t.journal_dir.__truediv__.assert_called_once_with(JOURNAL_FILENAME)

        with t.subTest('a ~ in the source expands to the home directory'):
            t.Path.return_value.expanduser.assert_called_once_with()

    def test_text(t) -> None:
        with t.subTest('a journal that is not there is empty text'):
            t.file.exists.return_value = False

            ret = t.journal.text

            t.assertEqual(ret, '')
            t.file.read_text.assert_not_called()

        with t.subTest('otherwise the file it points at'):
            t.journal.__dict__.pop('text', None)
            t.file.exists.return_value = True
            t.file.read_text.return_value = sentinel.text

            ret = t.journal.text

            t.assertEqual(ret, sentinel.text)
            t.file.read_text.assert_called_once_with(
                encoding='utf-8', errors='surrogateescape'
            )

    def test_events(t) -> None:
        t.journal._records = [(1, {'seq': 1}), (2, None), (4, {'seq': 3})]
        ret = t.journal.events
        t.assertEqual(ret, [{'seq': 1}, {'seq': 3}])

    def test_unreadable(t) -> None:
        t.journal._records = [(1, None), (2, {'seq': 2}), (4, None)]
        ret = t.journal.unreadable
        t.assertEqual(ret, '1, 4')

    @patch(f'{SRC}._event', autospec=True)
    def test__records(t, _event: MagicMock) -> None:
        _event.side_effect = [{'seq': 1}, None]

        with t.subTest('each line that is not blank, by its number'):
            t.journal.text = 'a record\n\na cut record'

            ret = t.journal._records

            t.assertEqual(ret, [(1, {'seq': 1}), (3, None)])
            t.assertEqual(
                _event.mock_calls, [call('a record'), call('a cut record')]
            )

        with t.subTest('empty text holds no records'):
            _event.reset_mock()
            t.journal.__dict__.pop('_records', None)
            t.journal.text = ''

            ret = t.journal._records

            t.assertEqual(ret, [])

    def test_streams(t) -> None:
        t.journal.events = [
            {'seq': 1, 'stream_id': 'task/bb'},
            {'seq': 2, 'stream_id': 'task/aa'},
            {'seq': 3, 'stream_id': 'task/bb'},
        ]

        ret = t.journal.streams

        # In the order of its first event, each in journal order.
        t.assertEqual(
            list(ret.items()),
            [
                (
                    'task/bb',
                    [
                        {'seq': 1, 'stream_id': 'task/bb'},
                        {'seq': 3, 'stream_id': 'task/bb'},
                    ],
                ),
                ('task/aa', [{'seq': 2, 'stream_id': 'task/aa'}]),
            ],
        )

    @patch.object(Journal, 'streams', new_callable=PropertyMock)
    def test_task_ids(t, streams: PropertyMock) -> None:
        streams.return_value = {'task/bb': [], 'task/aa': []}
        ret = t.journal.task_ids
        t.assertEqual(ret, {'aa', 'bb'})

    def test_append(t) -> None:
        # A stale read: the file has gained an event since.
        t.journal.events = [{'stream_id': 'task/aa'}]
        t.journal._records = [(1, {'stream_id': 'task/aa'})]
        t.file.exists.return_value = True
        line = json.dumps(EVENT)
        t.file.read_text.return_value = (
            f'{line}\n{line.replace("task/aa", "task/bb")}\n'
        )

        ret = t.journal.append(
            'TaskUpdated',
            'task/aa',
            {'delta': {}},
            actor='agent',
            source_file='a-list.md',
            occurred_at='2026-08-05T18:00:00+00:00',
        )

        with t.subTest('the journal directory is made before the write'):
            t.file.parent.mkdir.assert_called_once_with(
                parents=True,
                exist_ok=True,
            )

        with t.subTest('the file opens for append, as UTF-8'):
            t.file.open.assert_called_once_with('a', encoding='utf-8')

        with t.subTest('under an exclusive lock, released at the end'):
            taken, released = t.flock.call_args_list
            t.assertEqual(taken.args[1], LOCK_EX)
            t.assertEqual(released.args[1], LOCK_UN)

        with t.subTest('the event counts the file as the lock found it'):
            t.assertEqual(ret['seq'], 3)
            t.assertEqual(ret['stream_seq'], 2)

        with t.subTest('the change time is given, the record time is now'):
            t.assertEqual(ret['occurred_at'], '2026-08-05T18:00:00+00:00')
            t.assertEqual(ret['recorded_at'], STAMP)

        with t.subTest('the event returned is the one written'):
            t.handle.write.assert_called_once_with(json.dumps(ret) + '\n')

        with t.subTest('and the write drops the read it invalidates'):
            t.assertNotIn('text', t.journal.__dict__)
            t.assertNotIn('events', t.journal.__dict__)
            t.assertNotIn('_records', t.journal.__dict__)

    @patch.object(Journal, '_write_records', autospec=True)
    @patch.object(Journal, '_take', autospec=True)
    @patch.object(Journal, 'next_event', autospec=True)
    @patch.object(Journal, '_forget', autospec=True)
    def test_extend(
        t,
        forget: MagicMock,
        next_event: MagicMock,
        take: MagicMock,
        write_records: MagicMock,
    ) -> None:
        # Each step goes on one record, in order.
        steps = Mock(
            spec=['flock', 'forget', 'next_event', 'take', 'write_records']
        )
        steps.attach_mock(t.flock, 'flock')
        steps.attach_mock(forget.mock, 'forget')
        steps.attach_mock(next_event.mock, 'next_event')
        steps.attach_mock(take.mock, 'take')
        steps.attach_mock(write_records.mock, 'write_records')
        fileno = t.handle.fileno.return_value
        records = [sentinel.stamp, sentinel.added]
        next_event.side_effect = records
        events = [
            Event('TaskUpdated', 'task/aa', {'delta': {}}),
            Event('TaskAdded', 'task/bb', {'snapshot': {}}),
        ]
        stamp, added = events

        with t.subTest('default parameters'):
            ret = t.journal.extend(
                events,
                actor='agent',
                source_file='a-list.md',
                # Default: occurred_at=None,
            )

            shared = {
                'actor': 'agent',
                'source_file': 'a-list.md',
                'occurred_at': None,
                'recorded_at': STAMP,
            }
            t.assertEqual(ret, records)
            # One write, under the lock. Each record counts the ones before it.
            t.assertEqual(
                steps.mock_calls,
                [
                    call.flock(fileno, LOCK_EX),
                    call.forget(t.journal),
                    call.next_event(t.journal, *stamp, **shared),
                    call.take(t.journal, sentinel.stamp),
                    call.next_event(t.journal, *added, **shared),
                    call.take(t.journal, sentinel.added),
                    call.write_records(t.journal, t.handle, records),
                    call.forget(t.journal),
                    call.flock(fileno, LOCK_UN),
                ],
            )

        with t.subTest('the journal directory is made before the write'):
            t.file.parent.mkdir.assert_called_once_with(
                parents=True,
                exist_ok=True,
            )

        with t.subTest('the file opens for append, as UTF-8'):
            t.file.open.assert_called_once_with('a', encoding='utf-8')

        with t.subTest('the clock is read once'):
            t.datetime.now.assert_called_once_with(UTC)

        with t.subTest('the change time is given, the record time is now'):
            next_event.reset_mock()
            next_event.side_effect = [sentinel.stamp]

            t.journal.extend(
                events[:1],
                actor='agent',
                source_file='a-list.md',
                occurred_at='2026-08-05T18:00:00+00:00',
            )

            next_event.assert_called_once_with(
                t.journal,
                *events[0],
                **shared | {'occurred_at': '2026-08-05T18:00:00+00:00'},
            )

        with t.subTest('a failed write drops the read, and frees the lock'):
            steps.reset_mock()
            next_event.side_effect = [sentinel.stamp]
            failure = OSError(28, 'No space left on device')
            write_records.side_effect = failure

            with t.assertRaises(OSError) as caught:
                t.journal.extend(
                    events[:1], actor='agent', source_file='a-list.md'
                )

            t.assertIs(caught.exception, failure)
            t.assertEqual(
                steps.mock_calls[-2:],
                [call.forget(t.journal), call.flock(fileno, LOCK_UN)],
            )

    @patch.object(Journal, '_ordered_time', autospec=True)
    def test_next_event(t, _ordered_time: MagicMock) -> None:
        _ordered_time.return_value = '2026-08-05T18:00:00+00:00'
        t.journal._records = [
            (1, {'stream_id': 'task/aa'}),
            (2, {'stream_id': 'task/bb'}),
        ]

        with t.subTest('the envelope carries the event and its metadata'):
            ret = t.journal.next_event(
                'TaskUpdated',
                'task/aa',
                {'delta': {}},
                actor='agent',
                source_file='a-list.md',
                occurred_at=None,
                recorded_at=STAMP,
            )

            t.assertEqual(
                ret,
                {
                    'seq': 3,
                    'event_id': 'ffff-1',
                    'stream_id': 'task/aa',
                    'stream_seq': 2,
                    'type': 'TaskUpdated',
                    'schema_version': SCHEMA_VERSION,
                    'occurred_at': '2026-08-05T18:00:00+00:00',
                    'recorded_at': STAMP,
                    'metadata': {
                        'actor': 'agent',
                        'source_file': 'a-list.md',
                    },
                    'payload': {'delta': {}},
                },
            )
            _ordered_time.assert_called_once_with(t.journal, STAMP)

        with t.subTest('a given time is the one that is ordered'):
            _ordered_time.reset_mock()

            ret = t.journal.next_event(
                'TaskUpdated',
                'task/aa',
                {},
                actor='agent',
                source_file='a-list.md',
                occurred_at='2026-08-05T09:00:00+00:00',
                recorded_at=STAMP,
            )

            t.assertEqual(ret['occurred_at'], '2026-08-05T18:00:00+00:00')
            t.assertEqual(ret['recorded_at'], STAMP)
            _ordered_time.assert_called_once_with(
                t.journal, '2026-08-05T09:00:00+00:00'
            )

    def test_next_seq(t) -> None:
        with t.subTest('the first event is one'):
            t.journal._records = []
            ret = t.journal.next_seq
            t.assertEqual(ret, 1)

        with t.subTest('one past the lines, an unreadable one included'):
            t.journal._records = [(1, None), (2, {'stream_id': 'task/bb'})]

            ret = t.journal.next_seq

            t.assertEqual(ret, 3)

    def test_next_stream_seq(t) -> None:
        t.journal.events = [
            {'stream_id': 'task/aa'},
            {'stream_id': 'task/bb'},
            {'stream_id': 'task/aa'},
        ]

        with t.subTest('one past the events of the stream'):
            ret = t.journal.next_stream_seq('task/aa')
            t.assertEqual(ret, 3)

        with t.subTest('a stream with no events starts at one'):
            ret = t.journal.next_stream_seq('task/cc')
            t.assertEqual(ret, 1)

    def test__ordered_time(t) -> None:
        raised = '2026-08-05T17:30:00.000001+00:00'
        # Each case: the instant, and the time that the event takes.
        cases = {
            'a later instant stays': (
                '2026-08-05T18:00:00+00:00',
                '2026-08-05T18:00:00+00:00',
            ),
            'the latest instant is raised': (STAMP, raised),
            'an earlier instant is raised past the latest': (
                '2026-08-05T09:00:00+00:00',
                raised,
            ),
        }
        t.journal.events = [EVENT]
        for name, (instant, expected) in cases.items():
            with t.subTest(name):
                ret = t.journal._ordered_time(instant)
                t.assertEqual(ret, expected)

        with t.subTest('an instant with no event before it stays'):
            t.journal.events = []
            ret = t.journal._ordered_time(STAMP)
            t.assertEqual(ret, STAMP)

    def test__latest(t) -> None:
        with t.subTest('none without an event'):
            t.journal.events = []
            ret = t.journal._latest
            t.assertIsNone(ret)

        with t.subTest('the latest instant, by time and not by place'):
            # The text of this earlier instant sorts last.
            earlier = EVENT | {'occurred_at': '2026-08-05T19:00:00+02:00'}
            t.journal.events = [earlier, EVENT, earlier]

            ret = t.journal._latest

            t.assertEqual(ret, datetime(2026, 8, 5, 17, 30, tzinfo=UTC))

    def test__take(t) -> None:
        with t.subTest('events that are not read yet stay so'):
            t.journal._records = []
            t.journal._take({'seq': 1})
            t.assertNotIn('events', t.journal.__dict__)

        with t.subTest('events that an earlier read cached are read again'):
            t.journal._records = [(1, {'seq': 1}), (2, None)]
            t.journal.events = [{'seq': 1}]

            t.journal._take({'seq': 3})

            t.assertEqual(t.journal.events, [{'seq': 1}, {'seq': 3}])
            t.assertEqual(t.journal.next_seq, 4)

    def test__write_records(t) -> None:
        t.journal.text = '{"seq": 1}'

        t.journal._write_records(t.handle, [{'seq': 2}, {'seq': 3}])

        with t.subTest('one write holds each record on a line of its own'):
            t.handle.write.assert_called_once_with(
                '\n{"seq": 2}\n{"seq": 3}\n'
            )

        with t.subTest('and flushed to the disk it claims to be on'):
            t.handle.flush.assert_called_once_with()
            t.fsync.assert_called_once_with(t.handle.fileno.return_value)

    def test__write(t) -> None:
        t.journal.text = '{"seq": 1}'

        t.journal._write(t.handle, {'seq': 2})

        with t.subTest('the event is written as one JSON line of its own'):
            t.handle.write.assert_called_once_with('\n{"seq": 2}\n')

        with t.subTest('and flushed to the disk it claims to be on'):
            t.handle.flush.assert_called_once_with()
            t.fsync.assert_called_once_with(t.handle.fileno.return_value)

    def test__lead(t) -> None:
        cases = {
            'nothing before the first record': ('', ''),
            'nothing after a line end': ('{"seq": 1}\n', ''),
            'a line end after a line without one': ('{"seq": 1}', '\n'),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                t.journal.text = text
                ret = t.journal._lead
                t.assertEqual(ret, expected)
