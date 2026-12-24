"""CLI tests for how far a close reaches, and for the change it records.

Each test closes one task with `done` on a given day. It compares the
whole output and the whole text of the list. The test of a repeating
task also compares the delta of the event.
"""

from json import dumps
from unittest import TestCase

from battodo.journal import Journal
from tests.integration.lists_test import write
from tests.sources import source_dir

from .reopen_record_cli_test import cli_done


class DoneCascadeTests(TestCase):
    """CLI tests for `done` on a step and on a repeating task."""

    maxDiff = None

    def test_open_siblings(t) -> None:
        """The deepest open sibling stops the cascade.

        Each task above the step has another open child.
        """
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A chore [P:1] [ID:ch01ab]',
            '  - [ ] An open step [ID:os01ab]',
            '  - [ ] An outer step [ID:ou01ab]',
            '    - [ ] An open inner step [ID:oi01ab]',
            '    - [ ] An inner step [ID:in01ab]',
        )

        ret = cli_done(source, 'in01ab', '--date', '2026-08-05')

        closed = 'A chore > An outer step > An inner step'
        t.assertEqual(ret, (f'2026-08-05 | a-list | DONE | {closed}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [P:1] [ID:ch01ab]\n'
            '  - [ ] An open step [ID:os01ab]\n'
            '  - [ ] An outer step [ID:ou01ab]\n'
            '    - [ ] An open inner step [ID:oi01ab]\n'
            '    - [x] An inner step [ID:in01ab]\n',
        )

    def test_repeating_task(t) -> None:
        """The delta holds the done first, then each field gained."""
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A chore [REPEAT:7d] [ID:ch01ab]')

        ret = cli_done(source, 'ch01ab', '--date', '2026-08-05')

        # As JSON text, because two equal dicts can differ in their order.
        delta = dumps(Journal(source).events[-1]['payload']['delta'])
        closed = 'A chore [REPEAT:7d]'
        t.assertEqual(ret, (f'2026-08-05 | a-list | DONE | {closed}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [REPEAT:7d] [ID:ch01ab] [DUE:2026-08-12] '
            '[ADDED:2026-08-05]\n',
        )
        t.assertEqual(
            delta,
            '{"done": [false, true], "DUE": [null, "2026-08-12"], '
            '"ADDED": [null, "2026-08-05"]}',
        )
