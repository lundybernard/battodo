"""Round-trip tests for a command on a journal with a damaged line.

A crash or a file sync can leave the last line of the journal cut, or
without its line end.
"""

from collections.abc import Callable
from datetime import datetime
from json import dumps, loads
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import file_texts, source_dir

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
A_LIST = '# Chores\n\n## Open\n\n- [ ] A recorded task [ID:aa11aa]\n'
# One whole record, without its line end.
RECORD = (
    '{"seq": 1, "event_id": "ffff-1", "stream_id": "task/aa11aa",'
    ' "stream_seq": 1, "type": "TaskAnnotated", "schema_version": 1,'
    ' "occurred_at": "2026-08-04T17:30:00+00:00",'
    ' "recorded_at": "2026-08-04T17:30:00+00:00",'
    ' "metadata": {"actor": "agent", "source_file": "chores.md"},'
    ' "payload": {"snapshot": {"title": "A recorded task"},'
    ' "attrs": {"note": "An old note"}}}'
)
CLOSE = (
    '{"seq": 3, "event_id": "ffff-3", "stream_id": "task/cc33cc",'
    ' "stream_seq": 1, "type": "TaskCompleted", "schema_version": 1,'
    ' "occurred_at": "2026-08-04T18:30:00+00:00",'
    ' "recorded_at": "2026-08-04T18:30:00+00:00",'
    ' "metadata": {"actor": "agent", "source_file": "chores.md"},'
    ' "payload": {"delta": {"done": [false, true]},'
    ' "snapshot": {"title": "A closed task", "done": false, "fields": {},'
    ' "list": "chores"}, "ancestry": "A closed task",'
    ' "completed_on": "2026-08-04"}}'
)
CUT_LINE = RECORD[:60]
# What a command prints on stderr when line 2 of the journal is cut.
WARNING = 'warning: {}: skipped each unreadable line: 2\n'
# The line and the record of the task that a test adds.
ADDED_LINE = '- [ ] A new task [ADDED:2026-08-05] [ID:bb22bb]'
ADDED_RECORD = {
    'seq': 2,
    'event_id': 'ffff-2',
    'stream_id': 'task/bb22bb',
    'stream_seq': 1,
    'type': 'TaskAdded',
    'schema_version': 1,
    'occurred_at': '2026-08-05T17:30:00+00:00',
    'recorded_at': '2026-08-05T17:30:00+00:00',
    'metadata': {
        'actor': 'agent',
        'front_end': 'cli',
        'source_file': 'chores.md',
    },
    'payload': {
        'delta': {'ADDED': [None, '2026-08-05'], 'ID': [None, 'bb22bb']},
        'snapshot': {
            'title': 'A new task',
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
        t.source = source_dir(t)
        t.list = t.source / 'chores.md'
        t.list.write_text(A_LIST)
        t.log = t.source / '.journal' / 'log.jsonl'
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

        out, err, code = run_cli(
            ['list', 'chores', 'add', 'A new task'], t.env
        )

        t.assertEqual(out, f'{ADDED_LINE}\n{t.list}\n')
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        t.assertEqual(t.list.read_text(), f'{A_LIST}{ADDED_LINE}\n')
        t.assertEqual(t.log.read_text(), f'{RECORD}\n{dumps(ADDED_RECORD)}\n')

    def test_cut_last_line(t) -> None:
        t.log.write_text(f'{RECORD}\n{CUT_LINE}')

        out, err, code = run_cli(
            ['list', 'chores', 'add', 'A new task'], t.env
        )

        t.assertEqual(err, WARNING.format(t.log))
        t.assertEqual(out, f'{ADDED_LINE}\n{t.list}\n')
        t.assertEqual(code, 0)
        t.assertEqual(t.list.read_text(), f'{A_LIST}{ADDED_LINE}\n')
        # The new record takes the place after the cut line, which stays.
        added = dumps(ADDED_RECORD | {'seq': 3})
        t.assertEqual(t.log.read_text(), f'{RECORD}\n{CUT_LINE}\n{added}\n')

    def test_cut_middle_line(t) -> None:
        journal = f'{RECORD}\n{CUT_LINE}\n{CLOSE}\n'
        writes = (
            ['list', 'chores', 'add', 'A new task'],
            ['task', 'aa11aa', 'update', '-p', '4'],
            ['task', 'aa11aa', 'done'],
            ['task', 'aa11aa', 'done', '--scratch'],
            ['task', 'aa11aa', 'note', 'A note'],
            ['task', 'aa11aa', 'add', 'A new subtask'],
            ['backfill'],
        )
        for args in writes:
            with t.subTest(f'{" ".join(args)}: warns, and adds one line'):
                t.list.write_text(A_LIST)
                t.log.write_text(journal)

                _, err, code = run_cli(args, t.env)

                t.assertEqual(err, WARNING.format(t.log))
                t.assertEqual(code, 0)
                *old, new, end = t.log.read_text().split('\n')
                t.assertEqual(old, [RECORD, CUT_LINE, CLOSE])
                t.assertEqual((loads(new)['seq'], end), (4, ''))

    def test_reopen(t) -> None:
        # Each case: the tasks, the writes, the damage to line 2 of the
        # journal, and the selector of the reopen.
        cases: dict[
            str, tuple[str, list[list[str]], Callable[..., str], str]
        ] = {
            'the reopen of the parent is cut': (
                (
                    '- [ ] A parent task [ID:aa11aa]\n'
                    '  - [ ] Its subtask [ID:bb22bb]\n'
                ),
                [
                    ['task', 'aa11aa', 'done'],
                    ['task', 'aa11aa', 'update', '--with-subtasks'],
                    ['task', 'bb22bb', 'done', '--scratch'],
                ],
                cut,
                'bb22bb',
            ),
            'a reopen is joined with the next close': (
                '- [ ] An old title [ID:aa11aa]\n',
                [
                    ['task', 'aa11aa', 'done'],
                    ['task', 'aa11aa', 'update', '--title', 'A new title'],
                    ['task', 'aa11aa', 'done'],
                ],
                join,
                'aa11aa',
            ),
            'the close of a task with the same title is cut': (
                (
                    '- [ ] A closed task [ID:aa11aa]\n'
                    '- [ ] A closed task [ID:bb22bb]\n'
                ),
                [['task', 'aa11aa', 'done'], ['task', 'bb22bb', 'done']],
                cut,
                'A closed task',
            ),
            'the record of another task is cut': (
                (
                    '- [ ] A closed task [ID:aa11aa]\n'
                    '- [ ] Another task [ID:bb22bb]\n'
                ),
                [
                    ['task', 'aa11aa', 'done'],
                    ['task', 'bb22bb', 'note', 'A note'],
                ],
                cut,
                'aa11aa',
            ),
        }
        for name, (tasks, writes, damage, selector) in cases.items():
            with t.subTest(f'{name}: refused, and no file changes'):
                t.log.write_text('')
                t.list.write_text(f'# Chores\n\n## Open\n\n{tasks}')
                for args in writes:
                    run_cli(args, t.env)
                records = t.log.read_text().splitlines()
                t.log.write_text(damage(*records))
                before = file_texts(t.source)

                out, err, code = run_cli(['task', selector, 'update'], t.env)

                t.assertEqual(
                    err,
                    f'{WARNING.format(t.log)}no open task matches '
                    f'{selector!r}; a reopen reads the journal, and these '
                    f'lines of {t.log} are unreadable: 2\n',
                )
                t.assertEqual((out, code), ('', 1))
                t.assertEqual(file_texts(t.source), before)

    def test_history(t) -> None:
        t.log.write_text(f'{RECORD}\n{CUT_LINE}\n{CLOSE}\n{CUT_LINE}\n')
        warning = f'warning: {t.log}: skipped each unreadable line: 2, 4\n'

        with t.subTest('text: each whole record, and the warning'):
            out, err, code = run_cli(['task', 'cc33cc', 'history'], t.env)

            t.assertEqual(err, warning)
            t.assertEqual(
                out, 'A closed task [ID:cc33cc]\n  2026-08-04  TaskCompleted\n'
            )
            t.assertEqual(code, 0)

        with t.subTest('JSON: the document alone on stdout'):
            args = ['task', 'cc33cc', 'history', '--format', 'json']

            out, err, code = run_cli(args, t.env)

            t.assertEqual(err, warning)
            t.assertEqual(
                loads(out),
                {
                    'id': 'cc33cc',
                    'title': 'A closed task',
                    'entries': [
                        {
                            'kind': 'TaskCompleted',
                            'day': '2026-08-04',
                            'attrs': {},
                        }
                    ],
                },
            )
            t.assertEqual(code, 0)

        with t.subTest('a refusal follows the warning'):
            out, err, code = run_cli(
                ['task', 'No such task', 'history'], t.env
            )

            t.assertEqual(
                err,
                f"{warning}no task in the journal matches 'No such task'\n",
            )
            t.assertEqual(out, '')
            t.assertEqual(code, 1)

    def test_bytes(t) -> None:
        damage = {
            'a byte that is not UTF-8': RECORD.encode().replace(b'y', b'\xff'),
            'NUL bytes': b'\0' * 32,
            'a value that is no object': b'5',
            'an object that is no event': b'{}',
            'a record with no time': RECORD.encode().replace(b'occ', b'c'),
            'a time without its day': RECORD.encode().replace(b'08-04T', b''),
            'a time with no offset': RECORD.encode().replace(b'+00:00', b''),
        }
        for name, line in damage.items():
            with t.subTest(f'{name}: the line is skipped'):
                t.log.write_bytes(line + b'\n' + CLOSE.encode() + b'\n')

                out, err, code = run_cli(['task', 'cc33cc', 'history'], t.env)

                t.assertEqual(
                    err,
                    f'warning: {t.log}: skipped each unreadable line: 1\n',
                )
                t.assertEqual(
                    out,
                    'A closed task [ID:cc33cc]\n  2026-08-04  TaskCompleted\n',
                )
                t.assertEqual(code, 0)

    def test_other_command(t) -> None:
        t.log.write_text(f'{RECORD}\n{CUT_LINE}')
        (t.source / 'completed.md').write_text('')
        for args in (['view'], ['task', 'aa11aa', 'show'], ['completed']):
            with t.subTest(f'{args[-1]} reads no journal, so it is silent'):
                _, err, code = run_cli(args, t.env)
                t.assertEqual((err, code), ('', 0))


def cut(first: str, second: str, *rest: str) -> str:
    """The journal with its second line cut."""
    return '\n'.join([first, second[:60], *rest, ''])


def join(first: str, second: str, third: str) -> str:
    """The journal with its second and its third record on one line."""
    return f'{first}\n{second}{third}\n'
