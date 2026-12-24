"""CLI tests for the inputs that `update` passes to its write.

Each test runs one `update`. It compares the whole output, the whole
text of the list and what the journal records.
"""

from json import dumps
from unittest import TestCase

from battodo.journal import Journal
from tests.integration.lists_test import write
from tests.integration.mutate.events import a_task_close, journal_events
from tests.sources import source_dir

from .empty_input_cli_test import last_delta
from .reopen_line_cli_test import a_closed_source, cli_update


class UpdateInputTests(TestCase):
    """CLI tests for `update` on an open task and on a closed one."""

    maxDiff = None

    def test_attributes_of_a_reopen(t) -> None:
        """A reopen records its attributes, and its note after them."""
        source = a_closed_source(t, 'A closed task', {})
        path = source / 'a-list.md'

        ret = cli_update(
            source, 'cl01ab', '--note', 'a note', '--attrs', 'cost=1'
        )

        # As JSON text, because two equal dicts can differ in their order.
        attrs = dumps(Journal(source).events[-1]['payload'].get('attrs'))
        line = '- [ ] A closed task [ID:cl01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            f'- [ ] A task that stays [P:1] [ID:ts01ab]\n{line}\n',
        )
        t.assertEqual(attrs, '{"cost": "1", "note": "a note"}')

    def test_order_of_new_fields(t) -> None:
        """Four new fields take one order, not the order of the options.

        The line and the delta have the same order.
        """
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A task [ID:ta01ab]')

        ret = cli_update(
            source,
            'ta01ab',
            '--tags',
            'a-tag',
            '--repeat',
            '7d',
            '--due',
            '2026-09-01',
            '--priority',
            '1',
        )

        delta = dumps(Journal(source).events[-1]['payload']['delta'])
        line = (
            '- [ ] A task [ID:ta01ab] [P:1] [DUE:2026-09-01] [REPEAT:7d] '
            '[TAGS:a-tag]'
        )
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )
        t.assertEqual(
            delta,
            '{"P": [null, "1"], "DUE": [null, "2026-09-01"], '
            '"REPEAT": [null, "7d"], "TAGS": [null, "a-tag"]}',
        )

    def test_order_of_a_clear(t) -> None:
        """The delta records a cleared field after each field that is set."""
        source = source_dir(t)
        path = write(
            source, 'a-list', '- [ ] A task [DUE:2026-09-01] [ID:ta01ab]'
        )

        ret = cli_update(source, 'ta01ab', '--due', 'None', '--tags', 'a-tag')

        delta = last_delta(source)
        line = '- [ ] A task [ID:ta01ab] [TAGS:a-tag]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )
        t.assertEqual(
            delta,
            '{"TAGS": [null, "a-tag"], "DUE": ["2026-09-01", null]}',
        )

    def test_open_task_first(t) -> None:
        """An open title that quotes the id of a closed task is updated.

        The closed task stays closed.
        """
        source = source_dir(t)
        path = write(
            source, 'a-list', '- [ ] A follow-up of ct01ab [ID:fu01ab]'
        )
        close = a_task_close('ct01ab', 'A closed task', {'ID': 'ct01ab'})
        journal_events(source, close)

        ret = cli_update(source, 'ct01ab', '--priority', '1')

        streams = [event['stream_id'] for event in Journal(source).events]
        line = '- [ ] A follow-up of ct01ab [ID:fu01ab] [P:1]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )
        t.assertEqual(streams, ['task/ct01ab', 'task/fu01ab'])
