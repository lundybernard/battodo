"""Contract tests for what a read of one item takes from the clock."""

from datetime import datetime
from typing import Any
from unittest import TestCase

from battodo.lib import get_item
from battodo.present import ItemView
from tests.behavioral.command_clock_test import EAST, WEST
from tests.environment import configured
from tests.sources import source_dir, write


class GetItemClockTests(TestCase):
    """Contract tests for the day of a call of battodo.lib.get_item."""

    maxDiff = None

    def test_day_of_a_rank(t) -> None:
        """An item is ranked on the local day of the clock."""
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A dated task [P:4] [DUE:2026-08-06] [ID:ta01ab]',
        )
        conf: Any = configured({'source_dir': str(source)})
        # Each case: the clock, the rank on its local day. The UTC day of
        # each clock is the local day of the other.
        cases = {
            'late in the evening, behind UTC: the day before the due date': (
                datetime(2026, 8, 5, 20, 30, tzinfo=WEST),
                '7.4',
            ),
            'early in the morning, ahead of UTC: the due date': (
                datetime(2026, 8, 6, 7, 30, tzinfo=EAST),
                '8.0',
            ),
        }
        for name, (now, rank) in cases.items():
            with t.subTest(name):
                item = get_item(conf, now, selector='ta01ab')
                ret = ItemView(item).text

                t.assertEqual(
                    ret,
                    'A dated task\n'
                    '  list  a-list\n'
                    '  id    ta01ab\n'
                    f'  rank  {rank}\n'
                    '  P     4.0\n'
                    '  DUE   2026-08-06',
                )
