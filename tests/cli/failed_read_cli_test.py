"""CLI tests for a write that is done, and whose own read then fails."""

from errno import EACCES
from functools import partial
from os import strerror
from unittest import TestCase

from tests.sources import fault_after_write, source_dir, write

from .failed_write_cli_test import run_on


class FailedReadTests(TestCase):
    """CLI tests for a write of a task beside a list that it cannot read."""

    maxDiff = None

    def test_unreadable_list(t) -> None:
        """The command exits 0, and its warning says that it is done."""
        commands = {
            'update': (
                ['task', 'ta01ab', 'update', '-p', '5'],
                '- [ ] A task [P:5] [ID:ta01ab]\n{path}\n',
                '\n- [ ] A task [P:5] [ID:ta01ab]\n',
            ),
            'done': (
                ['task', 'ta01ab', 'done', '--date', '2026-08-05'],
                '2026-08-05 | a-list | DONE | A task [P:3]\n',
                '',
            ),
        }
        for name, (args, out, tasks) in commands.items():
            with t.subTest(name):
                source = source_dir(t)
                path = write(
                    source, 'a-list', '- [ ] A task [P:3] [ID:ta01ab]'
                )
                other = write(source, 'b-list')

                with fault_after_write(partial(other.chmod, 0)):
                    ret = run_on(source, *args)

                warning = (
                    f"warning: [Errno {EACCES}] {strerror(EACCES)}: '{other}'; "
                    'the change is written: do not repeat the change\n'
                )
                t.assertEqual(ret, (out.format(path=path), warning, 0))
                t.assertEqual(
                    path.read_text(encoding='utf-8'),
                    f'# a-list\n\n## Open\n{tasks}',
                )
