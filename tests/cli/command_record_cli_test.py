"""CLI tests for what a task command records besides its new values.

Each test runs one command. It compares the whole output, the whole text
of the list and the record in the journal.
"""

from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.integration.lists_test import write
from tests.integration.mutate.samples import an_id_choice
from tests.sources import source_dir

from .cli_runner import run_cli
from .close_record_cli_test import records
from .empty_input_cli_test import last_delta
from .reopen_line_cli_test import a_closed_source, cli_update


class CommandRecordTests(TestCase):
    """CLI tests for the record of `add`, `note` and `update`."""

    maxDiff = None

    def test_description_of_a_new_subtask(t) -> None:
        """A new subtask keeps the order of its description lines."""
        an_id_choice(t).side_effect = 'ns01ab'
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A chore [ID:ch01ab]')

        ret = run_cli(
            [
                'add',
                'a-list',
                'A step',
                '--parent',
                'ch01ab',
                '--description',
                'A first line.\nA second line.',
            ],
            {SOURCE_VAR: str(source)},
        )

        line = '  - [ ] A step [ID:ns01ab]'
        step = (
            '{"delta": {"ID": [null, "ns01ab"]}, '
            '"snapshot": {"title": "A step", "done": false, '
            '"fields": {"ID": "ns01ab"}, '
            '"description": "A first line.\\nA second line.", '
            '"list": "a-list"}, "parent": "ch01ab"}'
        )
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n- [ ] A chore [ID:ch01ab]\n{line}\n'
            '        A first line.\n        A second line.\n',
        )
        t.assertEqual(records(source), [('TaskAdded', 'task/ns01ab', step)])

    def test_ancestry_of_a_noted_step(t) -> None:
        """The note of a step records the path from its top-level task."""
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A chore [ID:ch01ab]',
            '  - [ ] A step [ID:st01ab]',
        )

        ret = run_cli(
            ['note', 'st01ab', 'a note'],
            {SOURCE_VAR: str(source)},
        )

        line = '  - [ ] A step [ID:st01ab]'
        note = (
            '{"snapshot": {"title": "A step", "done": false, '
            '"fields": {"ID": "st01ab"}, "list": "a-list"}, '
            '"ancestry": "A chore > A step", "attrs": {"note": "a note"}}'
        )
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n- [ ] A chore [ID:ch01ab]\n{line}\n',
        )
        t.assertEqual(
            records(source), [('TaskAnnotated', 'task/st01ab', note)]
        )

    def test_new_id_of_an_updated_task(t) -> None:
        """The new id of a task stands after the change in the delta."""
        an_id_choice(t).side_effect = 'ni01ab'
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A task with no id')

        ret = cli_update(source, 'no id', '-p', '2')

        line = '- [ ] A task with no id [P:2] [ID:ni01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )
        t.assertEqual(
            last_delta(source), '{"P": [null, "2"], "ID": [null, "ni01ab"]}'
        )

    def test_delta_of_a_reopen(t) -> None:
        """The opening of a task stands after the change in the delta."""
        source = a_closed_source(t, 'A closed task', {'ID': 'cl01ab'})
        path = source / 'a-list.md'

        ret = cli_update(source, 'cl01ab', '-p', '2')

        line = '- [ ] A closed task [ID:cl01ab] [P:2]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            f'- [ ] A task that stays [P:1] [ID:ts01ab]\n{line}\n',
        )
        t.assertEqual(
            last_delta(source), '{"P": [null, "2"], "done": [true, false]}'
        )
