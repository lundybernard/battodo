"""Contract tests for the history read, against a real journal.

The journal is written and read back from a temporary directory. This
layer asserts state; interaction checks stay in the isolation tests
beside the code.
"""

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import Mock

from battodo.history import (
    HistoryEntry,
    StreamSelection,
    TaskHistory,
    TaskStream,
)
from battodo.journal import Journal
from battodo.present import HistoryJsonView, HistoryView
from tests.environment import TZ
from tests.histories import history_of, history_source

NOW = datetime(2026, 10, 5, 10, 30, tzinfo=TZ)

# The history of task/tr01ab, as each form lays it out.
RENAMED_TEXT = """A task renamed, one of three [ID:tr01ab]
  2026-10-01  TaskAnnotated
    note=A later note
  2026-09-30  TaskCompleted
    a_number=4.50
    note=A close note
  2026-09-02  TaskUpdated
    note=Renamed"""
RENAMED_DATA = {
    'id': 'tr01ab',
    'title': 'A task renamed, one of three',
    'entries': [
        {
            'kind': 'TaskAnnotated',
            'day': '2026-10-01',
            'attrs': {'note': 'A later note'},
        },
        {
            'kind': 'TaskCompleted',
            'day': '2026-09-30',
            'attrs': {'a_number': '4.50', 'note': 'A close note'},
        },
        {
            'kind': 'TaskUpdated',
            'day': '2026-09-02',
            'attrs': {'note': 'Renamed'},
        },
    ],
}


class TaskHistoryTests(TestCase):
    """Contract tests for battodo.history.TaskHistory."""

    maxDiff = None

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_from_config(t) -> None:
        conf = Mock(spec=['view', 'source_dir'], source_dir=str(t.dir))
        conf.view = Mock(spec=[])

        ret = TaskHistory.from_config(conf, NOW, selector='renamed')

        t.assertEqual(ret.task_id, 'tr01ab')
        t.assertEqual(ret._zone, TZ)

    def test_task_id(t) -> None:
        cases = {
            'an id names its stream, over the titles that quote it': (
                'tr01ab',
                'tr01ab',
            ),
            'part of the current title, in any case': ('RENAMED', 'tr01ab'),
            'a title from the last title delta': ('delta one', 'do01ab'),
            'a stream with no event of its own, by id': ('no01ab', 'no01ab'),
        }
        for name, (selector, expected) in cases.items():
            with t.subTest(name):
                ret = history_of(t.dir, selector).task_id
                t.assertEqual(ret, expected)

    def test_title(t) -> None:
        cases = {
            'the snapshot title of the last event of its own': (
                'tr01ab',
                'A task renamed, one of three',
            ),
            'with its title delta applied': ('do01ab', 'A delta one of three'),
            'none where no event of its own records one': ('no01ab', None),
        }
        for name, (selector, expected) in cases.items():
            with t.subTest(name):
                ret = history_of(t.dir, selector).title
                t.assertEqual(ret, expected)

    def test_entries(t) -> None:
        cases = {
            'newest first, the later event first in a tie': (
                'tr01ab',
                [
                    (
                        'TaskAnnotated',
                        date(2026, 10, 1),
                        {'note': 'A later note'},
                    ),
                    (
                        'TaskCompleted',
                        date(2026, 9, 30),
                        {'a_number': '4.50', 'note': 'A close note'},
                    ),
                    (
                        'TaskUpdated',
                        date(2026, 9, 2),
                        {'note': 'Renamed'},
                    ),
                ],
            ),
            'a completion with no recorded day, on its local day': (
                'do01ab',
                [('TaskCompleted', date(2026, 7, 31), {})],
            ),
            'a stream with no entries': ('ao01ab', []),
            'a scratch with no attributes': (
                'pt01ab',
                [('TaskScratched', date(2026, 8, 7), {})],
            ),
            'a reopen, beside its completion; a plain update is no entry': (
                'rt01ab',
                [
                    ('TaskUpdated', date(2026, 8, 9), {}),
                    ('TaskCompleted', date(2026, 8, 8), {}),
                ],
            ),
            'a completion that reschedules the task': (
                'rr01ab',
                [('TaskCompleted', date(2026, 8, 11), {})],
            ),
            'a change recorded late, below the later day': (
                'lc01ab',
                [
                    (
                        'TaskUpdated',
                        date(2026, 8, 15),
                        {'recorded': 'on its day'},
                    ),
                    (
                        'TaskUpdated',
                        date(2026, 8, 13),
                        {'recorded': 'late'},
                    ),
                ],
            ),
            'an old record of a close, on its `completed_on`': (
                'ob01ab',
                [('TaskCompleted', date(2026, 8, 16), {})],
            ),
        }
        for name, (selector, expected) in cases.items():
            with t.subTest(name):
                ret = history_of(t.dir, selector).entries
                t.assertEqual([described(entry) for entry in ret], expected)

    def test_every_entry(t) -> None:
        cases: dict[str, tuple[str, list[Any]]] = {
            'an add': ('ao01ab', [('TaskAdded', date(2026, 8, 3), {})]),
            'a plain update beside a reopen': (
                'rt01ab',
                [
                    ('TaskUpdated', date(2026, 8, 10), {}),
                    ('TaskUpdated', date(2026, 8, 9), {}),
                    ('TaskCompleted', date(2026, 8, 8), {}),
                ],
            ),
            'without the close of a child that the stream holds': (
                'no01ab',
                [],
            ),
        }
        for name, (selector, expected) in cases.items():
            with t.subTest(name):
                ret = history_of(t.dir, selector).every_entry
                t.assertEqual([described(entry) for entry in ret], expected)


class StreamSelectionTests(TestCase):
    """Contract tests for battodo.history.StreamSelection."""

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_stream(t) -> None:
        cases = {
            'an id names its stream, over the titles that quote it': (
                'tr01ab',
                'tr01ab',
            ),
            'part of the current title, in any case': ('DELTA ONE', 'do01ab'),
            'a stream with no event of its own, by id': ('no01ab', 'no01ab'),
        }
        for name, (selector, expected) in cases.items():
            with t.subTest(name):
                ret = selection_of(t.dir, selector).stream
                t.assertEqual(ret.task_id, expected)


class TaskStreamTests(TestCase):
    """Contract tests for battodo.history.TaskStream."""

    def setUp(t) -> None:
        streams = Journal(history_source(t)).streams
        t.renamed = TaskStream('task/tr01ab', streams['task/tr01ab'], TZ)
        t.no_own_event = TaskStream('task/no01ab', streams['task/no01ab'], TZ)
        t.scratched = TaskStream('task/pt01ab', streams['task/pt01ab'], TZ)
        t.subtask = TaskStream('task/su01ab', streams['task/su01ab'], TZ)
        t.recurring = TaskStream('task/rr01ab', streams['task/rr01ab'], TZ)
        t.changed = TaskStream('task/ct01ab', streams['task/ct01ab'], TZ)
        t.no_delta = TaskStream('task/cd01ab', streams['task/cd01ab'], TZ)
        t.added = TaskStream('task/as01ab', streams['task/as01ab'], TZ)

    def test_task_id(t) -> None:
        ret = t.renamed.task_id
        t.assertEqual(ret, 'tr01ab')

    def test_title(t) -> None:
        with t.subTest('the title of the last event of its own'):
            ret = t.renamed.title
            t.assertEqual(ret, 'A task renamed, one of three')

        with t.subTest('none without an event of its own'):
            ret = t.no_own_event.title
            t.assertIsNone(ret)

    def test_day(t) -> None:
        ret = t.renamed.day
        # The note of 2026-10-02 05:30 UTC, on its local day.
        t.assertEqual(ret, date(2026, 10, 1))

    def test_seq(t) -> None:
        ret = t.renamed.seq
        t.assertEqual(ret, 6)

    def test_closed(t) -> None:
        cases = {
            'a note after the completion: closed': (t.renamed, True),
            'a scratch closes the task': (t.scratched, True),
            'and so does a completion': (t.subtask, True),
            'a completion that reschedules: open': (t.recurring, False),
            'a completion that records no delta': (t.no_delta, True),
            'no event of its own: open': (t.no_own_event, False),
        }
        for name, (stream, expected) in cases.items():
            with t.subTest(name):
                ret = stream.closed
                t.assertIs(ret, expected)

    def test_snapshot(t) -> None:
        with t.subTest('the snapshot of the close'):
            ret = t.scratched.snapshot
            t.assertEqual(
                ret, {'title': 'A scratched parent task', 'list': 'chores'}
            )

        with t.subTest('none without an event of its own'):
            ret = t.no_own_event.snapshot
            t.assertIsNone(ret)

    def test_list_name(t) -> None:
        ret = t.scratched.list_name
        t.assertEqual(ret, 'chores')

    def test_nested(t) -> None:
        with t.subTest('a subtask'):
            ret = t.subtask.nested
            t.assertTrue(ret)

        with t.subTest('a top-level task'):
            ret = t.scratched.nested
            t.assertFalse(ret)

        with t.subTest('a top-level task that the event renames'):
            ret = t.changed.nested
            t.assertFalse(ret)

        with t.subTest('no ancestry recorded'):
            ret = t.no_delta.nested
            t.assertFalse(ret)

        with t.subTest('the add of a subtask, which records no ancestry'):
            ret = t.added.nested
            t.assertFalse(ret)

        with t.subTest('no event of its own'):
            ret = t.no_own_event.nested
            t.assertFalse(ret)

    def test_parent_id(t) -> None:
        with t.subTest('the parent its add names'):
            ret = t.subtask.parent_id
            t.assertEqual(ret, 'pt01ab')

        with t.subTest('none for a top-level task'):
            ret = t.scratched.parent_id
            t.assertIsNone(ret)

    def test_parent_path(t) -> None:
        ret = t.subtask.parent_path
        t.assertEqual(ret, 'A scratched parent task')

    def test_own_events(t) -> None:
        ret = t.renamed.own_events
        # Without the close of a child that an old journal keeps on the
        # stream.
        t.assertEqual(
            [event.kind for event in ret],
            ['TaskAdded', 'TaskUpdated', 'TaskCompleted', 'TaskAnnotated'],
        )


class HistoryEntryTests(TestCase):
    """Contract tests for battodo.history.HistoryEntry."""

    def setUp(t) -> None:
        source = history_source(t)
        t.reopened, t.completed = history_of(source, 'rt01ab').entries
        (t.rescheduled,) = history_of(source, 'rr01ab').entries

    def test_closes(t) -> None:
        for name, entry, expected in (
            ('a completion', t.completed, True),
            ('a reopen', t.reopened, False),
            ('a completion that reschedules', t.rescheduled, False),
        ):
            with t.subTest(name):
                ret = entry.closes
                t.assertIs(ret, expected)

    def test_changes(t) -> None:
        for name, entry, expected in (
            ('a completion', t.completed, {}),
            ('a reopen', t.reopened, {'DUE': (None, '2026-09-08')}),
            (
                'a completion that reschedules',
                t.rescheduled,
                {'DUE': ('2026-08-11', '2026-08-18')},
            ),
        ):
            with t.subTest(name):
                ret = entry.changes
                t.assertEqual(ret, expected)


class HistoryViewTests(TestCase):
    """Contract tests for battodo.present.HistoryView.text."""

    maxDiff = None

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_text(t) -> None:
        ret = HistoryView(history_of(t.dir, 'tr01ab')).text
        t.assertEqual(ret, RENAMED_TEXT)


class HistoryJsonViewTests(TestCase):
    """Contract tests for battodo.present.HistoryJsonView.json."""

    maxDiff = None

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_json(t) -> None:
        ret = HistoryJsonView(history_of(t.dir, 'tr01ab')).json
        t.assertEqual(ret, json.dumps(RENAMED_DATA, indent=2))


def selection_of(source: Path, selector: str) -> StreamSelection:
    """The selection `selector` makes of every stream in `source`."""
    streams = TaskStream.from_journal(Journal(source), TZ)
    return StreamSelection(streams, selector)


def described(entry: HistoryEntry) -> tuple[str, date, dict[str, Any]]:
    """The kind, the day and the attributes."""
    return (entry.kind, entry.day, entry.attrs)
