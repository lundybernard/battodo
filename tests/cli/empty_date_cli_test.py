"""CLI tests for a close, an update and a note with an empty date.

The CLI reports each error as text, so the test compares the whole
output and the exit code.
"""

from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.sources import held, source_dir, write

from .cli_runner import run_cli
from .reopen_record_cli_test import cli_done


class EmptyDateTests(TestCase):
    """CLI tests for `--date ''` of `done`, `update` and `note`."""

    maxDiff = None

    def test_update_refusal(t) -> None:
        """An empty date is refused, not read as no date."""
        source = source_dir(t)
        write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
        before = held(source)

        ret = run_cli(
            ['task', 'ta01ab', 'update', '--note', 'A note', '--date', ''],
            {SOURCE_VAR: str(source)},
        )

        refusal = "change date must be an ISO date, not ''\n"
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)

    def test_note_refusal(t) -> None:
        """An empty date is refused, not read as no date."""
        source = source_dir(t)
        write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
        before = held(source)

        ret = run_cli(
            ['task', 'ta01ab', 'note', 'A note', '--date', ''],
            {SOURCE_VAR: str(source)},
        )

        refusal = "note date must be an ISO date, not ''\n"
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)

    def test_refusal(t) -> None:
        """An empty date is refused, not read as the day of the clock."""
        source = source_dir(t)
        write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
        before = held(source)

        ret = cli_done(source, 'ta01ab', '--date', '')

        refusal = "completion date must be an ISO date, not ''\n"
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)
