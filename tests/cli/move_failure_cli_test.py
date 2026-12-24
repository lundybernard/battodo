"""CLI tests for `update --list` where a list file refuses its write.

Each test compares the whole output and the files that the failed write
can reach.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from os import W_OK, access
from pathlib import Path
from resource import RLIMIT_FSIZE, getrlimit, setrlimit
from unittest import TestCase

from tests.integration.lists_test import source_dir, write
from tests.integration.mutate_test import an_id_choice

from .close_record_cli_test import records
from .reopen_line_cli_test import a_closed_source, cli_update

A_LIST = """\
# a-list

## Open

- [ ] A task that stays [P:1] [ID:ts01ab]
- [ ] A task that moves [P:3] [ID:tm01ab]
      A line of its description.
  - [ ] A subtask of it [LOE:1]
- [ ] A task with no id
"""
B_LIST = """\
# b-list

## Open

- [ ] A task of the other list [ID:ol01ab]
"""


class MoveFailureTests(TestCase):
    """CLI tests for `update --list` where a write of a list fails."""

    maxDiff = None

    def test_unwritable_target(t) -> None:
        """The list the task joins refuses the write: no file changes."""
        # Each case: the task and its edit, the list the task joins.
        cases = {
            'the task stays in its list': (['tm01ab'], 'b-list'),
            'an edited task keeps its fields': (
                ['tm01ab', '-p', '5'],
                'b-list',
            ),
            'a task with no id takes none': (['no id'], 'b-list'),
            'a move to an earlier name: the task stays in its list': (
                ['ol01ab'],
                'a-list',
            ),
        }
        for name, (args, list_name) in cases.items():
            with t.subTest(name):
                source = a_source(t)
                joined = source / f'{list_name}.md'
                make_read_only(t, joined)

                ret = cli_update(source, *args, '--list', list_name)

                message = f"[Errno 13] Permission denied: '{joined}'\n"
                t.assertEqual(ret, ('', message, 1))
                t.assertEqual(
                    files(source), {'a-list.md': A_LIST, 'b-list.md': B_LIST}
                )

    def test_unwritable_source(t) -> None:
        """The list the task leaves refuses the write.

        The task stands in both lists, and the journal records no move.
        """
        cases = {
            'the block of the task stands in both lists': (
                ['tm01ab'],
                (
                    '# b-list\n\n## Open\n\n'
                    '- [ ] A task of the other list [ID:ol01ab]\n'
                    '- [ ] A task that moves [P:3] [ID:tm01ab]\n'
                    '      A line of its description.\n'
                    '  - [ ] A subtask of it [LOE:1]\n'
                ),
            ),
            'an edited task: the list it joins holds the edit': (
                ['tm01ab', '-p', '5'],
                (
                    '# b-list\n\n## Open\n\n'
                    '- [ ] A task of the other list [ID:ol01ab]\n'
                    '- [ ] A task that moves [P:5] [ID:tm01ab]\n'
                    '      A line of its description.\n'
                    '  - [ ] A subtask of it [LOE:1]\n'
                ),
            ),
            'a task with no id: the list it joins holds the new id': (
                ['no id'],
                (
                    '# b-list\n\n## Open\n\n'
                    '- [ ] A task of the other list [ID:ol01ab]\n'
                    '- [ ] A task with no id [ID:ni01ab]\n'
                ),
            ),
        }
        id_choice = an_id_choice(t)
        for name, (args, joined) in cases.items():
            with t.subTest(name):
                id_choice.reset_mock()
                id_choice.side_effect = 'ni01ab'
                source = a_source(t)
                left = source / 'a-list.md'
                make_read_only(t, left)

                ret = cli_update(source, *args, '--list', 'b-list')

                message = f"[Errno 13] Permission denied: '{left}'\n"
                t.assertEqual(ret, ('', message, 1))
                t.assertEqual(
                    files(source), {'a-list.md': A_LIST, 'b-list.md': joined}
                )

    def test_no_room(t) -> None:
        """A write that runs out of room names the file that it writes."""
        source = a_source(t)
        joined = source / 'b-list.md'

        with no_room():
            ret = cli_update(source, 'tm01ab', '--list', 'b-list')

        written = files(source)
        t.assertEqual(ret, ('', f"[Errno 27] File too large: '{joined}'\n", 1))
        t.assertEqual(written['a-list.md'], A_LIST)
        # The write empties the list the task joins before it fails, so the
        # test does not compare its text.
        t.assertEqual(sorted(written), ['a-list.md', 'b-list.md'])

    def test_closed_task(t) -> None:
        """A reopen in another list writes that list alone."""
        with t.subTest('the list the task joins refuses: no file changes'):
            source = a_closed_source(t, 'A closed task', {'ID': 'cl01ab'})
            joined = write(source, 'b-list', '- [ ] A task of the other list')
            before = files(source)
            make_read_only(t, joined)

            ret = cli_update(source, 'cl01ab', '--list', 'b-list')

            message = f"[Errno 13] Permission denied: '{joined}'\n"
            t.assertEqual(ret, ('', message, 1))
            t.assertEqual(files(source), before)

        with t.subTest('the list the task left refuses: the task reopens'):
            source = a_closed_source(t, 'A closed task', {'ID': 'cl01ab'})
            joined = write(source, 'b-list', '- [ ] A task of the other list')
            make_read_only(t, source / 'a-list.md')

            ret = cli_update(source, 'cl01ab', '--list', 'b-list')

            line = '- [ ] A closed task [ID:cl01ab]'
            t.assertEqual(ret, (f'{line}\n{joined}\n', '', 0))
            t.assertEqual(
                joined.read_text(encoding='utf-8'),
                '# b-list\n\n## Open\n\n'
                '- [ ] A task of the other list\n'
                '- [ ] A closed task [ID:cl01ab]\n',
            )
            t.assertEqual(
                [event_type for event_type, _, _ in records(source)],
                ['TaskCompleted', 'TaskUpdated'],
            )


def a_source(t: TestCase) -> Path:
    """A source that holds `a-list` and `b-list`, and no journal."""
    source = source_dir(t)
    (source / 'a-list.md').write_text(A_LIST, encoding='utf-8')
    (source / 'b-list.md').write_text(B_LIST, encoding='utf-8')
    return source


def files(source: Path) -> dict[str, str]:
    """The text of every file of `source`, by its path below it."""
    return {
        str(path.relative_to(source)): path.read_text(encoding='utf-8')
        for path in source.rglob('*')
            if path.is_file()
    }  # fmt: skip


def make_read_only(t: TestCase, path: Path) -> None:
    """Take the write permission of `path` until the test ends.

    The test skips where the process can still write the file, as root can.
    """
    t.addCleanup(path.chmod, path.stat().st_mode)
    path.chmod(0o400)
    if access(path, W_OK):
        t.skipTest('this process can write a read-only file')


@contextmanager
def no_room() -> Iterator[None]:
    """Refuse each byte written to a file, as a full disk does."""
    soft, hard = getrlimit(RLIMIT_FSIZE)
    setrlimit(RLIMIT_FSIZE, (0, hard))
    try:
        yield
    finally:
        setrlimit(RLIMIT_FSIZE, (soft, hard))
