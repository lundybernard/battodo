"""CLI tests for an update with an empty list name.

The CLI reports each error as text, so each test compares the whole
output and the exit code.
"""

from pathlib import Path
from unittest import TestCase

from tests.integration.lists_test import write
from tests.integration.mutate.events import (
    a_step_close,
    a_task_close,
    journal_events,
)
from tests.sources import source_dir

from .reopen_line_cli_test import cli_update


class EmptyListNameTests(TestCase):
    """CLI tests for `update --list ''`, on an open and a closed task."""

    maxDiff = None

    def test_open_task(t) -> None:
        """An empty name alone is refused as the name of no list."""
        cases = {
            'a top-level task: refused for the name': 'ts01ab',
            'a subtask: refused for the name': 'os01ab',
        }
        for name, task_id in cases.items():
            with t.subTest(name):
                source = a_mixed_source(t)

                ret = cli_update(source, task_id, '--list', '')

                refusal = f"no list named '' in {source}; available: a-list\n"
                t.assertEqual(ret, ('', refusal, 1))

    def test_subtask(t) -> None:
        """An empty name is refused as a move of a subtask."""
        # Each case: the arguments of the update, the title of the step.
        cases = {
            'an open step that also takes a date: refused as a subtask': (
                ['os01ab', '--due', '2026-09-01'],
                'An open step',
            ),
            'a closed step: refused as a subtask': (
                ['cs01ab'],
                'A closed step',
            ),
        }
        for name, (args, title) in cases.items():
            with t.subTest(name):
                source = a_mixed_source(t)

                ret = cli_update(source, *args, '--list', '')

                refusal = (
                    f"'{title}' is a subtask: --list moves a top-level "
                    'task, and its subtasks with it\n'
                )
                t.assertEqual(ret, ('', refusal, 1))

    def test_closed_task(t) -> None:
        """An empty name is ignored: the task reopens in its own list."""
        source = a_mixed_source(t)

        ret = cli_update(source, 'cl01ab', '--list', '')

        line = '- [ ] A closed task [P:2] [ID:cl01ab]'
        t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))


def a_mixed_source(t: TestCase) -> Path:
    """A source with a task and a step of each kind, open and closed."""
    source = source_dir(t)
    write(
        source,
        'a-list',
        '- [ ] A task that stays [P:1] [ID:ts01ab]',
        '  - [ ] An open step [ID:os01ab]',
        '  - [x] A closed step [ID:cs01ab]',
    )
    journal_events(
        source,
        a_step_close('cs01ab'),
        a_task_close('cl01ab', 'A closed task', {'P': '2'}),
    )
    return source
