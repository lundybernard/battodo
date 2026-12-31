"""Behavioral tests for a note: its refusals and its day, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import annotate_item
from battodo.selector import SelectionError
from tests.environment import configured
from tests.samples import TODAY_MORNING, a_source
from tests.sources import held


class AnnotateItemTests(TestCase):
    """Behavioral tests for battodo.lib.annotate_item."""

    def setUp(t) -> None:
        t.source = a_source(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def test_refusals(t) -> None:
        # Each case: the inputs, the error, the message.
        refused: dict[str, tuple[dict[str, Any], type[Exception], str]] = {
            'a note that carries nothing, before the selector': (
                {'selector': 'nothing'},
                ValueError,
                'nothing to note: give a note or an attribute',
            ),
            'a selector that names no open task': (
                {'selector': 'nothing', 'text': 'A note'},
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a day that does not read': (
                {'selector': 'ta01ab', 'text': 'A note', 'date': 'x'},
                ValueError,
                "note date must be an ISO date, not 'x'",
            ),
            'a day alone, which notes nothing': (
                {'selector': 'ta01ab', 'date': '2026-07-22'},
                ValueError,
                'nothing to note: give a note or an attribute',
            ),
        }
        for name, (inputs, error, message) in refused.items():
            with t.subTest(name):
                before = held(t.source)

                with t.assertRaises(error) as caught:
                    annotate_item(
                        t.conf, TODAY_MORNING, front_end='cli', **inputs
                    )

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(t.source), before)

    def test_day(t) -> None:
        """The event records the given day, and no day where none is given."""
        cases = {
            'a day before the add of the task': ('2026-06-22', '2026-06-22'),
            'a day in the future': ('2027-01-04', '2027-01-04'),
            'a day in another ISO form': ('20260722', '2026-07-22'),
        }
        for name, (given, recorded) in cases.items():
            with t.subTest(name):
                payload = t.noted(text='A note', date=given)
                t.assertEqual(payload['date'], recorded)

        with t.subTest('no day'):
            payload = t.noted(text='A note')
            t.assertNotIn('date', payload)

    def test_attribute_named_date(t) -> None:
        """A user's own key stays an attribute, and is never the day."""
        with t.subTest('beside a day'):
            payload = t.noted(attrs='date=A user value', date='2026-07-22')

            t.assertEqual(payload['attrs'], {'date': 'A user value'})
            t.assertEqual(payload['date'], '2026-07-22')

        with t.subTest('without a day'):
            payload = t.noted(attrs='date=A user value')

            t.assertEqual(payload['attrs'], {'date': 'A user value'})
            t.assertNotIn('date', payload)

    def noted(t, **inputs: Any) -> dict[str, Any]:
        """The payload of the last event, after a note with `inputs`."""
        annotate_item(
            t.conf, TODAY_MORNING, front_end='cli', selector='ta01ab', **inputs
        )
        payload: dict[str, Any] = Journal(t.source).events[-1]['payload']
        return payload
