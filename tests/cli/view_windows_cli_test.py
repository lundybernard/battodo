"""CLI tests for the borders of the windows that `view` reads.

Each case runs `view` at one instant, and reads whether the category of
the windows is active and whether its list shows. `view_cli_test` holds
the other rules of the schedule.
"""

from datetime import datetime
from json import loads
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ

from .cli_runner import run_cli

DATA = Path(__file__).parent / 'data'
ENV = {
    'BATTODO_CONFIG_FILE': str(DATA / 'battodo.toml'),
    'BATTODO_VIEW_SOURCE_DIR': str(DATA / 'todo'),
    'BATTODO_VIEW_WINDOWS': (
        'chores=tue-thu 9-12, sat 10-21, mon 14-16, fri 14-16, sun 14-16'
    ),
}


class ViewWindowsTests(TestCase):
    """CLI tests for the windows of the `view` command."""

    def setUp(t) -> None:
        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)

    def test_borders(t) -> None:
        # 2026-08-03 is a Monday.
        cases = {
            'the hour before the first: shut': ('2026-08-05T08:59', False),
            'the first hour: open': ('2026-08-05T09:00', True),
            'the last hour: open': ('2026-08-05T11:59', True),
            'the end hour: shut': ('2026-08-05T12:00', False),
            'the day before the first: shut': ('2026-08-03T10:00', False),
            'the first day: open': ('2026-08-04T10:00', True),
            'the last day: open': ('2026-08-06T10:00', True),
            'the day after the last: shut': ('2026-08-07T10:00', False),
            'the second window: open': ('2026-08-08T10:00', True),
            'a Monday window: open': ('2026-08-03T14:00', True),
            'a Friday window: open': ('2026-08-07T14:00', True),
            'a Sunday window: open': ('2026-08-09T14:00', True),
            # Saturday evening in Los Angeles is Sunday in UTC.
            'the day of the configured zone: open': ('2026-08-08T20:30', True),
        }

        for name, (instant, expected) in cases.items():
            with t.subTest(name):
                now = datetime.fromisoformat(instant).replace(tzinfo=TZ)
                t.datetime.now.side_effect = now.astimezone

                out, err, code = run_cli(['view', '--format', 'json'], ENV)

                t.assertEqual((err, code), ('', 0))
                view = loads(out)
                shown = {category['name'] for category in view['categories']}
                t.assertEqual('chores' in view['active'], expected)
                t.assertEqual('chores' in shown, expected)
