"""Round-trip tests for the time of each event that a write records.

A replay sorts the events of a journal by time, so each new event is
later than every event before it.
"""

from json import loads
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from tests.environment import SOURCE_VAR

from .cli_runner import run_cli
from .damaged_journal_cli_test import CUT_LINE, RECORD

A_LIST = (
    '# Chores\n\n## Open\n\n'
    '- [ ] Clean the house [ID:aa11aa]\n'
    '  - [ ] Mop the floor [ID:bb22bb]\n'
)
# The time of RECORD, then each microsecond after it.
FIRST = '2026-08-04T17:30:00+00:00'
SECOND = '2026-08-04T17:30:00.000001+00:00'
THIRD = '2026-08-04T17:30:00.000002+00:00'
EARLIER = '2026-08-04T17:00:00+00:00'
LATER = '2026-08-04T18:00:00+00:00'


class EventOrderTests(TestCase):
    """Round-trip tests for `occurred_at` under a clock that a test sets."""

    def setUp(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        source = Path(tmp.name)
        (source / 'chores.md').write_text(A_LIST)
        t.log = source / '.journal' / 'log.jsonl'
        t.log.parent.mkdir()
        t.env = {SOURCE_VAR: str(source)}

        patcher = patch('battodo.journal._utc_now', autospec=True)
        t.utc_now = patcher.start()
        t.addCleanup(patcher.stop)

    def test_same_microsecond(t) -> None:
        events = [note(t, FIRST), note(t, FIRST), note(t, FIRST)]

        t.assertEqual(times(events), [FIRST, SECOND, THIRD])
        # The time of the record stays the time of the clock.
        t.assertEqual(
            [event['recorded_at'] for event in events],
            [FIRST, FIRST, FIRST],
        )

    def test_clock_goes_back(t) -> None:
        events = [note(t, FIRST), note(t, EARLIER), note(t, LATER)]
        t.assertEqual(times(events), [FIRST, SECOND, LATER])

    def test_one_command(t) -> None:
        t.utc_now.return_value = FIRST

        _, _, code = run_cli(['done', 'bb22bb'], t.env)

        t.assertEqual(code, 0)
        events = [loads(line) for line in t.log.read_text().splitlines()]
        t.assertEqual(
            [event['stream_id'] for event in events],
            ['task/bb22bb', 'task/aa11aa'],
        )
        t.assertEqual(times(events), [FIRST, SECOND])

    def test_latest_is_not_last(t) -> None:
        # The journal of an older btodo, written as the clock went back.
        journal = f'{RECORD}\n{RECORD.replace(FIRST, EARLIER)}\n'
        t.log.write_text(journal)

        event = note(t, FIRST)

        t.assertEqual(event['occurred_at'], SECOND)
        t.assertTrue(t.log.read_text().startswith(journal))

    def test_unreadable_last_line(t) -> None:
        t.log.write_text(f'{RECORD}\n{CUT_LINE}')
        event = note(t, FIRST)
        t.assertEqual(event['occurred_at'], SECOND)

    def test_no_latest(t) -> None:
        journals = {
            'an empty journal': '',
            'a record with no time': RECORD.replace('occurred_at', 'at'),
        }
        for name, journal in journals.items():
            with t.subTest(f'{name}: the event keeps its time'):
                t.log.write_text(journal)
                event = note(t, FIRST)
                t.assertEqual(event['occurred_at'], FIRST)

        with t.subTest('a journal that is not there: the event keeps it too'):
            t.log.unlink()
            event = note(t, FIRST)
            t.assertEqual(event['occurred_at'], FIRST)


def note(t: EventOrderTests, clock: str) -> dict[str, Any]:
    """The event that a note records when the clock reads `clock`."""
    t.utc_now.return_value = clock
    _, _, code = run_cli(['note', 'aa11aa', 'Dusty'], t.env)
    t.assertEqual(code, 0)
    return loads(t.log.read_text().splitlines()[-1])


def times(events: list[dict[str, Any]]) -> list[str]:
    """The time of each event."""
    return [event['occurred_at'] for event in events]
