from datetime import date
from unittest import TestCase
from unittest.mock import (
    MagicMock,
    PropertyMock,
    patch,
)

from ..supplied import (
    AttributePair,
    AttributeSegment,
    DescriptionLine,
    LineText,
    PlainText,
    SuppliedAttributes,
    SuppliedDescription,
    SuppliedEdit,
    SuppliedFields,
    SuppliedTitle,
)
from .samples import TODAY

SRC = 'battodo.supplied'


class SuppliedEditTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedEdit."""

    def setUp(t) -> None:
        t.se = SuppliedEdit(
            {'P': '5'}, 'A new title', 'A line.', TODAY, list_name=None
        )

    @patch(f'{SRC}.next_due', autospec=True)
    def test_changed(t, next_due: MagicMock) -> None:
        with t.subTest('no clear: the fields, each value read'):
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5'})

        with t.subTest('a repeat is read as add reads it'):
            t.se._raw_fields = {'REPEAT': '14d'}

            ret = t.se.changed

            next_due.assert_called_once_with('14d', TODAY)
            t.assertEqual(ret, {'REPEAT': '14d'})

        with t.subTest('a repeat of None clears the field, unread'):
            next_due.reset_mock()
            t.se._raw_fields = {'P': '3', 'REPEAT': 'None'}

            ret = t.se.changed

            next_due.assert_not_called()
            t.assertEqual(ret, {'P': '3', 'REPEAT': None})

        with t.subTest('an empty repeat is no clear: the read refuses it'):
            t.se._raw_fields = {'REPEAT': ''}
            next_due.side_effect = ValueError("unrecognised REPEAT value: ''")

            with t.assertRaises(ValueError) as caught:
                _ = t.se.changed

            t.assertEqual(
                str(caught.exception), "unrecognised REPEAT value: ''"
            )

        with t.subTest('a due date and tags of None clear each field'):
            next_due.side_effect = None
            t.se._raw_fields = {'P': '3', 'DUE': 'None', 'TAGS': 'None'}
            ret = t.se.changed
            t.assertEqual(ret, {'P': '3', 'DUE': None, 'TAGS': None})

    def test_cleared(t) -> None:
        with t.subTest('none, where no field names the clear token'):
            ret = t.se._cleared
            t.assertEqual(ret, [])

        with t.subTest('each due date, repeat and tags it names'):
            t.se._raw_fields = {
                'P': '3',
                'DUE': 'None',
                'REPEAT': 'None',
                'TAGS': 'None',
            }

            ret = t.se._cleared

            t.assertEqual(ret, ['DUE', 'REPEAT', 'TAGS'])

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
    def test_supplied(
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

                with t.assertRaises(ValueError) as caught:
                    t.se.refuse_nested('A subtask')

                t.assertEqual(
                    str(caught.exception),
                    "'A subtask' is a subtask: --list moves a top-level "
                    'task, and its subtasks with it',
                )


class SuppliedTitleTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedTitle."""

    def setUp(t) -> None:
        t.st = SuppliedTitle(' A title as given\n')

    @patch(f'{SRC}.PlainText', autospec=True)
    def test_checked(t, plain_text: MagicMock) -> None:
        plain_text.return_value.checked = '  A plain title  '

        ret = t.st.checked

        plain_text.assert_called_once_with('title', ' A title as given\n')
        t.assertEqual(ret, 'A plain title')


class PlainTextTests(TestCase):
    """Unit tests for battodo.supplied.PlainText."""

    def setUp(t) -> None:
        t.pt = PlainText('a name', 'A text')

    @patch(f'{SRC}.LineText', autospec=True)
    def test_checked(t, line_text: MagicMock) -> None:
        accepted = {
            'no bracket': 'A text',
            'a lower-case field name': 'A [p:5] text',
            'a space before the name': 'A [ P:5] text',
            'a name with no colon': 'A [P] text',
            'a longer name': 'A [XP:5] text',
            'a closing bracket': 'A] text',
        }
        for name, text in accepted.items():
            with t.subTest(name):
                line_text.reset_mock()
                line_text.return_value.checked = text

                ret = t.pt.checked

                line_text.assert_called_with('a name', 'A text')
                t.assertEqual(ret, text)

        refused = {
            'an empty field': ('A [P:] text', '[P:'),
            'a field with no end': ('A [P:5 text', '[P:'),
            'two fields: the first is named': ('A [ID:x] [P:5]', '[ID:'),
            **{
                f'the field {field}': (f'A [{field}:5] text', f'[{field}:')
                for field in (
                    'P',
                    'LOE',
                    'DUE',
                    'BUMPED',
                    'ADDED',
                    'REPEAT',
                    'TAGS',
                    'ID',
                )
            },
        }
        for name, (text, marker) in refused.items():
            with t.subTest(name):
                line_text.reset_mock()
                line_text.return_value.checked = text
                t.pt._raw_text = text

                with t.assertRaises(ValueError) as caught:
                    _ = t.pt.checked

                t.assertEqual(
                    str(caught.exception),
                    f"a name must hold no field marker '{marker}', "
                    f"not '{text}'",
                )


class LineTextTests(TestCase):
    """Unit tests for battodo.supplied.LineText."""

    def setUp(t) -> None:
        t.lt = LineText('a name', 'A text')

    def test_checked(t) -> None:
        accepted = {
            'a text on one line, as given': ' A text ',
            # U+2028 LINE SEPARATOR.
            'a line end that ends no task line': 'A\u2028text',
        }
        for name, text in accepted.items():
            with t.subTest(name):
                t.lt._raw_text = text
                ret = t.lt.checked
                t.assertEqual(ret, text)

        broken = {
            'a line feed': (
                'A\ntext',
                "a name must hold no line break, not 'A\\ntext'",
            ),
            'a carriage return': (
                'A\rtext',
                "a name must hold no line break, not 'A\\rtext'",
            ),
        }
        for name, (text, message) in broken.items():
            with t.subTest(name):
                t.lt._raw_text = text

                with t.assertRaises(ValueError) as caught:
                    _ = t.lt.checked

                t.assertEqual(str(caught.exception), message)


class SuppliedDescriptionTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedDescription."""

    def setUp(t) -> None:
        t.sd = SuppliedDescription('A line.\n  An indented line.  ')

    def test_lines(t) -> None:
        with t.subTest('each line, stripped of its indent'):
            ret = t.sd.lines
            t.assertEqual(ret, ['A line.', 'An indented line.'])

        with t.subTest('an empty text is no description'):
            t.sd._raw_text = ''
            ret = t.sd.lines
            t.assertEqual(ret, [])

        refused = {
            'a blank line': (
                'A line.\n  \nAnother line.',
                "description line '  ' is blank",
            ),
            'a line that reads as a task': (
                'A line.\n  - [x] A done task',
                "description line '  - [x] A done task' reads as a task line",
            ),
            'a line that reads as a heading': (
                '## A heading',
                "description line '## A heading' reads as a heading",
            ),
            'a line that reads as a comment': (
                '  <!-- A comment -->',
                "description line '  <!-- A comment -->' reads as a comment",
            ),
            'a carriage return': (
                'A line.\r',
                "description line 'A line.\\r' holds a carriage return",
            ),
            'an earlier line is read first': (
                'A line.\r\n## A heading',
                "description line 'A line.\\r' holds a carriage return",
            ),
            'a heading is read before a carriage return': (
                '## A heading\r',
                "description line '## A heading\\r' reads as a heading",
            ),
        }
        for name, (text, message) in refused.items():
            with t.subTest(name):
                t.sd._raw_text = text

                with t.assertRaises(ValueError) as caught:
                    _ = t.sd.lines

                t.assertEqual(str(caught.exception), message)


class DescriptionLineTests(TestCase):
    """Unit tests for battodo.supplied.DescriptionLine."""

    def setUp(t) -> None:
        t.dl = DescriptionLine('  An indented line.  ')

    @patch.object(DescriptionLine, '_refusal', new_callable=PropertyMock)
    def test_text(t, refusal: PropertyMock) -> None:
        with t.subTest('the line, stripped of its indent'):
            refusal.return_value = None
            ret = t.dl.text
            t.assertEqual(ret, 'An indented line.')

        with t.subTest('a refusal names the line as given'):
            refusal.return_value = 'reads as a heading'

            with t.assertRaises(ValueError) as caught:
                _ = t.dl.text

            t.assertEqual(
                str(caught.exception),
                "description line '  An indented line.  ' reads as a heading",
            )

    def test_refusal(t) -> None:
        cases = {
            'a description line': ('  An indented line.  ', None),
            'a blank line': ('  ', 'is blank'),
            'a task line': ('  - [x] A done task', 'reads as a task line'),
            'a heading': ('## A heading', 'reads as a heading'),
            'a comment': ('  <!-- A comment -->', 'reads as a comment'),
            'a carriage return': ('A line.\r', 'holds a carriage return'),
            'a heading before a carriage return': (
                '## A heading\r',
                'reads as a heading',
            ),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                t.dl._raw_text = text
                ret = t.dl._refusal
                t.assertEqual(ret, expected)

    def test_stripped(t) -> None:
        cases = {
            'the indent and the trailing spaces go': (
                '  An indented line.  ',
                'An indented line.',
            ),
            'a carriage return goes too': ('A line.\r', 'A line.'),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                t.dl._raw_text = text
                ret = t.dl._stripped
                t.assertEqual(ret, expected)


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
        t.assertEqual(
            list(ret.items()),
            [
                ('P', '3'),
                ('LOE', '2'),
                ('DUE', '2026-09-01'),
                ('REPEAT', '7d'),
                ('TAGS', 'a-tag'),
            ],
        )

    @patch.object(SuppliedFields, '_given', new_callable=PropertyMock)
    def test_checked(t, given: PropertyMock) -> None:
        with t.subTest('the supplied fields, each value as read'):
            given.return_value = {'P': '3'}
            ret = t.sf.checked
            t.assertEqual(ret, {'TAGS': 'a-tag', 'P': '3'})

        with t.subTest('a value read in another form replaces the given one'):
            t.sf._raw_fields = {'DUE': 'a due date', 'TAGS': 'a-tag'}
            given.return_value = {'DUE': '2026-09-01'}

            ret = t.sf.checked

            t.assertEqual(
                list(ret.items()),
                [('DUE', '2026-09-01'), ('TAGS', 'a-tag')],
            )

    @patch.object(SuppliedFields, '_read', new_callable=PropertyMock)
    def test_given(t, read: PropertyMock) -> None:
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
                read.return_value = found
                ret = t.sf._given
                t.assertEqual(ret, expected)

    @patch(f'{SRC}.parse_date', autospec=True)
    @patch(f'{SRC}.next_due', autospec=True)
    def test_read(t, next_due: MagicMock, parse_date: MagicMock) -> None:
        with t.subTest('each field in order, None where none is given'):
            ret = t.sf._read
            t.assertEqual(
                list(ret.items()),
                [
                    ('P', '3'),
                    ('LOE', None),
                    ('DUE', None),
                    ('REPEAT', None),
                    ('TAGS', 'a-tag'),
                ],
            )

        with t.subTest('a due date as the parser reads it'):
            t.sf._raw_fields = {'DUE': 'a due date'}
            parse_date.return_value = date(2026, 9, 1)
            ret = t.sf._read
            t.assertEqual(ret['DUE'], '2026-09-01')

        parse_date.return_value = None
        next_due.side_effect = ValueError('unrecognised REPEAT value')
        refused = {
            'a priority is read first': (
                {'REPEAT': 'often', 'DUE': 'x', 'LOE': '0', 'P': 'high'},
                "P must be a whole number, not 'high'",
            ),
            'a level of effort is read before a due date': (
                {'REPEAT': 'often', 'DUE': 'x', 'LOE': '0'},
                "LOE must be a whole number of 1 or more, not '0'",
            ),
            'a due date is read before a recurrence': (
                {'REPEAT': 'often', 'DUE': 'x'},
                "DUE must be an ISO date, not 'x'",
            ),
            'a recurrence is read before the tags': (
                {'TAGS': 'a\ntag', 'REPEAT': 'often'},
                'unrecognised REPEAT value',
            ),
        }
        for name, (fields, message) in refused.items():
            with t.subTest(name):
                t.sf._raw_fields = fields

                with t.assertRaises(ValueError) as caught:
                    _ = t.sf._read

                t.assertEqual(str(caught.exception), message)

    def test_priority(t) -> None:
        with t.subTest('the priority, as given'):
            ret = t.sf._priority
            t.assertEqual(ret, '3')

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
        }
        for name, (value, message) in refused.items():
            with t.subTest(name):
                t.sf._raw_fields = {'P': value}

                with t.assertRaises(ValueError) as caught:
                    _ = t.sf._priority

                t.assertEqual(str(caught.exception), message)

    def test__raw_priority(t) -> None:
        with t.subTest('the value as given'):
            t.sf._raw_fields = {'P': 'a priority', 'LOE': 'an effort'}
            ret = t.sf._raw_priority
            t.assertEqual(ret, 'a priority')

        with t.subTest('none given: none'):
            t.sf._raw_fields = {}
            ret = t.sf._raw_priority
            t.assertIsNone(ret)

    def test_loe(t) -> None:
        for value in ('1', '4', '13'):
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
        }
        for name, (value, message) in refused.items():
            with t.subTest(name):
                t.sf._raw_fields = {'LOE': value}

                with t.assertRaises(ValueError) as caught:
                    _ = t.sf._loe

                t.assertEqual(str(caught.exception), message)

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
    def test_due(t, parsed_due: PropertyMock) -> None:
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

                with t.assertRaises(ValueError) as caught:
                    _ = t.sf._due

                t.assertEqual(str(caught.exception), message)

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
    def test_repeat(t, next_due: MagicMock, line_text: MagicMock) -> None:
        with t.subTest('a recurrence, read against the day, on one line'):
            t.sf._raw_fields = {'REPEAT': 'a recurrence'}

            ret = t.sf._repeat

            next_due.assert_called_once_with('a recurrence', TODAY)
            line_text.assert_called_once_with('REPEAT', 'a recurrence')
            t.assertIs(ret, line_text.return_value.checked)

        with t.subTest('none given: none, and nothing is read'):
            next_due.reset_mock()
            t.sf._raw_fields = {}

            ret = t.sf._repeat

            next_due.assert_not_called()
            t.assertIsNone(ret)

        with t.subTest('a recurrence the scheduler cannot read'):
            t.sf._raw_fields = {'REPEAT': 'often'}
            next_due.side_effect = ValueError('unrecognised REPEAT value')

            with t.assertRaisesRegex(ValueError, 'unrecognised REPEAT'):
                _ = t.sf._repeat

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

            with t.assertRaises(ValueError) as caught:
                _ = t.sf._tags

            t.assertEqual(
                str(caught.exception), "TAGS must hold no ']', not 'a]tag'"
            )

    @patch(f'{SRC}.PlainText', autospec=True)
    def test__plain_tags(t, plain_text: MagicMock) -> None:
        with t.subTest('the tags, on one line and with no field'):
            ret = t.sf._plain_tags
            plain_text.assert_called_once_with('TAGS', 'a-tag')
            t.assertIs(ret, plain_text.return_value.checked)

        with t.subTest('none given: none'):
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

                with t.assertRaises(ValueError) as caught:
                    t.sf.refuse_root_fields()

                t.assertEqual(str(caught.exception), message)


class SuppliedAttributesTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedAttributes."""

    def setUp(t) -> None:
        t.sa = SuppliedAttributes('a_key=a value', 'a note')

    @patch.object(SuppliedAttributes, '_pairs', new_callable=PropertyMock)
    def test_checked(t, pairs: PropertyMock) -> None:
        with t.subTest('each key against its value, in the order given'):
            pairs.return_value = [('cost', '45.00'), ('note', 'a note')]
            ret = t.sa.checked
            t.assertEqual(list(ret.items()), pairs.return_value)

        with t.subTest('no pair: no attribute'):
            pairs.return_value = []
            ret = t.sa.checked
            t.assertEqual(ret, {})

        refused = {
            'a key with a capital': (
                [('Place', 'Main St')],
                "attribute key must be a lowercase identifier, not 'Place'",
            ),
            'a key that starts with a digit': (
                [('1st', 'Main St')],
                "attribute key must be a lowercase identifier, not '1st'",
            ),
            'a key with a line break': (
                [('cost\n', '45.00')],
                "attribute key must be a lowercase identifier, not 'cost\\n'",
            ),
            'an empty value': (
                [('cost', '')],
                "attribute 'cost' must hold a value",
            ),
            'a value with a line feed': (
                [('note', 'a\nnote')],
                "attribute 'note' must hold no line break, not 'a\\nnote'",
            ),
            'a value with a carriage return': (
                [('note', 'a\rnote')],
                "attribute 'note' must hold no line break, not 'a\\rnote'",
            ),
            'a key given twice': (
                [('note', 'a note'), ('cost', '45.00'), ('note', 'another')],
                "attribute 'note' is given twice",
            ),
            'a key is read before its value': (
                [('Place', '')],
                "attribute key must be a lowercase identifier, not 'Place'",
            ),
            'an earlier pair is read first': (
                [('cost', ''), ('Place', 'Main St')],
                "attribute 'cost' must hold a value",
            ),
            'a key given twice before a later key outside the grammar': (
                [('note', 'a note'), ('note', 'another'), ('Place', 'x')],
                "attribute 'note' is given twice",
            ),
        }
        for name, (given, message) in refused.items():
            with t.subTest(name):
                pairs.return_value = given

                with t.assertRaises(ValueError) as caught:
                    _ = t.sa.checked

                t.assertEqual(str(caught.exception), message)

    @patch.object(
        SuppliedAttributes, '_segment_pairs', new_callable=PropertyMock
    )
    def test_pairs(t, segment_pairs: PropertyMock) -> None:
        segment_pairs.return_value = [('a_key', 'a value')]

        with t.subTest('each segment pair, then the note'):
            ret = t.sa._pairs
            t.assertEqual(ret, [('a_key', 'a value'), ('note', 'a note')])

        with t.subTest('the note enters whole, never split'):
            t.sa._raw_note = 'a note, cost=45.00'
            ret = t.sa._pairs
            t.assertEqual(
                ret, [('a_key', 'a value'), ('note', 'a note, cost=45.00')]
            )

        with t.subTest('no note: the segment pairs alone'):
            t.sa._raw_note = None
            ret = t.sa._pairs
            t.assertEqual(ret, [('a_key', 'a value')])

    @patch.object(SuppliedAttributes, '_segments', new_callable=PropertyMock)
    def test_segment_pairs(t, segments: PropertyMock) -> None:
        with t.subTest('each segment split at its first ='):
            segments.return_value = ['a_key=a value', 'sum=1+1=2']
            ret = t.sa._segment_pairs
            t.assertEqual(ret, [('a_key', 'a value'), ('sum', '1+1=2')])

        refused = {
            'a segment with no = is refused': (
                ['a value'],
                "attribute must read key=value, not 'a value'",
            ),
            'an earlier segment is read first': (
                ['a_key=a value', 'one value', 'another'],
                "attribute must read key=value, not 'one value'",
            ),
        }
        for name, (found, message) in refused.items():
            with t.subTest(name):
                segments.return_value = found

                with t.assertRaises(ValueError) as caught:
                    _ = t.sa._segment_pairs

                t.assertEqual(str(caught.exception), message)

    def test_segments(t) -> None:
        with t.subTest('the text the write was given'):
            ret = t.sa._segments
            t.assertEqual(ret, ['a_key=a value'])

        with t.subTest('no text: no segment'):
            t.sa._raw_text = None
            ret = t.sa._segments
            t.assertEqual(ret, [])

        split = {
            'one segment': ('place=Main St', ['place=Main St']),
            'a value holds commas and =': (
                'place=Main St, Suite 4, sum=1+1=2',
                ['place=Main St, Suite 4', 'sum=1+1=2'],
            ),
            'the split takes every space after the comma': (
                'a_key=a value,  cost=45.00',
                ['a_key=a value', 'cost=45.00'],
            ),
            'and needs none': (
                'a_key=a value,cost=45.00',
                ['a_key=a value', 'cost=45.00'],
            ),
            'a line feed after the comma stays': (
                'a_key=a value,\ncost=45.00',
                ['a_key=a value,\ncost=45.00'],
            ),
            'a carriage return after the comma stays': (
                'a_key=a value,\r\ncost=45.00',
                ['a_key=a value,\r\ncost=45.00'],
            ),
            'a comma before a key outside the grammar stays': (
                'a_key=a value, Cost=45.00, 2nd=b',
                ['a_key=a value, Cost=45.00, 2nd=b'],
            ),
            'a comma before a word with no = stays': (
                'a_key=a value, cost',
                ['a_key=a value, cost'],
            ),
            'an empty text is one empty segment': ('', ['']),
        }
        for name, (text, expected) in split.items():
            with t.subTest(name):
                t.sa._raw_text = text
                ret = t.sa._segments
                t.assertEqual(ret, expected)


class AttributePairTests(TestCase):
    """Unit tests for battodo.supplied.AttributePair."""

    def setUp(t) -> None:
        t.ap = AttributePair('cost', '45.00')

    @patch(f'{SRC}.LineText', autospec=True)
    def test_checked(t, line_text: MagicMock) -> None:
        with t.subTest('the key against its value, on one line'):
            ret = t.ap.checked
            line_text.assert_called_once_with("attribute 'cost'", '45.00')
            t.assertEqual(ret, ('cost', line_text.return_value.checked))

        refused = {
            'a key with a capital': (
                ('Place', 'Main St'),
                "attribute key must be a lowercase identifier, not 'Place'",
            ),
            'an empty value': (
                ('cost', ''),
                "attribute 'cost' must hold a value",
            ),
            'a key is read before its value': (
                ('Place', ''),
                "attribute key must be a lowercase identifier, not 'Place'",
            ),
        }
        for name, ((key, value), message) in refused.items():
            with t.subTest(name):
                t.ap._raw_key, t.ap._raw_value = key, value

                with t.assertRaises(ValueError) as caught:
                    _ = t.ap.checked

                t.assertEqual(str(caught.exception), message)


class AttributeSegmentTests(TestCase):
    """Unit tests for battodo.supplied.AttributeSegment."""

    def setUp(t) -> None:
        t.as_ = AttributeSegment('a_key=a value')

    def test_pair(t) -> None:
        split = {
            'the key against its value': (
                'a_key=a value',
                ('a_key', 'a value'),
            ),
            'split at the first =': ('sum=1+1=2', ('sum', '1+1=2')),
            'an empty value': ('cost=', ('cost', '')),
        }
        for name, (text, expected) in split.items():
            with t.subTest(name):
                t.as_._raw_text = text
                ret = t.as_.pair
                t.assertEqual(ret, expected)

        with t.subTest('a segment with no = is refused'):
            t.as_._raw_text = 'a value'

            with t.assertRaises(ValueError) as caught:
                _ = t.as_.pair

            t.assertEqual(
                str(caught.exception),
                "attribute must read key=value, not 'a value'",
            )
