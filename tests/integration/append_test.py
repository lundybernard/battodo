"""Contract tests for an append that fails part way, against real files."""

from unittest import TestCase

from battodo.journal import Event, Journal
from tests.cli.move_failure_cli_test import no_room
from tests.sources import source_dir


class FailedAppendTests(TestCase):
    """Contract tests for a file that has no room for the whole append."""

    def test_journal(t) -> None:
        journal = Journal(source_dir(t))
        event = Event('TaskAnnotated', 'task/ta01ab', {'attrs': {}})
        journal.extend([event], actor='agent', source_file='a-list.md')
        before = journal.path.read_bytes()

        with (
            no_room(len(before) + 10),
            t.assertRaises(OSError) as caught,
        ):
            journal.extend([event], actor='agent', source_file='a-list.md')

        t.assertEqual(journal.path.read_bytes(), before)
        t.assertEqual(
            str(caught.exception),
            f"[Errno 27] File too large: '{journal.path}'",
        )
