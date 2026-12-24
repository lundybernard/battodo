"""CLI tests for a list that another writer changes during a command.

The other writer is a program that takes no lock, such as an editor or a
sync tool. It runs in the test process, at one exact point: after the
command reads its lists and before it writes one, or between two writes.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from errno import ESTALE
from os import strerror
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from battodo.mutate.changeset import Changeset
from battodo.mutate.replacement import Replacement
from tests.events import a_task_close, journal_events
from tests.sources import file_texts

from .failed_write_cli_test import run_on
from .move_failure_cli_test import a_two_list_source

OTHER_LINE = '- [ ] A task of another writer [ID:aw01ab]\n'
LIST_NAMES = ['a-list.md', 'b-list.md']


class ChangedListTests(TestCase):
    """CLI tests for a write command whose list changes after the read."""

    maxDiff = None

    def test_changed(t) -> None:
        """The command names the list, and writes no file."""
        move = ['task', 'tm01ab', 'update', '--list', 'b-list']
        # Each case: the command, and the list that the other writer changes.
        cases = {
            'add': (['list', 'a-list', 'add', 'A new task'], 'a-list'),
            'add below a task': (
                ['task', 'ts01ab', 'add', 'A subtask'],
                'a-list',
            ),
            'update': (['task', 'ts01ab', 'update', '-p', '2'], 'a-list'),
            'a move: the list the task leaves': (move, 'a-list'),
            'a move: the list the task joins': (move, 'b-list'),
            'a reopen': (['task', 'cl01ab', 'update'], 'a-list'),
            'done': (['task', 'ts01ab', 'done'], 'a-list'),
            'note': (['task', 'ts01ab', 'note', 'A note'], 'a-list'),
            'backfill: the first list': (['backfill'], 'a-list'),
            'backfill: the last list': (['backfill'], 'b-list'),
        }
        for name, (args, list_name) in cases.items():
            with t.subTest(name):
                source = a_closed_two_list_source(t)
                changed = source / f'{list_name}.md'
                before = file_texts(source)

                with another_writer(add_line, changed):
                    ret = run_on(source, *args)

                text = before[changed.name] + OTHER_LINE
                t.assertEqual(ret, ('', refusal(changed), 1))
                t.assertEqual(
                    file_texts(source), {**before, changed.name: text}
                )

    def test_changed_between_writes(t) -> None:
        """`backfill` stops at the list, and a second run stamps the rest."""
        source = a_two_list_source(t)
        changed = source / 'b-list.md'
        before = file_texts(source)

        with another_writer(add_line, changed, (Replacement, 'write')):
            ret = run_on(source, 'backfill')
        stopped = file_texts(source)

        text = before['b-list.md'] + OTHER_LINE
        t.assertEqual(ret, ('', refusal(changed), 1))
        t.assertEqual(stopped['a-list.md'].count('[ADDED:'), 3)
        t.assertEqual(stopped['b-list.md'], text)

        # The second run starts from the lists that the first one leaves.
        ret = run_on(source, 'backfill')
        after = file_texts(source)

        t.assertEqual(ret, ('b-list.md: stamped 2\n', '', 0))
        t.assertEqual(after['a-list.md'], stopped['a-list.md'])
        t.assertEqual(after['b-list.md'].count('[ADDED:'), 2)
        t.assertIn('A task of another writer', after['b-list.md'])

    def test_unreadable(t) -> None:
        """A list that holds no text any more counts as changed."""
        cases: dict[str, tuple[Callable[[Path], object], list[str]]] = {
            'a list that went away: it does not come back': (
                Path.unlink,
                ['b-list.md'],
            ),
            'a list that no longer decodes': (
                lambda path: path.write_bytes(b'\xff'),
                LIST_NAMES,
            ),
        }
        for name, (change, names) in cases.items():
            with t.subTest(name):
                source = a_two_list_source(t)
                changed = source / 'a-list.md'

                with another_writer(change, changed):
                    ret = run_on(source, 'task', 'ts01ab', 'done')

                t.assertEqual(ret, ('', refusal(changed), 1))
                remaining = sorted(path.name for path in source.glob('*.md'))
                t.assertEqual(remaining, names)

    def test_replaced_journal(t) -> None:
        """Another program replaces the journal file: no file changes."""
        source = a_closed_two_list_source(t)
        journal = source / '.journal' / 'log.jsonl'
        before = file_texts(source)
        args = ['task', 'ts01ab', 'update', '-p', '2']

        with t.subTest('the write is refused'):
            # The journal is open and locked at this step.
            with another_writer(replace_file, journal, (Journal, '_take')):
                ret = run_on(source, *args)

            # The number and its text differ by operating system.
            message = f"[Errno {ESTALE}] {strerror(ESTALE)}: '{journal}'\n"
            t.assertEqual(ret, ('', message, 1))
            t.assertEqual(file_texts(source), before)

        with t.subTest('the same command works later'):
            _, err, code = run_on(source, *args)

            t.assertEqual((err, code), ('', 0))
            t.assertIn('TaskUpdated', journal.read_text(encoding='utf-8'))

    def test_other_list(t) -> None:
        """A change to a list that the command does not write is no refusal."""
        source = a_two_list_source(t)
        other = source / 'b-list.md'
        before = file_texts(source)

        with another_writer(add_line, other):
            _, err, code = run_on(
                source, 'task', 'ts01ab', 'update', '-p', '2'
            )

        after = file_texts(source)
        t.assertEqual((err, code), ('', 0))
        t.assertEqual(after['b-list.md'], before['b-list.md'] + OTHER_LINE)
        t.assertIn('A task that stays [P:2]', after['a-list.md'])


def a_closed_two_list_source(t: TestCase) -> Path:
    """Two lists, and a journal that closes the task cl01ab of `a-list`."""
    source = a_two_list_source(t)
    journal_events(
        source, a_task_close('cl01ab', 'A closed', {'ID': 'cl01ab'})
    )
    return source


@contextmanager
def another_writer(
    change: Callable[[Path], object],
    path: Path,
    step: tuple[type, str] = (Changeset, 'from_mutation'),
) -> Iterator[None]:
    """Run `change` on `path` once, after the first `step` of a command.

    The default step is the read. Each step is a class and its method.
    """
    owner, name = step
    run_step = getattr(owner, name)
    paths = [path]

    def step_then_change(*args: Any) -> Any:
        result = run_step(*args)
        while paths:
            change(paths.pop())
        return result

    with patch.object(
        owner,
        name,
        autospec=True,
        side_effect=step_then_change,
    ):
        yield


def add_line(path: Path) -> None:
    """Append a task of the other writer to the list at `path`."""
    with path.open('a', encoding='utf-8') as handle:
        handle.write(OTHER_LINE)


def replace_file(path: Path) -> None:
    """Rename a copy of the file at `path` over it, as file sync does."""
    copy = path.with_name('a-copy')
    copy.write_bytes(path.read_bytes())
    copy.replace(path)


def refusal(path: Path) -> str:
    """The stderr of a command whose list at `path` changed."""
    return (
        f"'{path}' changed after btodo read it: read the list again, "
        'then repeat the change\n'
    )
