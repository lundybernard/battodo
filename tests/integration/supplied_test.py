"""Contract tests for SuppliedEdit."""

from unittest import TestCase

from battodo.supplied import SuppliedEdit

from .mutate.samples import TODAY


class SuppliedEditTests(TestCase):
    """Contract tests for battodo.supplied.SuppliedEdit."""

    def setUp(t) -> None:
        t.se = SuppliedEdit(
            {'P': '5', 'DUE': '20260901'},
            'A new title',
            'A new line.',
            TODAY,
            list_name=None,
        )

    def test_changed(t) -> None:
        with t.subTest('each value read, a due date in ISO form'):
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5', 'DUE': '2026-09-01'})

        with t.subTest('a repeat of None clears the field'):
            t.se._raw_fields = {'P': '5', 'REPEAT': 'None'}
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5', 'REPEAT': None})

        with t.subTest('a due date and tags of None clear each field'):
            t.se._raw_fields = {'P': '5', 'DUE': 'None', 'TAGS': 'None'}
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5', 'DUE': None, 'TAGS': None})

        with t.subTest('a value that does not read'):
            t.se._raw_fields = {'DUE': 'x'}

            with t.assertRaises(ValueError) as caught:
                _ = t.se.changed

            t.assertEqual(
                str(caught.exception), "DUE must be an ISO date, not 'x'"
            )

    def test_checked_title(t) -> None:
        with t.subTest('the named title'):
            ret = t.se.checked_title
            t.assertEqual(ret, 'A new title')

        with t.subTest('none, where none is named'):
            t.se._raw_title = None
            ret = t.se.checked_title
            t.assertIsNone(ret)

    def test_checked_description(t) -> None:
        with t.subTest('the named description, its lines read'):
            ret = t.se.checked_description
            t.assertEqual(ret, ['A new line.'])

        with t.subTest('None clears, as an empty description does'):
            t.se._raw_description = 'None'
            ret = t.se.checked_description
            t.assertEqual(ret, [])

        with t.subTest('none, where none is named'):
            t.se._raw_description = None
            ret = t.se.checked_description
            t.assertIsNone(ret)

    def test_refuse_nested(t) -> None:
        with t.subTest('a field a subtask carries'):
            t.se._raw_fields = {'DUE': '2026-09-01', 'REPEAT': '7d'}
            t.se.refuse_nested('A subtask')

        with t.subTest('a field only the top-level task carries'):
            t.se._raw_fields = {'P': '5'}

            with t.assertRaisesRegex(ValueError, 'P belongs to the top-level'):
                t.se.refuse_nested('A subtask')
