"""Round-trip test for the `history` command.

The fixture lists are copied to a temporary directory first: the
narrative writes, and the committed fixtures are read-only inputs to
the `view` and `show` goldens.

The narrative completes a one-shot task, which leaves its list, and
reads its history back from the journal by title and by id. A second
task takes a note and the completion of a subtask with no field, and
each of the two has a history of its own.
"""

from datetime import datetime
from json import loads
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import source_dir

from .cli_runner import run_cli

FIXTURES = Path(__file__).parent / 'data' / 'todo'
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# The instant the journal records a write at: still 2026-08-04 in TZ.
RECORDED = '2026-08-05T03:30:00+00:00'


class HistoryCommandTests(TestCase):
    """Round-trip tests for the `history` command."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t, FIXTURES)
        t.env = {SOURCE_VAR: str(t.source)}

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

        patcher = patch('battodo.journal._utc_now', autospec=True)
        patcher.start().return_value = RECORDED
        t.addCleanup(patcher.stop)

    def run_ok(t, *args: str) -> str:
        """Run `args`, require it to succeed, and return its stdout."""
        out, err, code = run_cli(list(args), t.env)
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        return out

    def test_finished_task(t) -> None:
        t.run_ok(
            'task',
            'Overdue task',
            'done',
            '--date',
            '2026-08-03',
            '--attrs',
            'a_number=4.50, place=Main St, Suite 4',
            '--note',
            'A close note',
        )
        (completed,) = Journal(t.source).events
        task_id = completed['stream_id'].removeprefix('task/')
        expected = (
            f'Overdue task [ID:{task_id}]\n'
            '  2026-08-03  TaskCompleted\n'
            '    a_number=4.50\n'
            '    place=Main St, Suite 4\n'
            '    note=A close note\n'
        )

        with t.subTest('show no longer reaches the finished task'):
            _, err, code = run_cli(['task', 'Overdue task', 'show'], t.env)
            t.assertEqual(code, 1)
            t.assertIn('no open task matches', err)

        with t.subTest('part of its title reaches it in the journal'):
            out = t.run_ok('task', 'overdue', 'history')
            t.assertEqual(out, expected)

        with t.subTest('and so does its id'):
            out = t.run_ok('task', task_id, 'history')
            t.assertEqual(out, expected)

        with t.subTest('the JSON form carries the same document'):
            out = t.run_ok('task', task_id, 'history', '--format', 'json')
            t.assertEqual(
                loads(out),
                {
                    'id': task_id,
                    'title': 'Overdue task',
                    'entries': [
                        {
                            'kind': 'TaskCompleted',
                            'day': '2026-08-03',
                            'attrs': {
                                'a_number': '4.50',
                                'place': 'Main St, Suite 4',
                                'note': 'A close note',
                            },
                        },
                    ],
                },
            )

    def test_open_task(t) -> None:
        t.run_ok('task', 'Legacy priority', 'note', 'A note')
        t.run_ok('task', 'Open fieldless subtask', 'done')
        stamp, *_ = Journal(t.source).events
        task_id = stamp['stream_id'].removeprefix('task/')

        with t.subTest('the task lists its note, not the close below it'):
            out = t.run_ok('task', 'legacy', 'history')
            t.assertEqual(
                out,
                f'Legacy priority task [ID:{task_id}]\n'
                '  2026-08-04  TaskAnnotated\n'
                '    note=A note\n',
            )

        with t.subTest('a fieldless subtask has a history of its own'):
            out = t.run_ok('task', 'open fieldless', 'history')
            _, entry = out.splitlines()
            t.assertEqual(entry, '  2026-08-05  TaskCompleted')

    def test_reopened_task(t) -> None:
        t.run_ok('task', 'Overdue task', 'done', '--date', '2026-08-03')
        (completed,) = Journal(t.source).events
        task_id = completed['stream_id'].removeprefix('task/')
        t.run_ok('task', task_id, 'update')

        out = t.run_ok('task', task_id, 'history')

        # The reopen is listed, though it carries no attribute.
        t.assertEqual(
            out,
            f'Overdue task [ID:{task_id}]\n'
            '  2026-08-04  TaskUpdated\n'
            '  2026-08-03  TaskCompleted\n',
        )

    def test_change_recorded_late(t) -> None:
        """The change stands under its own day, below the later one."""
        t.run_ok('list', 'chores', 'add', 'Refill the prescription')
        task_id = Journal(t.source).events[-1]['stream_id'][len('task/') :]
        t.run_ok('task', task_id, 'update', '--attrs', 'status=shipped')
        t.run_ok(
            'task',
            task_id,
            'update',
            '--attrs',
            'status=processing',
            '--date',
            '2026-07-22',
        )

        out = t.run_ok('task', task_id, 'history')

        t.assertEqual(
            out,
            f'Refill the prescription [ID:{task_id}]\n'
            '  2026-08-04  TaskUpdated\n'
            '    status=shipped\n'
            '  2026-07-22  TaskUpdated\n'
            '    status=processing\n',
        )

    def test_note_recorded_late(t) -> None:
        """The note stands under its own day, below the later one."""
        t.run_ok('list', 'chores', 'add', 'Refill the prescription')
        task_id = Journal(t.source).events[-1]['stream_id'][len('task/') :]
        t.run_ok('task', task_id, 'note', 'Shipped')
        t.run_ok(
            'task', task_id, 'note', 'Called them', '--date', '2026-07-22'
        )

        out = t.run_ok('task', task_id, 'history')

        t.assertEqual(
            out,
            f'Refill the prescription [ID:{task_id}]\n'
            '  2026-08-04  TaskAnnotated\n'
            '    note=Shipped\n'
            '  2026-07-22  TaskAnnotated\n'
            '    note=Called them\n',
        )

    def test_imported_list(t) -> None:
        """The record of a list does not hide a task and is not a task."""
        t.run_ok('task', 'Legacy priority', 'note', 'A note')
        journal = Journal(t.source)
        stamp, _ = journal.events
        task_id = stamp['stream_id'].removeprefix('task/')
        snapshot = {
            'name': 'chores',
            'header': [],
            'footer': [],
            'children': [],
        }
        journal.append(
            'ListImported',
            'list/cc03ef',
            {'snapshot': snapshot},
            actor='import',
            source_file='chores.md',
        )
        expected = (
            f'Legacy priority task [ID:{task_id}]\n'
            '  2026-08-04  TaskAnnotated\n'
            '    note=A note\n'
        )

        for name, selector in {'title': 'legacy', 'id': task_id}.items():
            with t.subTest(f'the {name} of a task reaches it'):
                out = t.run_ok('task', selector, 'history')
                t.assertEqual(out, expected)

        refused = {
            'a text that no title holds': 'nothing',
            'the stream of the list': 'list/cc03ef',
        }
        for name, selector in refused.items():
            with t.subTest(f'{name}: no task matches'):
                ret = run_cli(['task', selector, 'history'], t.env)
                message = f'no task in the journal matches {selector!r}\n'
                t.assertEqual(ret, ('', message, 1))

    def test_several_tasks(t) -> None:
        """Each task a title part matches is named by id, newest first."""
        t.run_ok('list', 'chores', 'add', 'A twin task')
        t.run_ok('task', 'A twin task', 'done', '--date', '2026-08-01')
        t.run_ok('list', 'chores', 'add', 'A twin task')
        t.run_ok('task', 'A twin task', 'done', '--date', '2026-08-03')
        events = Journal(t.source).events
        first, second = (
            event['stream_id'].removeprefix('task/')
            for event in events
                if event['type'] == 'TaskCompleted'
        )  # fmt: skip

        out, err, code = run_cli(['task', 'a twin task', 'history'], t.env)

        t.assertEqual(code, 1)
        t.assertEqual(out, '')
        t.assertEqual(
            err,
            "'a twin task' matches 2 tasks in the journal:\n"
            f'{second}  2026-08-03  A twin task\n'
            f'{first}  2026-08-01  A twin task\n',
        )

    def test_history_rejected(t) -> None:
        """A selector that names no stream reports on stderr."""
        out, err, code = run_cli(['task', 'Legacy priority', 'history'], t.env)

        t.assertEqual(code, 1)
        t.assertEqual(out, '')
        t.assertEqual(
            err, "no task in the journal matches 'Legacy priority'\n"
        )
