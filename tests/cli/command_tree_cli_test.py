"""CLI tests for the tree of commands: a noun, its object, then the command."""

from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import file_texts

from .cli_runner import run_cli
from .move_failure_cli_test import a_two_list_source

NO_COMMAND = 'the following arguments are required: <command>'


class CommandTreeTests(TestCase):
    """CLI tests for the form of a command line."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_two_list_source(t)
        t.env = {SOURCE_VAR: str(t.source)}

    def test_lines(t) -> None:
        """Each command acts on the object that its noun names."""
        clock = t.enterContext(patch(CLOCK, autospec=True))
        clock.now.return_value = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
        utc_now = t.enterContext(
            patch('battodo.journal._utc_now', autospec=True)
        )
        utc_now.return_value = '2026-08-05T17:30:00.000000+00:00'
        new_task_id = t.enterContext(
            patch('battodo.lists.new_task_id', autospec=True)
        )
        new_task_id.side_effect = ['nw01ab', 'nw02ab']
        a_list, b_list = t.source / 'a-list.md', t.source / 'b-list.md'
        # Each line runs on the lists that the lines before it leave.
        lines = [
            (
                ['task', 'ts01ab', 'note', 'A note'],
                f'- [ ] A task that stays [P:1] [ID:ts01ab]\n{a_list}\n',
            ),
            (
                ['task', 'ts01ab', 'update', '-p', '4'],
                f'- [ ] A task that stays [P:4] [ID:ts01ab]\n{a_list}\n',
            ),
            (
                ['task', 'ts01ab', 'add', 'A new step', '--loe', '2'],
                f'  - [ ] A new step [LOE:2] [ID:nw01ab]\n{a_list}\n',
            ),
            (
                ['task', 'ts01ab', 'show'],
                (
                    'A task that stays\n  list  a-list\n  id    ts01ab\n'
                    '  rank  4.0\n  P     4.0\n  subtasks\n'
                    '    [ ] A new step [LOE:2] [ID:nw01ab]\n'
                ),
            ),
            (
                ['list', 'b-list', 'add', 'A new task', '-p', '3'],
                (
                    '- [ ] A new task [P:3] [ADDED:2026-08-05] [ID:nw02ab]\n'
                    f'{b_list}\n'
                ),
            ),
            (
                ['task', 'nw02ab', 'done'],
                '2026-08-05 | b-list | DONE | A new task [P:3]\n',
            ),
            (
                ['task', 'ts01ab', 'history'],
                (
                    'A task that stays [ID:ts01ab]\n'
                    '  2026-08-05  TaskAnnotated\n'
                    '    note=A note\n'
                ),
            ),
        ]

        for line, expected in lines:
            with t.subTest(' '.join(line)):
                ret = run_cli(line, t.env)
                t.assertEqual(ret, (expected, '', 0))

    def test_usage_errors(t) -> None:
        """A line of another form writes nothing: exit 2."""
        cases = [
            (['task', 'ts01ab'], NO_COMMAND),
            (['list', 'a-list'], NO_COMMAND),
            # The noun comes first.
            (['show', 'ts01ab'], "invalid choice: 'show'"),
            (['history', 'ts01ab'], "invalid choice: 'history'"),
            (['update', 'ts01ab', '-p', '4'], "invalid choice: 'update'"),
            (['done', 'ts01ab'], "invalid choice: 'done'"),
            (['note', 'ts01ab', 'A note'], "invalid choice: 'note'"),
            (['add', 'a-list', 'A new task'], "invalid choice: 'add'"),
            # The object comes before the command.
            (['task', 'done', 'ts01ab'], "invalid choice: 'ts01ab'"),
            # A subtask carries no priority.
            (
                ['task', 'ts01ab', 'add', 'A step', '-p', '3'],
                'unrecognized arguments: -p',
            ),
        ]
        before = file_texts(t.source)

        for line, refusal in cases:
            with t.subTest(' '.join(line)):
                out, err, code = run_cli(line, t.env)

                t.assertEqual((out, code), ('', 2))
                t.assertIn(refusal, err)
                t.assertEqual(file_texts(t.source), before)
