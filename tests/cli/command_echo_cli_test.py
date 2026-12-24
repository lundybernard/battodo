"""CLI tests for what a task command prints.

Each test compares the whole output and the exit code.
"""

from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.integration.lists_test import write
from tests.integration.mutate.samples import an_id_choice
from tests.integration.refusal_order_test import held
from tests.sources import source_dir

from .cli_runner import run_cli
from .reopen_record_cli_test import cli_done


class CommandEchoTests(TestCase):
    """CLI tests for the output of `add`, `note` and `done`."""

    maxDiff = None

    def test_empty_parent(t) -> None:
        """An empty parent is an empty selector, not a parent left out.

        It is refused, and no top-level task is added.
        """
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A task [ID:ta01ab]',
            '- [ ] A twin [ID:tw01ab]',
        )
        before = held(source)

        ret = run_cli(
            ['add', 'a-list', 'A step', '--parent', ''],
            {SOURCE_VAR: str(source)},
        )

        refusal = (
            "selector '' is empty: name a task by its [ID:] value, "
            'or by a part of its title\n'
        )
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)

    def test_new_id_of_a_noted_task(t) -> None:
        """The line of a noted task holds the id that the note gives it."""
        an_id_choice(t).side_effect = 'ni01ab'
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A task with no id')

        ret = run_cli(
            ['note', 'no id', 'a note'],
            {SOURCE_VAR: str(source)},
        )

        line = '- [ ] A task with no id [ID:ni01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )

    def test_each_close(t) -> None:
        """The close of the only step closes its chore: a line for each."""
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A chore [ID:ch01ab]',
            '  - [ ] Its only step [ID:st01ab]',
        )

        ret = cli_done(source, 'st01ab', '--date', '2026-08-05')

        echo = (
            '2026-08-05 | a-list | DONE | A chore > Its only step\n'
            '2026-08-05 | a-list | DONE | A chore\n'
        )
        t.assertEqual(ret, (echo, '', 0))
