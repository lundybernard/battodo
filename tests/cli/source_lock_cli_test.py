"""CLI tests for the lock that a write command takes on its source.

The test process holds the lock on an open directory of its own. The
system refuses it to the command as it does to a second process.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from fcntl import LOCK_EX, flock
from os import O_RDONLY, close
from os import open as os_open
from pathlib import Path
from threading import Timer
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ
from tests.sources import file_texts

from .changed_list_cli_test import OTHER_LINE, a_closed_two_list_source
from .failed_write_cli_test import run_on

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# A wait that ends soon, in seconds.
SHORT = 0.05


class SourceLockTests(TestCase):
    """CLI tests for a command whose source another process has locked."""

    maxDiff = None

    def setUp(t) -> None:
        patcher = patch(CLOCK, autospec=True)
        patcher.start().now.return_value = FROZEN
        t.addCleanup(patcher.stop)

    @patch('battodo.lock.WAIT', SHORT)
    def test_held(t) -> None:
        """A write command waits, then refuses and writes no file."""
        cases = {
            'add': ['list', 'a-list', 'add', 'A new task'],
            'add below a task': ['task', 'ts01ab', 'add', 'A sub'],
            'update': ['task', 'ts01ab', 'update', '-p', '2'],
            'a move': ['task', 'tm01ab', 'update', '--list', 'b-list'],
            'a reopen': ['task', 'cl01ab', 'update'],
            'done': ['task', 'ts01ab', 'done'],
            'note': ['task', 'ts01ab', 'note', 'A note'],
            'backfill': ['backfill'],
        }
        for name, args in cases.items():
            with t.subTest(name):
                source = a_closed_two_list_source(t)
                before = file_texts(source)

                with locked(source):
                    ret = run_on(source, *args)

                message = (
                    f"'{source}' is in use by another btodo: "
                    'run the command again\n'
                )
                t.assertEqual(ret, ('', message, 1))
                t.assertEqual(file_texts(source), before)

    def test_freed(t) -> None:
        """A command that waits works on what the other command wrote."""
        # Each case: the command, and the text that it adds to `a-list`.
        cases = {
            'add': (
                ['list', 'a-list', 'add', 'A new task'],
                '- [ ] A new task [',
            ),
            'update': (['task', 'ts01ab', 'update', '-p', '2'], 'stays [P:2]'),
            'a reopen': (['task', 'cl01ab', 'update'], '- [ ] A closed ['),
            'done': (
                ['task', 'tm01ab', 'done'],
                '[ID:ts01ab]\n- [ ] A task with no id',
            ),
            'backfill': (['backfill'], '[ID:aw01ab] [ADDED:2026-08-05]'),
        }
        for name, (args, written) in cases.items():
            with t.subTest(name):
                source = a_closed_two_list_source(t)
                listed = source / 'a-list.md'

                with locked_during_a_write(source, listed):
                    _, err, code = run_on(source, *args)

                text = listed.read_text(encoding='utf-8')
                t.assertEqual((err, code), ('', 0))
                t.assertIn(written, text)
                t.assertIn('A task of another writer', text)

    def test_read_commands(t) -> None:
        """A read command answers while another process holds the lock."""
        source = a_closed_two_list_source(t)
        run_on(source, 'task', 'ts01ab', 'done')
        commands = [
            ['view'],
            ['task', 'tm01ab', 'show'],
            ['task', 'cl01ab', 'history'],
            ['completed'],
        ]
        for args in commands:
            with t.subTest(args[-1]):
                free = run_on(source, *args)

                with locked(source):
                    ret = run_on(source, *args)

                t.assertEqual(ret, free)
                t.assertEqual(ret[1:], ('', 0))


@contextmanager
def locked(source: Path) -> Iterator[None]:
    """Hold the lock on `source`, as another process does."""
    descriptor = os_open(source, O_RDONLY)
    flock(descriptor, LOCK_EX)
    try:
        yield
    finally:
        close(descriptor)


@contextmanager
def locked_during_a_write(source: Path, listed: Path) -> Iterator[None]:
    """Hold the lock for a command that read `listed`, and writes it soon.

    The write frees the lock, inside the wait of the command under test.
    """
    descriptor = os_open(source, O_RDONLY)
    flock(descriptor, LOCK_EX)
    text = listed.read_text(encoding='utf-8')

    def write() -> None:
        listed.write_text(text + OTHER_LINE, encoding='utf-8')
        close(descriptor)

    writer = Timer(SHORT, write)
    writer.start()
    try:
        yield
    finally:
        writer.join()
