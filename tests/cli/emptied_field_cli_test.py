"""CLI tests for the record of an update that empties a field.

The test compares the whole output, the text of the list and each event of
the journal.
"""

from unittest import TestCase

from tests.integration.lists_test import write
from tests.sources import source_dir

from .close_record_cli_test import records
from .reopen_line_cli_test import cli_update


class EmptiedFieldTests(TestCase):
    """CLI tests for `update` with an empty value for a field."""

    maxDiff = None

    def test_tags(t) -> None:
        """Empty tags stay on the line, and the delta records `""`."""
        source = source_dir(t)
        path = write(
            source, 'a-list', '- [ ] A task [P:1] [TAGS:a-tag] [ID:ta01ab]'
        )

        ret = cli_update(source, 'ta01ab', '--tags', '')

        line = '- [ ] A task [P:1] [TAGS:] [ID:ta01ab]'
        change = (
            '{"delta": {"TAGS": ["a-tag", ""]}, '
            '"snapshot": {"title": "A task", "done": false, '
            '"fields": {"P": "1", "TAGS": "a-tag", "ID": "ta01ab"}, '
            '"list": "a-list"}}'
        )
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )
        t.assertEqual(
            records(source), [('TaskUpdated', 'task/ta01ab', change)]
        )
