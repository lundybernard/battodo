"""Contract tests for SuppliedEdit."""

from unittest import TestCase

from battodo.repeat import RepeatError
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

        refused = {
            'a value that does not read': (
                {'DUE': 'x'},
                ValueError,
                "DUE must be an ISO date, not 'x'",
            ),
            'an empty due date, which is no clear': (
                {'DUE': ''},
                ValueError,
                "DUE must be an ISO date, not ''",
            ),
            'an empty repeat, which is no clear': (
                {'REPEAT': ''},
                RepeatError,
                "unrecognised REPEAT value: ''",
            ),
            'a priority of None, which is no clear': (
                {'P': 'None'},
                ValueError,
                "P must be a whole number, not 'None'",
            ),
        }
        for name, (fields, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                t.se._raw_fields = fields
                _ = t.se.changed

    def test_checked_title(t) -> None:
        with t.subTest('the named title'):
            ret = t.se.checked_title
            t.assertEqual(ret, 'A new title')

        with t.subTest('none, where none is named'):
            t.se._raw_title = None
            ret = t.se.checked_title
            t.assertIsNone(ret)

        with t.subTest('a title with a line break is refused'):
            t.se._raw_title = 'A new\ntitle'

            with t.assertRaisesRegex(ValueError, 'title must hold no line'):
                _ = t.se.checked_title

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

        with t.subTest('a line that reads as a task is refused'):
            t.se._raw_description = '- [ ] A task'

            with t.assertRaisesRegex(ValueError, 'reads as a task line'):
                _ = t.se.checked_description

    def test_refuse_nested(t) -> None:
        with t.subTest('a field a subtask carries'):
            t.se._raw_fields = {'DUE': '2026-09-01', 'REPEAT': '7d'}
            t.se.refuse_nested('A subtask')

        with t.subTest('a field only the top-level task carries'):
            t.se._raw_fields = {'P': '5'}

            with t.assertRaisesRegex(ValueError, 'P belongs to the top-level'):
                t.se.refuse_nested('A subtask')
