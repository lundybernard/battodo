import json
from datetime import UTC, datetime
from errno import ESTALE
from io import FileIO
from os import strerror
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
    SCHEMA_VERSION,
    Event,
    Journal,
    decode_event,
    encode_event,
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


class DecodeEventTests(TestCase):
    """Unit tests for battodo.journal.decode_event."""

    def test_object(t) -> None:
        ret = decode_event(json.dumps(EVENT))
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
                ret = decode_event(line)
                t.assertIsNone(ret)


class EncodeEventTests(TestCase):
    """Unit tests for battodo.journal.encode_event."""

    def test_line(t) -> None:
        ret = encode_event({'seq': 1, 'payload': {'title': 'caf\u00e9'}})

        t.assertEqual(ret, r'{"seq": 1, "payload": {"title": "caf\u00e9"}}')


class JournalTests(TestCase):
    """Unit tests for battodo.journal.Journal.

    The journal with its file, its append and its clock stood in for.
    """

    Path: MagicMock
    append_to: MagicMock
    write_all: MagicMock
    fsync: MagicMock
    uuid4: MagicMock
    datetime: MagicMock

    def setUp(t) -> None:
        for target in (
            'Path',
            'append_to',
            'write_all',
            'fsync',
            'uuid4',
            'datetime',
        ):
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
        t.handle = MagicMock(spec=FileIO)
        t.append_to.return_value.__enter__.return_value = t.handle
        t.append_to.return_value.__exit__.return_value = None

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

    @patch(f'{SRC}.decode_event', autospec=True)
    def test__records(t, decode_event: MagicMock) -> None:
        decode_event.side_effect = [{'seq': 1}, None]

        with t.subTest('each line that is not blank, by its number'):
            t.journal.text = 'a record\n\na cut record'

            ret = t.journal._records

            t.assertEqual(ret, [(1, {'seq': 1}), (3, None)])
            t.assertEqual(
                decode_event.mock_calls,
                [call('a record'), call('a cut record')],
            )

        with t.subTest('empty text holds no records'):
            decode_event.reset_mock()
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
        in_order = [
            (
                'task/bb',
                [
                    {'seq': 1, 'stream_id': 'task/bb'},
                    {'seq': 3, 'stream_id': 'task/bb'},
                ],
            ),
            ('task/aa', [{'seq': 2, 'stream_id': 'task/aa'}]),
        ]
        t.assertEqual([*ret.items()], in_order)

    @patch.object(Journal, 'streams', new_callable=PropertyMock)
    def test_task_ids(t, streams: PropertyMock) -> None:
        streams.return_value = {'task/bb': [], 'task/aa': []}
        ret = t.journal.task_ids
        t.assertEqual(ret, {'aa', 'bb'})

    @patch.object(Journal, 'extend', autospec=True)
    def test_append(t, extend: MagicMock) -> None:
        extend.return_value = [sentinel.record]
        event = Event('TaskUpdated', 'task/aa', {'delta': {}})

        with t.subTest('default parameters'):
            ret = t.journal.append(
                *event[:3],
                actor='agent',
                source_file='a-list.md',
                # Defaults: front_end=None, occurred_at=None,
            )

            t.assertIs(ret, sentinel.record)
            extend.assert_called_once_with(
                t.journal,
                [event],
                actor='agent',
                source_file='a-list.md',
                front_end=None,
                occurred_at=None,
            )

        with t.subTest('a given front end and time go with the event'):
            extend.reset_mock()

            t.journal.append(
                *event[:3],
                actor='agent',
                source_file='a-list.md',
                front_end='tui',
                occurred_at='2026-08-05T18:00:00+00:00',
            )

            extend.assert_called_once_with(
                t.journal,
                [event],
                actor='agent',
                source_file='a-list.md',
                front_end='tui',
                occurred_at='2026-08-05T18:00:00+00:00',
            )

    @patch.object(Journal, '_write_records', autospec=True)
    @patch.object(Journal, '_take', autospec=True)
    @patch.object(Journal, 'next_event', autospec=True)
    @patch.object(Journal, '_forget', autospec=True)
    def test_extended(
        t,
        forget: MagicMock,
        next_event: MagicMock,
        take: MagicMock,
        write_records: MagicMock,
    ) -> None:
        # Each step goes on one record, in order.
        steps = Mock(spec=['forget', 'next_event', 'take', 'write_records'])
        steps.attach_mock(forget.mock, 'forget')
        steps.attach_mock(next_event.mock, 'next_event')
        steps.attach_mock(take.mock, 'take')
        steps.attach_mock(write_records.mock, 'write_records')
        records = [sentinel.stamp, sentinel.added]
        next_event.side_effect = records
        events = [
            Event('TaskUpdated', 'task/aa', {'delta': {}}),
            Event('TaskAdded', 'task/bb', {'snapshot': {}}, 'b-list.md'),
        ]
        # An event can name a list file of its own.
        (*stamp, _), (*added, _) = events

        with t.subTest('default parameters'):
            with t.journal.extended(
                events,
                actor='agent',
                source_file='a-list.md',
                # Defaults: front_end=None, occurred_at=None,
            ) as ret:
                before_block = [*steps.mock_calls]

            shared = {
                'actor': 'agent',
                'source_file': 'a-list.md',
                'front_end': None,
                'occurred_at': None,
                'recorded_at': STAMP,
            }
            t.assertEqual(ret, records)
            # One write. Each record counts the ones before it.
            t.assertEqual(
                before_block,
                [
                    call.forget(t.journal),
                    call.next_event(t.journal, *stamp, **shared),
                    call.take(t.journal, sentinel.stamp),
                    call.next_event(
                        t.journal,
                        *added,
                        **shared | {'source_file': 'b-list.md'},
                    ),
                    call.take(t.journal, sentinel.added),
                    call.write_records(t.journal, t.handle, records),
                    call.forget(t.journal),
                ],
            )

        with t.subTest('the journal directory is made before the write'):
            t.file.parent.mkdir.assert_called_once_with(
                parents=True,
                exist_ok=True,
            )

        with t.subTest('an error takes the append back'):
            t.append_to.assert_called_once_with(t.file)

        with t.subTest('the clock is read once'):
            t.datetime.now.assert_called_once_with(UTC)

        with t.subTest('the change time is given, the record time is now'):
            next_event.reset_mock()
            next_event.side_effect = [sentinel.stamp]
            given = {
                'front_end': 'tui',
                'occurred_at': '2026-08-05T18:00:00+00:00',
            }

            with t.journal.extended(
                events[:1], actor='agent', source_file='a-list.md', **given
            ):
                pass

            next_event.assert_called_once_with(
                t.journal, *stamp, **shared | given
            )

        with t.subTest('a failed write drops the read, and runs no block'):
            steps.reset_mock()
            next_event.side_effect = [sentinel.stamp]
            failure = OSError(28, 'No space left on device')
            write_records.side_effect = failure

            with (
                t.assertRaises(OSError) as caught,
                t.journal.extended(
                    events[:1], actor='agent', source_file='a-list.md'
                ),
            ):
                t.fail('the block runs')

            t.assertIs(caught.exception, failure)
            t.assertEqual(steps.mock_calls[-1], call.forget(t.journal))

    @patch.object(Journal, 'extended', autospec=True)
    def test_extend(t, extended: MagicMock) -> None:
        extended.return_value.__enter__.return_value = [sentinel.record]
        source = {'actor': 'agent', 'source_file': 'a-list.md'}

        with t.subTest('default parameters'):
            ret = t.journal.extend(
                [sentinel.event],
                **source,
                # Defaults: front_end=None, occurred_at=None,
            )

            t.assertEqual(ret, [sentinel.record])
            extended.assert_called_once_with(
                t.journal,
                [sentinel.event],
                **source,
                front_end=None,
                occurred_at=None,
            )

        with t.subTest('a given front end and time go with the events'):
            extended.reset_mock()
            given = {'front_end': 'tui', 'occurred_at': STAMP}

            t.journal.extend([sentinel.event], **source, **given)

            extended.assert_called_once_with(
                t.journal, [sentinel.event], **source, **given
            )

    def test__forget(t) -> None:
        with t.subTest('a journal that is not read yet stays so'):
            t.journal._forget()
            t.assertEqual(vars(t.journal).keys(), {'source_dir'})

        with t.subTest('the text and what was parsed from it go'):
            t.journal.text = 'a line\n'
            t.journal._records = [(1, EVENT)]
            t.journal.events = [EVENT]

            t.journal._forget()

            t.assertNotIn('text', t.journal.__dict__)
            t.assertNotIn('_records', t.journal.__dict__)
            t.assertNotIn('events', t.journal.__dict__)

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

        with t.subTest('a given front end stands in the metadata'):
            ret = t.journal.next_event(
                'TaskUpdated',
                'task/aa',
                {},
                actor='a-writer',
                source_file='a-list.md',
                front_end='tui',
                occurred_at=None,
                recorded_at=STAMP,
            )

            t.assertEqual(
                ret['metadata'],
                {
                    'actor': 'a-writer',
                    'front_end': 'tui',
                    'source_file': 'a-list.md',
                },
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

    @patch(f'{SRC}.samestat', autospec=True)
    @patch(f'{SRC}.fstat', autospec=True)
    def test__write_records(t, fstat: MagicMock, samestat: MagicMock) -> None:
        t.journal.text = '{"seq": 1}'

        t.journal._write_records(t.handle, [{'seq': 2}, {'seq': 3}])

        with t.subTest('one write holds each record on a line of its own'):
            t.write_all.assert_called_once_with(
                t.handle, '\n{"seq": 2}\n{"seq": 3}\n'
            )

        with t.subTest('and synced to the disk it claims to be on'):
            t.fsync.assert_called_once_with(t.handle.fileno.return_value)

        with t.subTest('the file at the path is the file it wrote'):
            fstat.assert_called_once_with(t.handle.fileno.return_value)
            samestat.assert_called_once_with(
                fstat.return_value, t.file.stat.return_value
            )

        with t.subTest('another file at the path: an error names the path'):
            samestat.return_value = False

            with t.assertRaises(OSError) as caught:
                t.journal._write_records(t.handle, [{'seq': 2}])

            t.assertEqual(
                str(caught.exception),
                # The number and its text differ by operating system.
                f'[Errno {ESTALE}] {strerror(ESTALE)}: {str(t.file)!r}',
            )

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
