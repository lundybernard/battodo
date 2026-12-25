"""Behavioral tests for the read of a history, on a real journal."""

from typing import Any
from unittest import TestCase

from battodo.lib import get_history
from battodo.present import HistoryView
from tests.environment import NOW, configured
from tests.histories import history_source
from tests.journals import ENVELOPE, OLD_SHAPES, SNAPSHOT, write_journal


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
                'A task of three',
                "no task in the journal matches 'A task of three'",
            ),
            'the title of a child whose close an old journal holds': (
                'A scratched item',
                "no task in the journal matches 'A scratched item'",
            ),
            'a task with no stream': (
                'Legacy priority',
                "no task in the journal matches 'Legacy priority'",
            ),
            'an id in another case': (
                'AO01AB',
                "no task in the journal matches 'AO01AB'",
            ),
            'a part of several titles, each named': (
                'one of',
                (
                    "'one of' matches 3 tasks in the journal:\n"
                    'tr01ab  2026-10-01  A task renamed, one of three\n'
                    'ao01ab  2026-08-03  An added one of three\n'
                    'do01ab  2026-08-02  A delta one of three'
                ),
            ),
        }
        for name, (selector, message) in refused.items():
            with t.subTest(name):
                with t.assertRaises(ValueError) as caught:
                    get_history(conf, NOW, selector=selector)

                t.assertEqual(str(caught.exception), message)

    def test_old_records(t) -> None:
        """The history reads each shape of record that an older btodo wrote."""
        conf: Any = configured({'source_dir': str(t.dir)})
        header = 'A task [ID:aa11aa]'
        texts = {
            'the retired hash keys': header,
            'an instant with no fraction': header,
            'an add of the backfill, with no id': header,
            'an id in place of an empty one': header,
            'a close with no day and no ancestry': (
                f'{header}\n  2026-08-05  TaskCompleted'
            ),
            'a close that reschedules, with done true': (
                f'{header}\n  2026-08-05  TaskCompleted'
            ),
            'a scratch': f'{header}\n  2026-08-05  TaskScratched',
            'the close of a child on the stream of its parent': '[ID:aa11aa]',
            'a note with no delta': (
                f'{header}\n  2026-08-05  TaskAnnotated\n    note=A note'
            ),
            'a snapshot with no list': header,
            'a closed parent that holds a child with no id': (
                f'{header}\n  2026-08-05  TaskCompleted'
            ),
            'a bump, with its field': header,
        }
        # A record of today. The payload of a shape replaces this payload.
        payload = {'delta': {'P': ['3', '4']}, 'snapshot': SNAPSHOT}
        record = ENVELOPE | {'payload': payload}
        for name, shape in OLD_SHAPES.items():
            with t.subTest(name):
                write_journal(t.dir, [record | shape])

                history = get_history(conf, NOW, selector='aa11aa')
                ret = HistoryView(history).text

                t.assertEqual(ret, texts[name])
