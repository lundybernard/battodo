"""Contract tests for the event journal, against a real file.

The journal is written and read back from a temporary directory. This
layer asserts state; interaction checks stay in the isolation tests
beside the code.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import (
    SCHEMA_VERSION,
    Event,
    Journal,
)
from tests.journals import ENVELOPE, OLD_SHAPES, write_journal

SRC = 'battodo.journal'


class JournalTests(TestCase):
    """Contract tests for battodo.journal.Journal."""

    def setUp(t) -> None:
        t.tmp = TemporaryDirectory()
        t.addCleanup(t.tmp.cleanup)
        t.dir = Path(t.tmp.name)
        t.journal = Journal(t.dir)

    def append(t, **kwargs):
        params = {
            'event_type': 'TaskUpdated',
            'stream_id': 'task/abc123',
            'payload': {'delta': {'P': [1, 2]}},
            'actor': 'agent',
            'source_file': 'a-list.md',
        }
        params.update(kwargs)
        return t.journal.append(**params)

    def test_path(t) -> None:
        with t.subTest('the log sits in the journal directory'):
            ret = t.journal.path
            t.assertEqual(ret, t.dir / '.journal' / 'log.jsonl')

        with t.subTest('a ~ in the source expands to the home directory'):
            ret = Journal(Path('~/a-source-dir')).path
            t.assertEqual(
                ret,
                Path.home() / 'a-source-dir' / '.journal' / 'log.jsonl',
            )

    def test_append(t) -> None:
        with t.subTest('creates the journal directory and file'):
            event = t.append()
            t.assertTrue(t.journal.path.exists())

        with t.subTest('envelope shape'):
            t.assertEqual(event['seq'], 1)
            t.assertEqual(event['stream_id'], 'task/abc123')
            t.assertEqual(event['stream_seq'], 1)
            t.assertEqual(event['type'], 'TaskUpdated')
            t.assertEqual(event['schema_version'], SCHEMA_VERSION)
            t.assertEqual(
                event['metadata'],
                {'actor': 'agent', 'source_file': 'a-list.md'},
            )
            t.assertEqual(event['payload'], {'delta': {'P': [1, 2]}})

        with t.subTest('timestamps are UTC and ISO-8601'):
            t.assertTrue(event['recorded_at'].endswith('+00:00'))
            t.assertEqual(event['occurred_at'], event['recorded_at'])

        with t.subTest('explicit later occurred_at is preserved'):
            other = t.append(occurred_at='2100-01-01T00:00:00+00:00')
            t.assertEqual(other['occurred_at'], '2100-01-01T00:00:00+00:00')
            t.assertNotEqual(other['recorded_at'], other['occurred_at'])

        with t.subTest('one json object per line'):
            lines = t.journal.path.read_text().splitlines()
            t.assertEqual(len(lines), 2)
            t.assertEqual(json.loads(lines[0])['seq'], 1)

        with t.subTest('seq follows line number'):
            third = t.append()
            t.assertEqual(third['seq'], 3)

        with t.subTest('stream_seq counts within one stream'):
            other = t.append(stream_id='task/other')
            same = t.append()

            t.assertEqual(other['stream_seq'], 1)
            t.assertEqual(same['stream_seq'], 4)

        with t.subTest('a source directory that does not exist yet'):
            # More than one level can be missing, so the journal digs
            # the whole way down rather than only the last directory.
            nested = Journal(t.dir / 'new' / 'nested')

            written = nested.append(
                event_type='TaskAdded',
                stream_id='task/abc123',
                payload={},
                actor='agent',
                source_file='a-list.md',
            )

            t.assertEqual(nested.events, [written])

        with t.subTest('a last line with no line end keeps its own line'):
            unended = Journal(t.dir / 'unended')
            unended.path.parent.mkdir(parents=True)
            unended.path.write_text(json.dumps(ENVELOPE))

            written = unended.append(
                event_type='TaskAdded',
                stream_id='task/abc123',
                payload={},
                actor='agent',
                source_file='a-list.md',
            )

            t.assertEqual(
                unended.path.read_text(),
                f'{json.dumps(ENVELOPE)}\n{json.dumps(written)}\n',
            )

        with (
            t.subTest('the event id comes from the uuid source'),
            patch(f'{SRC}.uuid4', autospec=True, return_value='fixed-uuid'),
        ):
            # A journal of its own: the counters above are absolute, so
            # a sixth event on the shared one would move them.
            identified = Journal(t.dir / 'ids').append(
                event_type='TaskAdded',
                stream_id='task/abc123',
                payload={},
                actor='agent',
                source_file='a-list.md',
            )

            t.assertEqual(identified['event_id'], 'fixed-uuid')

    def test_extend(t) -> None:
        events = [
            Event('TaskUpdated', 'task/aa', {'delta': {}}),
            Event('TaskAdded', 'task/bb', {'snapshot': {}}),
            Event('TaskUpdated', 'task/aa', {'delta': {'P': [1, 2]}}),
        ]
        # A record, then the start of one that a crash cut.
        t.journal.path.parent.mkdir()
        t.journal.path.write_text(f'{json.dumps(ENVELOPE)}\n{{"seq": 2')

        ret = t.journal.extend(events, actor='agent', source_file='a-list.md')

        with t.subTest('each event is a line of its own, after a cut line'):
            lines = ''.join(f'{json.dumps(record)}\n' for record in ret)
            t.assertEqual(
                t.journal.path.read_text(),
                f'{json.dumps(ENVELOPE)}\n{{"seq": 2\n{lines}',
            )

        with t.subTest('each record holds its event and the metadata'):
            held = [
                (record['type'], record['stream_id'], record['payload'])
                for record in ret
            ]

            t.assertEqual(held, [event[:3] for event in events])
            t.assertEqual(
                [record['metadata'] for record in ret],
                [{'actor': 'agent', 'source_file': 'a-list.md'}] * 3,
            )

        with t.subTest('each record counts the ones before it'):
            t.assertEqual([record['seq'] for record in ret], [3, 4, 5])
            t.assertEqual([record['stream_seq'] for record in ret], [1, 1, 2])

        with t.subTest('one record time, and rising change times'):
            changed = [record['occurred_at'] for record in ret]
            recorded = {record['recorded_at'] for record in ret}
            rising = sorted(set(changed))

            t.assertEqual(len(recorded), 1)
            t.assertEqual(changed, rising)

    def test_text(t) -> None:
        with t.subTest('a journal that is not there is empty text'):
            ret = t.journal.text
            t.assertEqual(ret, '')

        with t.subTest('otherwise the file, byte for byte'):
            t.append()
            ret = t.journal.text
            t.assertEqual(ret, t.journal.path.read_text())

    def test_events(t) -> None:
        with t.subTest('a journal that is not there holds no events'):
            ret = t.journal.events
            t.assertEqual(ret, [])

        with t.subTest('appended events come back in order'):
            t.append()
            t.append(event_type='TaskCompleted')

            ret = t.journal.events

            t.assertEqual(
                [event['type'] for event in ret],
                ['TaskUpdated', 'TaskCompleted'],
            )

        with t.subTest('a blank line is not an event'):
            with t.journal.path.open('a') as handle:
                handle.write('\n')
            journal = Journal(t.dir)

            ret = journal.events
            unreadable = journal.unreadable

            t.assertEqual(len(ret), 2)
            t.assertEqual(unreadable, '')

        with t.subTest('a write from elsewhere does not reach a read object'):
            Journal(t.dir).append(
                event_type='TaskAdded',
                stream_id='task/abc123',
                payload={},
                actor='agent',
                source_file='a-list.md',
            )

            ret = t.journal.events

            t.assertEqual(len(ret), 2)

    def test_streams(t) -> None:
        t.append(stream_id='task/bb')
        t.append(stream_id='task/aa', event_type='TaskAdded')
        t.append(stream_id='task/bb', event_type='TaskCompleted')

        ret = Journal(t.dir).streams

        # In the order of its first event, each in journal order.
        t.assertEqual(
            {
                stream_id: [event['type'] for event in events]
                for stream_id, events in ret.items()
            },
            {
                'task/bb': ['TaskUpdated', 'TaskCompleted'],
                'task/aa': ['TaskAdded'],
            },
        )
        t.assertEqual(list(ret), ['task/bb', 'task/aa'])


class OldRecordTests(TestCase):
    """Contract tests for battodo.journal.Journal.events, on old records.

    A journal can hold each shape that an earlier btodo wrote.
    """

    maxDiff = None

    def test_events(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        source = Path(tmp.name)
        cases = {
            f'{name}: reads as written': [ENVELOPE | shape]
            for name, shape in OLD_SHAPES.items()
        }
        cases['the records of each shape keep their order'] = [
            ENVELOPE | shape for shape in OLD_SHAPES.values()
        ]
        # One command writes several records in one millisecond. Each id
        # sorts against the order of the lines.
        cases['the records of one millisecond keep their order'] = [
            ENVELOPE | {'event_id': event_id, 'occurred_at': instant}
            for event_id, instant in (
                ('ffff-3', '2026-08-05T17:30:00+00:00'),
                ('ffff-2', '2026-08-05T17:30:00.000400+00:00'),
                ('ffff-1', '2026-08-05T17:30:00.000900+00:00'),
            )
        ]
        for name, records in cases.items():
            with t.subTest(name):
                write_journal(source, records)

                ret = Journal(source).events

                t.assertEqual(ret, records)
