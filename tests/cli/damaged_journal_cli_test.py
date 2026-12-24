"""Round-trip tests for a command on a journal with a damaged line.

A crash or a file sync can leave the last line of the journal cut, or
without its line end.
"""

from datetime import datetime
from json import dumps
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
SOURCE_VAR = 'BATTODO_VIEW_SOURCE_DIR'
A_LIST = '# Chores\n\n## Open\n\n- [ ] Water the plants [ID:aa11aa]\n'
# One whole record, without its line end.
RECORD = (
    '{"seq": 1, "event_id": "ffff-1", "stream_id": "task/aa11aa",'
    ' "stream_seq": 1, "type": "TaskAnnotated", "schema_version": 1,'
    ' "occurred_at": "2026-08-04T17:30:00+00:00",'
    ' "recorded_at": "2026-08-04T17:30:00+00:00",'
    ' "metadata": {"actor": "agent", "source_file": "chores.md"},'
    ' "payload": {"snapshot": {"title": "Water the plants"},'
    ' "attrs": {"note": "Dry"}}}'
)
# The line and the record of the task that a test adds.
ADDED_LINE = '- [ ] Sweep [ADDED:2026-08-05] [ID:bb22bb]'
ADDED_RECORD = {
    'seq': 2,
    'event_id': 'ffff-2',
    'stream_id': 'task/bb22bb',
    'stream_seq': 1,
    'type': 'TaskAdded',
    'schema_version': 1,
    'occurred_at': '2026-08-05T17:30:00+00:00',
    'recorded_at': '2026-08-05T17:30:00+00:00',
    'metadata': {'actor': 'agent', 'source_file': 'chores.md'},
    'payload': {
        'delta': {'ADDED': [None, '2026-08-05'], 'ID': [None, 'bb22bb']},
        'snapshot': {
            'title': 'Sweep',
            'done': False,
            'fields': {'ADDED': '2026-08-05', 'ID': 'bb22bb'},
            'list': 'chores',
        },
    },
}


class DamagedJournalTests(TestCase):
    """Round-trip tests for a command on a journal with a damaged line."""

    maxDiff = None

    def setUp(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        t.source = Path(tmp.name)
        t.list = t.source / 'chores.md'
        t.list.write_text(A_LIST)
        t.log = t.source / '.journal' / 'log.jsonl'
        t.log.parent.mkdir()
        t.env = {SOURCE_VAR: str(t.source)}

        patcher = patch(CLOCK, autospec=True)
        patcher.start().now.return_value = FROZEN
        t.addCleanup(patcher.stop)
        fixed = {
            'battodo.journal._utc_now': '2026-08-05T17:30:00+00:00',
            'battodo.journal.uuid4': 'ffff-2',
            'battodo.lists.new_task_id': 'bb22bb',
        }
        for target, value in fixed.items():
            patcher = patch(target, autospec=True, return_value=value)
            patcher.start()
            t.addCleanup(patcher.stop)

    def test_missing_line_end(t) -> None:
        t.log.write_text(RECORD)

        out, err, code = run_cli(['add', 'chores', 'Sweep'], t.env)

        t.assertEqual(out, f'{ADDED_LINE}\n{t.list}\n')
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        t.assertEqual(t.list.read_text(), f'{A_LIST}{ADDED_LINE}\n')
        t.assertEqual(t.log.read_text(), f'{RECORD}\n{dumps(ADDED_RECORD)}\n')
