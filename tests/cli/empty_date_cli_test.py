"""CLI tests for a close with an empty date.

The CLI reports each error as text, so the test compares the whole
output and the exit code.
"""

from unittest import TestCase

from tests.integration.lists_test import write
from tests.integration.refusal_order_test import held
from tests.sources import source_dir

from .reopen_record_cli_test import cli_done


class EmptyDateTests(TestCase):
    """CLI tests for `done --date ''`."""

    maxDiff = None

    def test_refusal(t) -> None:
        """An empty date is refused, not read as the day of the clock."""
        source = source_dir(t)
        write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
        before = held(source)

        ret = cli_done(source, 'ta01ab', '--date', '')

        refusal = "completion date must be an ISO date, not ''\n"
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)
