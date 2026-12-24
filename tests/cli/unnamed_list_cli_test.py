"""CLI tests for a markdown file whose name no list can carry.

Such a file is no list: no command shows it, reads it, or writes it.
"""

from json import loads
from pathlib import Path
from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.integration.lists_test import write
from tests.integration.mutate.events import a_task_close, journal_events
from tests.sources import source_dir

from .cli_runner import run_cli
from .move_failure_cli_test import files

# The names of the files, without `.md`: the first file is `.md`.
NAMES = ('', ' ', '.hidden', '.md')
A_TASK = '- [ ] A task [ADDED:2026-08-01] [ID:ts01ab]'


class UnnamedListTests(TestCase):
    """CLI tests for each command, beside a file that has no list name."""

    maxDiff = None

    def test_view(t) -> None:
        for name in NAMES:
            with t.subTest('the file is not shown', file=f'{name}.md'):
                source = a_source(t, name)

                out, err, code = run_on(
                    source, 'view', '--all', '--format', 'json'
                )

                shown = [group['name'] for group in loads(out)['categories']]
                t.assertEqual((shown, err, code), (['a-list'], '', 0))

        with t.subTest('a file that is not text is not read'):
            source = source_dir(t)
            write(source, 'a-list', A_TASK)
            (source / '._a-list.md').write_bytes(b'\x00\xff')

            _, err, code = run_on(source, 'view')

            t.assertEqual((err, code), ('', 0))

    def test_selector(t) -> None:
        """No selector reaches a task of the file, to read or to write it."""
        refusal = "no open task matches 'od01ab'\n"
        for name in NAMES:
            for command in ('show', 'done', 'note'):
                with t.subTest(command, file=f'{name}.md'):
                    source = a_source(t, name)
                    args = ['a note'] if command == 'note' else []

                    ret = run_on(source, 'task', 'od01ab', command, *args)

                    t.assertEqual(ret, ('', refusal, 1))

    def test_list_name(t) -> None:
        """The name of the file is refused as the name of no list."""
        cases = {
            'add': lambda name: ['list', name, 'add', 'A new task'],
            'update': lambda name: [
                'task',
                'ts01ab',
                'update',
                '--list',
                name,
            ],
        }
        for name in NAMES:
            for command, args in cases.items():
                with t.subTest(command, file=f'{name}.md'):
                    source = a_source(t, name)
                    before = files(source)
                    stem = Path(f'{name}.md').stem

                    ret = run_on(source, *args(stem))

                    refusal = (
                        f'no list named {stem!r} in {source}; '
                        'available: a-list\n'
                    )
                    t.assertEqual(ret, ('', refusal, 1))
                    t.assertEqual(files(source), before)

    def test_reopen(t) -> None:
        """A task that closed in the file does not reopen there."""
        for name in NAMES:
            with t.subTest(file=f'{name}.md'):
                source = a_source(t, name)
                stem = Path(f'{name}.md').stem
                close = a_task_close('cl01ab', 'A closed task', {})
                close[2]['snapshot']['list'] = stem
                journal_events(source, close)
                before = files(source)

                ret = run_on(source, 'task', 'cl01ab', 'update')

                refusal = (
                    f'no list named {stem!r} in {source}; available: a-list\n'
                )
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(files(source), before)

    def test_backfill(t) -> None:
        for name in NAMES:
            with t.subTest('the file is not stamped', file=f'{name}.md'):
                source = a_source(t, name)
                before = files(source)

                ret = run_on(source, 'backfill')

                t.assertEqual(ret, ('nothing to backfill\n', '', 0))
                t.assertEqual(files(source), before)


def a_source(t: TestCase, name: str) -> Path:
    """A source with `a-list` and the file `name`, an open task in each."""
    source = source_dir(t)
    write(source, 'a-list', A_TASK)
    write(source, name, '- [ ] An odd task [ID:od01ab]')
    return source


def run_on(source: Path, *args: str) -> tuple[str, str, int]:
    """The stdout, the stderr and the exit code of `args` on `source`."""
    return run_cli([*args], {SOURCE_VAR: str(source)})
