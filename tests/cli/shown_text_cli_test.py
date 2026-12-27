"""CLI tests for a stored text whose characters the output replaces."""

from unittest import TestCase

from .failed_write_cli_test import run_on
from .journal_read_cli_test import an_imported_source


class ShownTextTests(TestCase):
    """CLI tests for the title of a task in the text output."""

    def test_marks_and_selectors(t) -> None:
        """A selector counts in a row of marks, as each other mark does."""
        title = 'title\u0301\U000e0100\u0301\U000e0100\u0301'
        stored = f'# A list\n\n## Open\n\n- [ ] {title} [ID:st01ab]\n'
        source = an_imported_source(t, stored=stored)

        out, err, code = run_on(source, 'task', 'st01ab', 'show')

        t.assertEqual((err, code), ('', 0))
        first, *_ = out.splitlines()
        t.assertEqual(first, 'title\u0301\ufffd\u0301\ufffd\ufffd')
