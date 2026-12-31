"""Round-trip test for the reopen of a closed task through `update`.

The fixture lists are copied to a temporary directory first: the
narratives write, and the committed fixtures are read-only inputs to
the `view` and `show` goldens.

Each narrative closes a task with `done`, then names it by its `[ID:]`
to `update`, and reads it back. A top-level task comes back
to its list with its subtasks closed (rule 2). A closed subtask opens,
and so does each closed task above it (rule 1). `--with-subtasks` opens
the task and each subtask below it (rule 3).
"""

from datetime import datetime
from json import loads
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import source_dir

from .cli_runner import run_cli

FIXTURES = Path(__file__).parent / 'data' / 'todo'
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)


class ReopenCommandTests(TestCase):
    """Round-trip tests for `update` on a closed task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t, FIXTURES)
        t.env = {SOURCE_VAR: str(t.source)}

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

    def run_ok(t, *args: str) -> str:
        """Run `args`, require it to succeed, and return its stdout."""
        out, err, code = run_cli(list(args), t.env)
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        return out

    def added(t, *args: str) -> str:
        """Run the add that `args` spell, and return the id of the task."""
        echoed = t.run_ok(*args)
        return echoed.split('[ID:')[1].split(']')[0]

    def chores(t) -> str:
        """The chores list as it stands."""
        return (t.source / 'chores.md').read_text(encoding='utf-8')

    def show(t, selector: str) -> dict[str, Any]:
        return loads(t.run_ok('task', selector, 'show', '--format', 'json'))

    def test_reopen(t) -> None:
        task_id = t.added(
            'list',
            'chores',
            'add',
            'A reopened task',
            '--due',
            '2026-08-10',
            '--description',
            'A description',
        )
        t.run_ok('task', 'A reopened task', 'done', '--date', '2026-08-04')

        echoed = t.run_ok('task', task_id, 'update', '--due', '2026-09-10')

        line = (
            '- [ ] A reopened task [DUE:2026-09-10] [ADDED:2026-08-05] '
            f'[ID:{task_id}]'
        )
        reopened = Journal(t.source).events[-1]

        with t.subTest('the line comes back to its list, open, its id kept'):
            t.assertEqual(echoed, f'{line}\n{t.source / "chores.md"}\n')
            t.assertIn(f'{line}\n      A description\n', t.chores())

        with t.subTest('show reads it, with its list and description'):
            shown = t.show(task_id)
            t.assertEqual(
                (shown['list'], shown['due'], shown['description']),
                ('chores', '2026-09-10', 'A description'),
            )

        with t.subTest('one TaskUpdated on its stream opens it'):
            t.assertEqual(
                (reopened['type'], reopened['stream_id']),
                ('TaskUpdated', f'task/{task_id}'),
            )
            t.assertEqual(
                reopened['payload']['delta'],
                {'DUE': ['2026-08-10', '2026-09-10'], 'done': [True, False]},
            )

        with t.subTest('the completed log keeps its record'):
            log = (t.source / 'completed.md').read_text(encoding='utf-8')
            t.assertIn('2026-08-04 | chores | DONE | A reopened task', log)

        with t.subTest('a later done adds a completion on the same id'):
            t.run_ok('task', task_id, 'done')

            completions = [
                event['stream_id']
                for event in Journal(t.source).events
                    if event['type'] == 'TaskCompleted'
            ]  # fmt: skip

            t.assertEqual(completions, [f'task/{task_id}'] * 2)

    def test_reopen_unchanged(t) -> None:
        task_id = t.added('list', 'chores', 'add', 'A reopened task')
        t.run_ok('task', 'A reopened task', 'done')

        echoed = t.run_ok('task', task_id, 'update')

        line = f'- [ ] A reopened task [ADDED:2026-08-05] [ID:{task_id}]'
        t.assertEqual(echoed, f'{line}\n{t.source / "chores.md"}\n')

    def test_reopen_on_a_day(t) -> None:
        """Each task that opens records the day, here before its close."""
        parent_id = t.added('list', 'chores', 'add', 'Order a new filter')
        child_id = t.added('task', parent_id, 'add', 'Find its size')
        t.run_ok('task', child_id, 'done', '--date', '2026-08-04')

        t.run_ok('task', child_id, 'update', '--date', '2026-08-02')

        opened = Journal(t.source).events[-2:]
        t.assertEqual(
            [
                (event['stream_id'], event['payload'].get('date'))
                for event in opened
            ],
            [
                (f'task/{parent_id}', '2026-08-02'),
                (f'task/{child_id}', '2026-08-02'),
            ],
        )
        t.assertIn('- [ ] Order a new filter [ADDED:', t.chores())

    def test_reopen_scratched_to_another_list(t) -> None:
        task_id = t.added(
            'list', 'chores', 'add', 'A scratched task', '-p', '2'
        )
        t.run_ok('task', 'A scratched task', 'done', '--scratch')

        echoed = t.run_ok('task', task_id, 'update', '--list', 'work')

        work = (t.source / 'work.md').read_text(encoding='utf-8')
        reopened = Journal(t.source).events[-1]
        line = (
            f'- [ ] A scratched task [P:2] [ADDED:2026-08-05] [ID:{task_id}]'
        )
        t.assertEqual(echoed, f'{line}\n{t.source / "work.md"}\n')
        t.assertIn(line, work)
        t.assertEqual(
            reopened['payload']['delta'],
            {'done': [True, False], 'list': ['chores', 'work']},
        )

    def test_reopen_parent(t) -> None:
        """Rule 2: a parent comes back with its subtasks closed."""
        parent_id = t.added('list', 'chores', 'add', 'The parent task')
        child_id = t.added('task', 'The parent task', 'add', 'Its subtask')
        t.run_ok('task', 'The parent task', 'done')

        t.run_ok('task', parent_id, 'update')

        t.assertIn(
            f'- [ ] The parent task [ADDED:2026-08-05] [ID:{parent_id}]\n'
            f'  - [x] Its subtask [ID:{child_id}]\n',
            t.chores(),
        )

    def test_reopen_subtask_in_its_list(t) -> None:
        """Rule 1: a closed subtask under an open parent opens in place."""
        parent_id = t.added('list', 'chores', 'add', 'The parent task')
        subtask_id = t.added('task', parent_id, 'add', 'Its subtask')
        other_id = t.added('task', parent_id, 'add', 'Its other subtask')
        t.run_ok('task', subtask_id, 'done')

        t.run_ok('task', subtask_id, 'update')

        events = Journal(t.source).events
        t.assertIn(
            f'- [ ] The parent task [ADDED:2026-08-05] [ID:{parent_id}]\n'
            f'  - [ ] Its subtask [ID:{subtask_id}]\n'
            f'  - [ ] Its other subtask [ID:{other_id}]\n',
            t.chores(),
        )
        t.assertEqual(
            (events[-1]['stream_id'], events[-1]['payload']['delta']),
            (f'task/{subtask_id}', {'done': [True, False]}),
        )

    def test_reopen_subtask_of_a_closed_parent(t) -> None:
        """Rule 1: a closed parent opens with it; its sibling stays closed."""
        parent_id = t.added('list', 'chores', 'add', 'The parent task')
        subtask_id = t.added('task', parent_id, 'add', 'Its subtask')
        other_id = t.added('task', parent_id, 'add', 'Its other subtask')
        t.run_ok('task', subtask_id, 'done')
        t.run_ok('task', other_id, 'done')

        t.run_ok('task', subtask_id, 'update')

        *_, parent, subtask = Journal(t.source).events
        t.assertIn(
            f'- [ ] The parent task [ADDED:2026-08-05] [ID:{parent_id}]\n'
            f'  - [ ] Its subtask [ID:{subtask_id}]\n'
            f'  - [x] Its other subtask [ID:{other_id}]\n',
            t.chores(),
        )
        t.assertEqual(
            [parent['stream_id'], subtask['stream_id']],
            [f'task/{parent_id}', f'task/{subtask_id}'],
        )

    def test_reopen_with_subtasks(t) -> None:
        """Rule 3: the parent opens, and each subtask below it."""
        parent_id = t.added('list', 'chores', 'add', 'The parent task')
        subtask_id = t.added('task', parent_id, 'add', 'Its subtask')
        other_id = t.added('task', parent_id, 'add', 'Its other subtask')
        t.run_ok('task', subtask_id, 'done')
        t.run_ok('task', parent_id, 'done')

        t.run_ok('task', parent_id, 'update', '--with-subtasks')

        events = Journal(t.source).events[-3:]
        t.assertIn(
            f'- [ ] The parent task [ADDED:2026-08-05] [ID:{parent_id}]\n'
            f'  - [ ] Its subtask [ID:{subtask_id}]\n'
            f'  - [ ] Its other subtask [ID:{other_id}]\n',
            t.chores(),
        )
        t.assertEqual(
            [event['stream_id'] for event in events],
            [f'task/{parent_id}', f'task/{subtask_id}', f'task/{other_id}'],
        )

    def test_reopen_with_fieldless_subtasks(t) -> None:
        """A subtask with no field opens too, and takes an id."""
        t.run_ok('task', 'Legacy priority task', 'done')

        t.run_ok('task', 'Legacy priority task', 'update', '--with-subtasks')

        work = (t.source / 'work.md').read_text(encoding='utf-8')
        t.assertRegex(
            work,
            r'  - \[ \] Open fieldless subtask \[ID:\w{6}\]\n'
            r'  - \[ \] Open subtask \[LOE:1\] \[ID:\w{6}\]\n'
            r'  - \[ \] Completed fieldless subtask \[ID:\w{6}\]\n',
        )

    def test_reopen_fieldless_subtask(t) -> None:
        """A closed subtask opens by its title where its line stands."""
        title = 'Open fieldless subtask'
        t.run_ok('task', title, 'done')

        t.run_ok('task', title, 'update')

        task_id = Journal(t.source).events[-1]['stream_id'][len('task/') :]
        work = (t.source / 'work.md').read_text(encoding='utf-8')
        t.assertIn(f'  - [ ] {title} [ID:{task_id}]\n', work)

    def test_reopen_rejected(t) -> None:
        """A rejected reopen reports on stderr and writes nothing."""
        for _ in range(2):
            t.added('list', 'chores', 'add', 'A twin task')
            t.run_ok('task', 'A twin task', 'done')
        with t.subTest('an open task takes no --with-subtasks'):
            _, err, code = run_cli(
                ['task', 'Overdue task', 'update', '--with-subtasks'], t.env
            )

            t.assertEqual(code, 1)
            t.assertEqual(
                err,
                "'Overdue task' names an open task: --with-subtasks "
                'reopens a closed task and its subtasks\n',
            )

        with t.subTest('several closed tasks: each named by id'):
            _, err, code = run_cli(['task', 'a twin task', 'update'], t.env)

            t.assertEqual(code, 1)
            t.assertTrue(
                err.startswith(
                    "'a twin task' matches 2 tasks in the journal:\n"
                )
            )
