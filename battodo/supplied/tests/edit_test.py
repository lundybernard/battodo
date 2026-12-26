from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

from ...tests.samples import TODAY
from ..edit import NestedMoveError, SuppliedEdit

SRC = 'battodo.supplied.edit'


class SuppliedEditTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedEdit."""

    def setUp(t) -> None:
        t.se = SuppliedEdit(
            {'P': '5'}, 'A new title', 'A line.', TODAY, list_name=None
        )

    @patch(f'{SRC}.SuppliedFields', autospec=True)
    def test_changed(t, supplied_fields: MagicMock) -> None:
        with t.subTest('no clear: the fields, each value read'):
            supplied_fields.return_value.checked = {'P': 'a read priority'}

            ret = t.se.changed

            supplied_fields.assert_called_once_with({'P': '5'}, TODAY)
            t.assertEqual(ret, {'P': 'a read priority'})

        with t.subTest('a repeat of None clears the field, unread'):
            supplied_fields.reset_mock()
            supplied_fields.return_value.checked = {'P': 'a read priority'}
            t.se._raw_fields = {'P': '3', 'REPEAT': 'None'}

            ret = t.se.changed

            supplied_fields.assert_called_once_with({'P': '3'}, TODAY)
            t.assertEqual(ret, {'P': 'a read priority', 'REPEAT': None})

        with t.subTest('an empty repeat is no clear: it is read'):
            supplied_fields.reset_mock()
            supplied_fields.return_value.checked = {'REPEAT': 'a read repeat'}
            t.se._raw_fields = {'REPEAT': ''}

            ret = t.se.changed

            supplied_fields.assert_called_once_with({'REPEAT': ''}, TODAY)
            t.assertEqual(ret, {'REPEAT': 'a read repeat'})

        with t.subTest('a due date and tags of None clear each field'):
            supplied_fields.reset_mock()
            supplied_fields.return_value.checked = {'P': 'a read priority'}
            t.se._raw_fields = {'P': '3', 'DUE': 'None', 'TAGS': 'None'}

            ret = t.se.changed

            supplied_fields.assert_called_once_with({'P': '3'}, TODAY)
            t.assertEqual(
                ret, {'P': 'a read priority', 'DUE': None, 'TAGS': None}
            )

    def test__cleared(t) -> None:
        with t.subTest('none, where no field names the clear token'):
            ret = t.se._cleared
            t.assertEqual(ret, [])

        with t.subTest('each effort, due date, repeat and tags it names'):
            t.se._raw_fields = {
                'P': '3',
                'LOE': 'None',
                'DUE': 'None',
                'REPEAT': 'None',
                'TAGS': 'None',
            }

            ret = t.se._cleared

            t.assertEqual(ret, ['LOE', 'DUE', 'REPEAT', 'TAGS'])

        with t.subTest('not a priority, which reads the token as a value'):
            t.se._raw_fields = {'P': 'None'}
            ret = t.se._cleared
            t.assertEqual(ret, [])

        with t.subTest('not an empty value'):
            t.se._raw_fields = {'TAGS': ''}
            ret = t.se._cleared
            t.assertEqual(ret, [])

    @patch.object(SuppliedEdit, '_uncleared', new_callable=PropertyMock)
    @patch(f'{SRC}.SuppliedFields', autospec=True)
    def test__supplied(
        t, supplied_fields: MagicMock, uncleared: PropertyMock
    ) -> None:
        ret = t.se._supplied

        supplied_fields.assert_called_once_with(uncleared.return_value, TODAY)
        t.assertIs(ret, supplied_fields.return_value)

    def test__uncleared(t) -> None:
        with t.subTest('no clear: the named fields'):
            ret = t.se._uncleared
            t.assertEqual(ret, {'P': '5'})

        with t.subTest('a cleared field is left out'):
            t.se._raw_fields = {'P': 'None', 'DUE': 'None', 'TAGS': 'a-tag'}
            ret = t.se._uncleared
            t.assertEqual(ret, {'P': 'None', 'TAGS': 'a-tag'})

    @patch(f'{SRC}.SuppliedTitle', autospec=True)
    def test_checked_title(t, supplied_title: MagicMock) -> None:
        with t.subTest('the named title, read'):
            ret = t.se.checked_title
            supplied_title.assert_called_once_with('A new title')
            t.assertIs(ret, supplied_title.return_value.checked)

        with t.subTest('none, where none is named'):
            supplied_title.reset_mock()
            t.se._raw_title = None

            ret = t.se.checked_title

            supplied_title.assert_not_called()
            t.assertIsNone(ret)

    @patch(f'{SRC}.SuppliedDescription', autospec=True)
    def test_checked_description(t, supplied_description: MagicMock) -> None:
        supplied_description.return_value.lines = ['A line.']

        with t.subTest('the lines of the named description, read'):
            ret = t.se.checked_description
            supplied_description.assert_called_once_with('A line.')
            t.assertEqual(ret, ['A line.'])

        with t.subTest('a description of None clears, as an empty one'):
            supplied_description.reset_mock()
            t.se._raw_description = 'None'

            _ = t.se.checked_description

            supplied_description.assert_called_once_with('')

        with t.subTest('none, where none is named'):
            supplied_description.reset_mock()
            t.se._raw_description = None

            ret = t.se.checked_description

            supplied_description.assert_not_called()
            t.assertIsNone(ret)

    def test__description_text(t) -> None:
        cases = {
            'a description, as given': ('A line.', 'A line.'),
            'the clear token: an empty description': ('None', ''),
            'none, where none is named': (None, None),
        }
        for name, (given, expected) in cases.items():
            with t.subTest(name):
                t.se._raw_description = given
                ret = t.se._description_text
                t.assertEqual(ret, expected)

    @patch.object(SuppliedEdit, '_supplied', new_callable=PropertyMock)
    def test_refuse_nested(t, supplied: PropertyMock) -> None:
        supplied.return_value = MagicMock(spec=['refuse_root_fields'])
        refuse_root_fields = supplied.return_value.refuse_root_fields

        with t.subTest('no list named: the fields are checked'):
            t.se.refuse_nested('A subtask')
            refuse_root_fields.assert_called_once_with()

        # An empty name is a name too. The list is refused before a field.
        refuse_root_fields.side_effect = ValueError('a refused field')
        for name in ('another-list', ''):
            with t.subTest('a named list is refused first', name=name):
                t.se.list_name = name

                with t.assertRaises(NestedMoveError) as caught:
                    t.se.refuse_nested('A subtask')

                t.assertEqual(
                    str(caught.exception),
                    "'A subtask' is a subtask: only a top-level task moves to "
                    'another list',
                )
                t.assertEqual(caught.exception.field, 'list_name')
