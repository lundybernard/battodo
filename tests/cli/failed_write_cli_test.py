"""CLI tests for a write of a list that fails: the old file stays whole.

Each test compares the whole output and every file of the source. A
temporary file that a failed write leaves behind shows in that comparison.
"""

from pathlib import Path
from typing import Any
from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.sources import file_texts

from .cli_runner import run_cli
from .move_failure_cli_test import (
    SOURCE_FILES,
    a_two_list_source,
    make_read_only,
    no_room,
)

# A title with one byte that is not UTF-8, as the command line decodes it.
BAD_TITLE = 'caf\udce9'


class FailedWriteTests(TestCase):
    """CLI tests for each command whose write of a list fails."""

    maxDiff = None

    def test_no_room(t) -> None:
        """A source that runs out of room keeps each file."""
        cases = {
            'add': ['list', 'a-list', 'add', 'A new task'],
            'done': ['task', 'ts01ab', 'done'],
            'update': ['task', 'ts01ab', 'update', '-p', '2'],
            'backfill': ['backfill'],
        }
        for name, args in cases.items():
            with t.subTest(name):
                source = a_two_list_source(t)

                with no_room():
                    ret = run_on(source, *args)

                # The journal is the first file that a command writes.
                journal = source / '.journal' / 'log.jsonl'
                message = f"[Errno 27] File too large: '{journal}'\n"
                t.assertEqual(ret, ('', message, 1))
                t.assertEqual(file_texts(source), SOURCE_FILES)

    def test_bad_title(t) -> None:
        """A list keeps its text when the new text cannot be encoded."""
        # Each case: the command, the list it writes first, and the place
        # of the bad character in the new text of that list.
        cases = {
            'add': (['list', 'a-list', 'add', BAD_TITLE], 'a-list', 201),
            'update': (
                ['task', 'ts01ab', 'update', '--title', BAD_TITLE],
                'a-list',
                28,
            ),
            'a move': (
                [
                    'task',
                    'tm01ab',
                    'update',
                    '--title',
                    BAD_TITLE,
                    '--list',
                    'b-list',
                ],
                'b-list',
                71,
            ),
        }
        for name, (args, list_name, position) in cases.items():
            with t.subTest(name):
                source = a_two_list_source(t)

                ret = run_on(source, *args)

                message = (
                    f"cannot write '{source / list_name}.md': 'utf-8' codec "
                    f"can't encode character '\\udce9' in position {position}:"
                    ' surrogates not allowed\n'
                )
                t.assertEqual(file_texts(source), SOURCE_FILES)
                t.assertEqual(ret, ('', message, 1))

    def test_read_only_source(t) -> None:
        """A source that takes no new file refuses the write of a list."""
        source = a_two_list_source(t)
        make_read_only(t, source)

        ret = run_on(source, 'task', 'ts01ab', 'update', '-p', '2')

        listed = source / 'a-list.md'
        message = f"[Errno 13] Permission denied: '{listed}'\n"
        t.assertEqual(file_texts(source), SOURCE_FILES)
        t.assertEqual(ret, ('', message, 1))

    def test_no_room_for_list(t) -> None:
        """A list with no room takes the journal and the log back."""
        source = a_two_list_source(t)
        listed = source / 'a-list.md'
        # The list alone is longer than the room.
        description = '      A line of a long description.\n' * 100
        listed.write_text(
            SOURCE_FILES['a-list.md'] + description, encoding='utf-8'
        )
        before = file_texts(source)

        with no_room(2000):
            ret = run_on(source, 'task', 'ts01ab', 'done')

        message = f"[Errno 27] File too large: '{listed}'\n"
        t.assertEqual(ret, ('', message, 1))
        t.assertEqual(file_texts(source), before | {'completed.md': ''})


def run_on(source: Path, *args: str) -> tuple[str, str, Any]:
    """The stdout, the stderr and the exit code of `btodo` on `source`."""
    return run_cli([*args], {SOURCE_VAR: str(source)})
