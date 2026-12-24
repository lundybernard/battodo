"""CLI tests for the refusal of `update --with-subtasks` on an open task.

Each command holds a second fault, and `--with-subtasks` is refused first.
Each test compares the whole output, the exit code and every file of the
source.
"""

from unittest import TestCase

from tests.integration.lists_test import write
from tests.integration.refusal_order_test import held
from tests.sources import source_dir

from .reopen_line_cli_test import cli_update


class SubtasksRefusalTests(TestCase):
    """CLI tests for the order of the refusals of `--with-subtasks`."""

    maxDiff = None

    def test_several_open_tasks(t) -> None:
        """The refusal comes before the one of a selector that names two."""
        source = source_dir(t)
        write(source, 'a-list', '- [ ] A task', '- [ ] A task too')
        before = held(source)

        ret = cli_update(source, 'A task', '--with-subtasks', '-p', '2')

        refusal = (
            "'A task' names an open task: --with-subtasks reopens a closed "
            'task and its subtasks\n'
        )
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)

    def test_open_step(t) -> None:
        """The refusal comes before the one of a change that a step refuses."""
        cases = {
            'a list: --with-subtasks is refused': ['--list', 'b-list'],
            'a priority: --with-subtasks is refused': ['-p', '2'],
        }
        for name, args in cases.items():
            with t.subTest(name):
                source = source_dir(t)
                write(source, 'a-list', '- [ ] A task', '  - [ ] A step')
                write(source, 'b-list', '- [ ] A task of the other list')
                before = held(source)

                ret = cli_update(source, 'A step', '--with-subtasks', *args)

                refusal = (
                    "'A step' names an open task: --with-subtasks reopens a "
                    'closed task and its subtasks\n'
                )
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(held(source), before)
