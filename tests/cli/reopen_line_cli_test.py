"""CLI tests for the line that `update` prints for a closed task.

The CLI reports each error as text, so each test compares the whole
output and the exit code.
"""

from pathlib import Path
from typing import Any
from unittest import TestCase

from tests.integration.lists_test import source_dir, write
from tests.integration.mutate_test import a_task_close, journal_events

from .cli_runner import run_cli


class ReopenLineTests(TestCase):
    """CLI tests for `update` on a closed task: the line it prints."""

    maxDiff = None

    def test_recorded_line(t) -> None:
        """A task opens on its recorded line, with the id of its stream.

        The line takes the values that the update names.
        """
        # Each case: the recorded title and fields, the options of the
        # update, the line as written.
        cases: dict[str, tuple[str, dict[str, str], list[str], str]] = {
            'no recorded id: the id of the stream goes last': (
                'A closed task',
                {'P': '2'},
                [],
                '- [ ] A closed task [P:2] [ID:cl01ab]',
            ),
            'an empty recorded id: the id of the stream takes its place': (
                'A closed task',
                {'ID': '', 'P': '2'},
                [],
                '- [ ] A closed task [ID:cl01ab] [P:2]',
            ),
            'an empty recorded title: both spaces stay': (
                '',
                {'P': '2'},
                [],
                '- [ ]  [P:2] [ID:cl01ab]',
            ),
            'a field in the new title stays beside the written one': (
                'A closed task',
                {'P': '2'},
                ['-p', '5', '--title', 'A new title [P:3] of the task'],
                '- [ ] A new title [P:3] of the task [P:5] [ID:cl01ab]',
            ),
        }
        for name, (title, fields, options, line) in cases.items():
            with t.subTest(name):
                source = a_closed_source(t, title, fields)

                ret = cli_update(source, 'cl01ab', *options)

                t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))


def a_closed_source(t: TestCase, title: str, fields: dict[str, str]) -> Path:
    """A source whose journal closes the task cl01ab of `a-list`."""
    source = source_dir(t)
    write(source, 'a-list', '- [ ] A task that stays [P:1] [ID:ts01ab]')
    journal_events(source, a_task_close('cl01ab', title, fields))
    return source


def cli_update(source: Path, *args: str) -> tuple[str, str, Any]:
    """The stdout, the stderr and the exit code of `btodo update`."""
    return run_cli(['update', *args], {'BATTODO_VIEW_SOURCE_DIR': str(source)})
