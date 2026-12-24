"""Contract tests for the event journal, against a real file.

The journal is written and read back from a temporary directory. This
layer asserts state; interaction checks stay in the isolation tests
beside the code.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import (
    SCHEMA_VERSION,
    Event,
    Journal,
)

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

            t.assertEqual(held, events)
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

            t.assertEqual(len(recorded), 1)
            t.assertEqual(changed, sorted(set(changed)))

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


# The envelope that each old record shares. A shape below replaces a part.
ENVELOPE = {
    'seq': 1,
    'event_id': 'ffff-1',
    'stream_id': 'task/aa11aa',
    'stream_seq': 1,
    'type': 'TaskUpdated',
    'schema_version': 1,
    'occurred_at': '2026-08-05T17:30:00.123456+00:00',
    'recorded_at': '2026-08-05T17:30:00.123456+00:00',
    'metadata': {'actor': 'agent', 'source_file': 'a-list.md'},
    'payload': {},
}
# The task that each snapshot below records.
SNAPSHOT = {
    'title': 'A task',
    'done': False,
    'fields': {'P': '3'},
    'list': 'a-list',
}
CLOSE = {'delta': {'done': [False, True]}, 'snapshot': SNAPSHOT}
# What each shape holds that the envelope and a record of today do not.
OLD_SHAPES: dict[str, dict[str, Any]] = {
    'the retired hash keys': {'prev_hash': None, 'hash': None},
    'an instant with no fraction': {
        'occurred_at': '2026-08-05T17:30:01+00:00',
        'recorded_at': '2026-08-05T17:30:01+00:00',
    },
    'an add of the backfill, with no id': {
        'type': 'TaskAdded',
        'occurred_at': '2026-08-05T17:30:02.000001+00:00',
        'payload': {
            'delta': {'ADDED': [None, '2026-08-05']},
            'snapshot': SNAPSHOT,
            'backfilled': True,
        },
    },
    'an id in place of an empty one': {
        'occurred_at': '2026-08-05T17:30:03.000001+00:00',
        'payload': {'delta': {'ID': ['', 'aa11aa']}, 'snapshot': SNAPSHOT},
    },
    'a close with no day and no ancestry': {
        'type': 'TaskCompleted',
        'occurred_at': '2026-08-05T17:30:04.000001+00:00',
        'payload': CLOSE,
    },
    'a close that reschedules, with done true': {
        'type': 'TaskCompleted',
        'occurred_at': '2026-08-05T17:30:05.000001+00:00',
        'payload': {
            'delta': {
                'done': [False, True],
                'DUE': ['2026-08-05', '2026-08-12'],
            },
            'snapshot': SNAPSHOT,
            'ancestry': 'A task',
        },
    },
    'a scratch': {
        'type': 'TaskScratched',
        'occurred_at': '2026-08-05T17:30:06.000001+00:00',
        'payload': {
            'delta': {'removed': [False, True]},
            'snapshot': SNAPSHOT,
            'ancestry': 'A task',
        },
    },
    'the close of a child on the stream of its parent': {
        'type': 'TaskCompleted',
        'occurred_at': '2026-08-05T17:30:07.000001+00:00',
        'payload': CLOSE
        | {'ancestry': 'A parent > A task', 'checklist_item': True},
    },
    'a note with no delta': {
        'type': 'TaskAnnotated',
        'occurred_at': '2026-08-05T17:30:08.000001+00:00',
        'payload': {'snapshot': SNAPSHOT, 'attrs': {'note': 'A note'}},
    },
    'a snapshot with no list': {
        'occurred_at': '2026-08-05T17:30:09.000001+00:00',
        'payload': {
            'delta': {'P': ['3', '4']},
            'snapshot': {'title': 'A task', 'done': False, 'fields': {}},
        },
    },
    'a closed parent that holds a child with no id': {
        'type': 'TaskCompleted',
        'occurred_at': '2026-08-05T17:30:10.000001+00:00',
        'payload': {
            'delta': {'done': [False, True]},
            'snapshot': SNAPSHOT
            | {'children': [{'title': 'A child', 'done': True, 'fields': {}}]},
            'ancestry': 'A task',
        },
    },
    'a bump, with its field': {
        'type': 'TaskBumped',
        'occurred_at': '2026-08-05T17:30:11.000001+00:00',
        'payload': {
            'delta': {'P': [3, 4], 'BUMPED': ['2026-08-01', '2026-08-05']},
            'snapshot': SNAPSHOT
            | {'fields': {'P': '3', 'BUMPED': '2026-08-01'}},
        },
    },
}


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


def write_journal(source: Path, records: list[dict[str, Any]]) -> None:
    """Write the journal of `source` as one JSON line for each record."""
    path = source / '.journal' / 'log.jsonl'
    path.parent.mkdir(exist_ok=True)
    path.write_text(''.join(json.dumps(record) + '\n' for record in records))
