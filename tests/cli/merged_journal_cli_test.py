"""Round-trip tests for a reopen after the journals of two hosts merge.

Each host works on its own copy of one source. The merge is the union of
the two journals, in the order of the replay (ADR 0011).
"""

from json import loads
from pathlib import Path
from shutil import copytree
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import SOURCE_VAR
from tests.journals import replayed, write_journal
from tests.sources import empty_dir, source_dir

from .cli_runner import run_cli

TITLE = 'Renew the passport'


class MergedJournalTests(TestCase):
    """Round-trip tests for `update` on a task that one host closed.

    The laptop closes the task. The desktop does not know the close yet,
    and records a later change of the same task.
    """

    def setUp(t) -> None:
        patcher = patch('battodo.journal._utc_now', autospec=True)
        t.utc_now = patcher.start()
        t.addCleanup(patcher.stop)

        t.laptop = source_dir(t)
        t.run_at('08:00', t.laptop, 'list', 'chores', 'create')
        t.run_at('08:01', t.laptop, 'list', 'chores', 'add', TITLE)
        t.task_id = Journal(t.laptop).events[-1]['stream_id'][len('task/') :]

    def run_at(t, clock: str, source: Path, *args: str) -> str:
        """Run `args` on `source` at `clock`, and return the stdout."""
        t.utc_now.return_value = f'2026-08-05T{clock}:00+00:00'
        out, err, code = run_cli(list(args), {SOURCE_VAR: str(source)})
        t.assertEqual((err, code), ('', 0))
        return out

    def merge_change(t, *change: str) -> None:
        """Close the task on the laptop, then merge a later change of it."""
        desktop = copytree(t.laptop, empty_dir(t) / 'desktop')
        t.run_at('09:30', t.laptop, 'task', t.task_id, 'done')
        t.run_at('10:00', desktop, 'task', t.task_id, *change)
        t.merge(desktop)

    def merge(t, desktop: Path) -> None:
        """Bring the records of the desktop into the laptop journal."""
        lines = {*journal_lines(t.laptop), *journal_lines(desktop)}
        write_journal(
            t.laptop,
            sorted(
                (loads(line) for line in lines),
                key=lambda event: (event['occurred_at'], event['event_id']),
            ),
        )

    def reopen(t, *options: str) -> tuple[str, str]:
        """The task line and the file name that a reopen prints."""
        echoed = t.run_at(
            '11:00', t.laptop, 'task', t.task_id, 'update', *options
        )
        line, path = echoed.splitlines()
        return line, Path(path).name

    def listed(t, name: str) -> list[str]:
        """The lines of one list file of the laptop."""
        return (t.laptop / name).read_text(encoding='utf-8').splitlines()

    def test_change_after_the_close(t) -> None:
        """The task opens with the change, as the replay gives it."""
        changes = {
            'a note': (['note', 'The photos are in the drawer'], TITLE, ''),
            'a priority': (['update', '--priority', '1'], TITLE, ' [P:1]'),
            'a title': (
                ['update', '--title', 'Renew the red passport'],
                'Renew the red passport',
                '',
            ),
        }
        before = t.laptop
        for name, (change, title, field) in changes.items():
            with t.subTest(name):
                t.laptop = copytree(before, empty_dir(t) / 'laptop')
                t.merge_change(*change)
                merged = replayed(Journal(t.laptop).events)['chores']

                line, _ = t.reopen()

                t.assertNotIn(title, merged)
                t.assertTrue(line.startswith(f'- [ ] {title} ['))
                t.assertTrue(line.endswith(f'[ID:{t.task_id}]{field}'))
                t.assertIn(line, t.listed('chores.md'))

    def test_move_after_the_close(t) -> None:
        t.run_at('08:02', t.laptop, 'list', 'errands', 'create')
        reopens: dict[str, tuple[list[str], str]] = {
            'in the list of the move': ([], 'errands.md'),
            'in the list that the reopen names': (
                ['--list', 'chores'],
                'chores.md',
            ),
        }
        before = t.laptop
        for name, (options, expected) in reopens.items():
            with t.subTest(name):
                t.laptop = copytree(before, empty_dir(t) / 'laptop')
                t.merge_change('update', '--list', 'errands')

                line, file_name = t.reopen(*options)

                t.assertEqual(file_name, expected)
                t.assertIn(line, t.listed(expected))

    def test_change_before_the_close(t) -> None:
        """A change that the other host does not know yet stays."""
        desktop = copytree(t.laptop, empty_dir(t) / 'desktop')
        update = ('task', t.task_id, 'update', '--due', '2026-09-10')
        t.run_at('09:00', t.laptop, *update)
        t.run_at('09:01', t.laptop, 'task', t.task_id, 'done')
        t.run_at('10:00', desktop, 'task', t.task_id, 'note', 'A form')
        t.merge(desktop)

        line, _ = t.reopen()

        t.assertIn('[DUE:2026-09-10]', line)
        t.assertIn(line, t.listed('chores.md'))

    def test_subtask_of_the_closed_task(t) -> None:
        """A subtask that the other host does not know yet opens too."""
        desktop = copytree(t.laptop, empty_dir(t) / 'desktop')
        add = ('task', t.task_id, 'add', 'Take the photos')
        t.run_at('09:00', t.laptop, *add)
        subtask_id = Journal(t.laptop).events[-1]['stream_id'][len('task/') :]
        # The close of the last open subtask closes the task too.
        t.run_at('09:01', t.laptop, 'task', subtask_id, 'done')
        t.run_at('10:00', desktop, 'task', t.task_id, 'note', 'A form')
        t.merge(desktop)

        t.run_at('11:00', t.laptop, 'task', subtask_id, 'update')

        line = f'  - [ ] Take the photos [ID:{subtask_id}]'
        t.assertIn(line, t.listed('chores.md'))


def journal_lines(source: Path) -> list[str]:
    """Each line of the journal of `source`."""
    return Journal(source).text.splitlines()
