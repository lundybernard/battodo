"""Behavioral tests for the refusals of a history, on a real journal."""

from typing import Any
from unittest import TestCase

from battodo.lib import get_history
from tests.environment import NOW, configured
from tests.histories import history_source


class GetHistoryTests(TestCase):
    """Behavioral tests for battodo.lib.get_history."""

    maxDiff = None

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_refusals(t) -> None:
        conf: Any = configured({'source_dir': str(t.dir)})
        # Each case: the selector, the message.
        refused = {
            'a title the task no longer carries': (
                'Renew the permit',
                "no task in the journal matches 'Renew the permit'",
            ),
            'the title of a child whose close an old journal holds': (
                'Buy nails',
                "no task in the journal matches 'Buy nails'",
            ),
            'a task with no stream': (
                'Legacy priority',
                "no task in the journal matches 'Legacy priority'",
            ),
            'an id in another case': (
                'QQ11RR',
                "no task in the journal matches 'QQ11RR'",
            ),
            'a part of several titles, each named': (
                'the',
                (
                    "'the' matches 3 tasks in the journal:\n"
                    'ab12cd  2026-10-01  Renew the parking permit\n'
                    'qq11rr  2026-08-03  Sweep the deck\n'
                    'zz99yy  2026-08-02  Water the plants'
                ),
            ),
        }
        for name, (selector, message) in refused.items():
            with t.subTest(name):
                with t.assertRaises(ValueError) as caught:
                    get_history(conf, NOW, selector=selector)

                t.assertEqual(str(caught.exception), message)
