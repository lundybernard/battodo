from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

from ...tests.samples import TODAY
from ..fields import RefusalError, SuppliedFields

SRC = 'battodo.supplied.fields'


class SuppliedFieldsTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedFields."""

    def setUp(t) -> None:
        t.sf = SuppliedFields({'TAGS': 'a-tag', 'P': '3'}, TODAY)

    @patch.object(SuppliedFields, 'checked', new_callable=PropertyMock)
    def test_ordered(t, checked: PropertyMock) -> None:
        checked.return_value = {
            'TAGS': 'a-tag',
            'REPEAT': '7d',
            'DUE': '2026-09-01',
            'LOE': '2',
            'P': '3',
        }

        ret = t.sf.ordered

        # The fields as read, in SCHEMA.md order.
        in_order = [
            ('P', '3'),
            ('LOE', '2'),
            ('DUE', '2026-09-01'),
            ('REPEAT', '7d'),
            ('TAGS', 'a-tag'),
        ]
        t.assertEqual([*ret.items()], in_order)

    @patch.object(SuppliedFields, '_given', new_callable=PropertyMock)
    def test_checked(t, given: PropertyMock) -> None:
        with t.subTest('the supplied fields, each value as read'):
            given.return_value = {'P': '3'}
            ret = t.sf.checked
            t.assertEqual(ret, {'TAGS': 'a-tag', 'P': '3'})

        with t.subTest('a value read in another form replaces the given one'):
            given.reset_mock()
            t.sf._raw_fields = {'DUE': 'a due date', 'TAGS': 'a-tag'}
            given.return_value = {'DUE': '2026-09-01'}

            ret = t.sf.checked

            in_order = [('DUE', '2026-09-01'), ('TAGS', 'a-tag')]
            t.assertEqual([*ret.items()], in_order)

    @patch.object(SuppliedFields, '_read', new_callable=PropertyMock)
    def test__given(t, read: PropertyMock) -> None:
        cases = {
            'each value read, none where none is given': (
                {'P': '3', 'LOE': None, 'DUE': '2026-09-01', 'TAGS': None},
                {'P': '3', 'DUE': '2026-09-01'},
            ),
            'nothing given: nothing': (
                {'P': None, 'LOE': None, 'DUE': None, 'REPEAT': None},
                {},
            ),
        }
        for name, (found, expected) in cases.items():
            with t.subTest(name):
                read.reset_mock()
                read.return_value = found

                ret = t.sf._given

                t.assertEqual(ret, expected)

    @patch(f'{SRC}.PlainText', autospec=True)
    @patch(f'{SRC}.parse_date', autospec=True)
    @patch(f'{SRC}.next_due', autospec=True)
    def test__read(
        t, next_due: MagicMock, parse_date: MagicMock, plain_text: MagicMock
    ) -> None:
        with t.subTest('each field in order, None where none is given'):
            plain_text.return_value.checked = 'the read tags'

            ret = t.sf._read

            plain_text.assert_called_with('TAGS', 'a-tag', 'tags')
            in_order = [
                ('P', '3'),
                ('LOE', None),
                ('DUE', None),
                ('REPEAT', None),
                ('TAGS', 'the read tags'),
            ]
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('a due date as the parser reads it'):
            plain_text.reset_mock()
            t.sf._raw_fields = {'DUE': 'a due date'}
            parse_date.return_value = date(2026, 9, 1)

            ret = t.sf._read

            t.assertEqual(ret['DUE'], '2026-09-01')

        parse_date.return_value = None
        next_due.side_effect = RefusalError(
            'a refused recurrence', field='repeat'
        )
        # The tags hold a `]`, so `_tags` refuses a read of them too.
        plain_text.return_value.checked = 'a]tag'
        refused = {
            'a priority is read first': (
                {'REPEAT': 'often', 'DUE': 'x', 'LOE': '0', 'P': 'high'},
                "P must be a whole number, not 'high'",
                'priority',
            ),
            'a level of effort is read before a due date': (
                {'REPEAT': 'often', 'DUE': 'x', 'LOE': '0'},
                "LOE must be a whole number of 1 or more, not '0'",
                'loe',
            ),
            'a due date is read before a recurrence': (
                {'REPEAT': 'often', 'DUE': 'x'},
                "DUE must be an ISO date, not 'x'",
                'due',
            ),
            'a recurrence is read before the tags': (
                {'TAGS': 'a]tag', 'REPEAT': 'often'},
                'a refused recurrence',
                'repeat',
            ),
        }
        for name, (fields, message, field) in refused.items():
            with t.subTest(name):
                next_due.reset_mock()
                parse_date.reset_mock()
                plain_text.reset_mock()
                t.sf._raw_fields = fields

                with t.assertRaises(RefusalError) as caught:
                    _ = t.sf._read

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, field)

    def test__priority(t) -> None:
        for value in ('0', '3', '007', '999999999'):
            with t.subTest('a whole number, as given', value=value):
                t.sf._raw_fields = {'P': value}
                ret = t.sf._priority
                t.assertEqual(ret, value)

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._priority
            t.assertIsNone(ret)

        refused = {
            'a priority that is not a number': (
                'high',
                "P must be a whole number, not 'high'",
            ),
            'a digit that int() does not read': (
                '²',
                "P must be a whole number, not '²'",
            ),
            'an empty priority': ('', "P must be a whole number, not ''"),
            'a digit too many': (
                '1000000000',
                'P must hold at most 9 digits, not 10',
            ),
            'a digit too many, leading zeros counted': (
                '0000000001',
                'P must hold at most 9 digits, not 10',
            ),
        }
        for name, (value, message) in refused.items():
            with t.subTest(name):
                t.sf._raw_fields = {'P': value}

                with t.assertRaises(RefusalError) as caught:
                    _ = t.sf._priority

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'priority')

    def test__raw_priority(t) -> None:
        with t.subTest('the value as given'):
            t.sf._raw_fields = {'P': 'a priority', 'LOE': 'an effort'}
            ret = t.sf._raw_priority
            t.assertEqual(ret, 'a priority')

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._raw_priority
            t.assertIsNone(ret)

    def test__loe(t) -> None:
        for value in ('1', '4', '13', '999999999'):
            with t.subTest('a whole number of 1 or more', value=value):
                t.sf._raw_fields = {'LOE': value}
                ret = t.sf._loe
                t.assertEqual(ret, value)

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._loe
            t.assertIsNone(ret)

        refused = {
            'zero, under the bound': (
                '0',
                "LOE must be a whole number of 1 or more, not '0'",
            ),
            'a negative number': (
                '-1',
                "LOE must be a whole number of 1 or more, not '-1'",
            ),
            'a number that is not whole': (
                '2.5',
                "LOE must be a whole number of 1 or more, not '2.5'",
            ),
            'a digit that int() does not read': (
                '²',
                "LOE must be a whole number of 1 or more, not '²'",
            ),
            'an empty level of effort': (
                '',
                "LOE must be a whole number of 1 or more, not ''",
            ),
            'a digit too many': (
                '1000000000',
                'LOE must hold at most 9 digits, not 10',
            ),
            'a digit too many, leading zeros counted': (
                '0000000001',
                'LOE must hold at most 9 digits, not 10',
            ),
            'more digits than int() reads': (
                '9' * 4301,
                'LOE must hold at most 9 digits, not 4301',
            ),
        }
        for name, (value, message) in refused.items():
            with t.subTest(name):
                t.sf._raw_fields = {'LOE': value}

                with t.assertRaises(RefusalError) as caught:
                    _ = t.sf._loe

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'loe')

    def test__raw_loe(t) -> None:
        with t.subTest('the value as given'):
            t.sf._raw_fields = {'P': 'a priority', 'LOE': 'an effort'}
            ret = t.sf._raw_loe
            t.assertEqual(ret, 'an effort')

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._raw_loe
            t.assertIsNone(ret)

    @patch.object(SuppliedFields, '_parsed_due', new_callable=PropertyMock)
    def test__due(t, parsed_due: PropertyMock) -> None:
        with t.subTest('a due date in ISO form'):
            t.sf._raw_fields = {'DUE': 'a due date'}
            parsed_due.return_value = date(2026, 9, 1)

            ret = t.sf._due

            t.assertEqual(ret, '2026-09-01')

        with t.subTest('none given: none, and nothing is read'):
            parsed_due.reset_mock()
            t.sf._raw_fields = {}

            ret = t.sf._due

            parsed_due.assert_not_called()
            t.assertIsNone(ret)

        refused = {
            'a due date that does not read': (
                'someday',
                "DUE must be an ISO date, not 'someday'",
            ),
            'an empty due date': ('', "DUE must be an ISO date, not ''"),
        }
        for name, (value, message) in refused.items():
            with t.subTest(name):
                parsed_due.reset_mock()
                parsed_due.return_value = None
                t.sf._raw_fields = {'DUE': value}

                with t.assertRaises(RefusalError) as caught:
                    _ = t.sf._due

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'due')

    def test__raw_due(t) -> None:
        with t.subTest('the value as given'):
            t.sf._raw_fields = {'DUE': 'a due date', 'REPEAT': 'a recurrence'}
            ret = t.sf._raw_due
            t.assertEqual(ret, 'a due date')

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._raw_due
            t.assertIsNone(ret)

    @patch(f'{SRC}.parse_date', autospec=True)
    def test__parsed_due(t, parse_date: MagicMock) -> None:
        t.sf._raw_fields = {'DUE': 'a due date'}

        ret = t.sf._parsed_due

        parse_date.assert_called_once_with('a due date')
        t.assertIs(ret, parse_date.return_value)

    @patch(f'{SRC}.LineText', autospec=True)
    @patch(f'{SRC}.next_due', autospec=True)
    def test__repeat(t, next_due: MagicMock, line_text: MagicMock) -> None:
        with t.subTest('a recurrence, read against the day, on one line'):
            t.sf._raw_fields = {'REPEAT': 'a recurrence'}

            ret = t.sf._repeat

            next_due.assert_called_once_with('a recurrence', TODAY)
            line_text.assert_called_once_with(
                'REPEAT', 'a recurrence', 'repeat'
            )
            t.assertIs(ret, line_text.return_value.checked)

        with t.subTest('none given: none, and nothing is read'):
            next_due.reset_mock()
            line_text.reset_mock()
            t.sf._raw_fields = {}

            ret = t.sf._repeat

            next_due.assert_not_called()
            t.assertIsNone(ret)

        with t.subTest('a recurrence the scheduler cannot read'):
            next_due.reset_mock()
            line_text.reset_mock()
            t.sf._raw_fields = {'REPEAT': 'a recurrence'}
            next_due.side_effect = ValueError('a refused recurrence')

            with t.assertRaises(ValueError) as caught:
                _ = t.sf._repeat

            t.assertEqual(str(caught.exception), 'a refused recurrence')

        with t.subTest('an empty repeat is refused'):
            next_due.reset_mock()
            line_text.reset_mock()
            t.sf._raw_fields = {'REPEAT': ''}
            next_due.side_effect = ValueError('a refused recurrence')

            with t.assertRaises(ValueError) as caught:
                _ = t.sf._repeat

            t.assertEqual(str(caught.exception), 'a refused recurrence')

    def test__raw_repeat(t) -> None:
        with t.subTest('the value as given'):
            t.sf._raw_fields = {'DUE': 'a due date', 'REPEAT': 'a recurrence'}
            ret = t.sf._raw_repeat
            t.assertEqual(ret, 'a recurrence')

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._raw_repeat
            t.assertIsNone(ret)

    @patch.object(SuppliedFields, '_plain_tags', new_callable=PropertyMock)
    def test__tags(t, plain_tags: PropertyMock) -> None:
        accepted = {
            'the tags': 'a-tag,another-tag',
            'an opening bracket': 'a-tag[1',
            'none given: none': None,
        }
        for name, tags in accepted.items():
            with t.subTest(name):
                plain_tags.reset_mock()
                plain_tags.return_value = tags

                ret = t.sf._tags

                t.assertEqual(ret, tags)

        with t.subTest('a closing bracket is refused'):
            plain_tags.reset_mock()
            plain_tags.return_value = 'a]tag'

            with t.assertRaises(RefusalError) as caught:
                _ = t.sf._tags

            t.assertEqual(
                str(caught.exception), "TAGS must hold no ']', not 'a]tag'"
            )
            t.assertEqual(caught.exception.field, 'tags')

    @patch(f'{SRC}.PlainText', autospec=True)
    def test__plain_tags(t, plain_text: MagicMock) -> None:
        with t.subTest('the tags, on one line and with no field'):
            ret = t.sf._plain_tags
            plain_text.assert_called_once_with('TAGS', 'a-tag', 'tags')
            t.assertIs(ret, plain_text.return_value.checked)

        with t.subTest('none given: none'):
            plain_text.reset_mock()
            t.sf._raw_fields = {}

            ret = t.sf._plain_tags

            t.assertIsNone(ret)

    def test__raw_tags(t) -> None:
        with t.subTest('the value as given'):
            t.sf._raw_fields = {'REPEAT': 'a recurrence', 'TAGS': 'the tags'}
            ret = t.sf._raw_tags
            t.assertEqual(ret, 'the tags')

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._raw_tags
            t.assertIsNone(ret)

    def test_refuse_root_fields(t) -> None:
        with t.subTest('the fields a subtask carries, a repeat among them'):
            # Nothing to refuse: the call returns.
            t.sf._raw_fields = {
                'LOE': '2',
                'DUE': '2026-09-01',
                'REPEAT': '7d',
                'TAGS': 'a-tag',
            }
            t.sf.refuse_root_fields()

        refused = {
            'a priority, which the top-level task owns': (
                {'P': '3'},
                'P belongs to the top-level task, not to a subtask',
            ),
            'a priority beside a repeat': (
                {'REPEAT': '7d', 'P': '3'},
                'P belongs to the top-level task, not to a subtask',
            ),
        }
        for name, (fields, message) in refused.items():
            with t.subTest(name):
                t.sf._raw_fields = fields

                with t.assertRaises(RefusalError) as caught:
                    t.sf.refuse_root_fields()

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'priority')
