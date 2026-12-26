from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..description import DescriptionLine, RefusalError, SuppliedDescription

SRC = 'battodo.supplied.description'


class SuppliedDescriptionTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedDescription."""

    def setUp(t) -> None:
        t.sd = SuppliedDescription('A line.\n  An indented line.  ')

    @patch(f'{SRC}.DescriptionLine', autospec=True)
    def test_lines(t, description_line: MagicMock) -> None:
        first = Mock(spec=['text'], text='a read line')
        other = Mock(spec=['text'], text='other read line')

        with t.subTest('the text of each line, in the order given'):
            description_line.side_effect = [first, other]

            ret = t.sd.lines

            t.assertEqual(
                description_line.mock_calls,
                [call('A line.'), call('  An indented line.  ')],
            )
            t.assertEqual(ret, ['a read line', 'other read line'])

        with t.subTest('an empty text is no description'):
            description_line.reset_mock()
            t.sd._raw_text = ''

            ret = t.sd.lines

            t.assertEqual(ret, [])

        with t.subTest('a blank line is read as a line'):
            description_line.reset_mock()
            description_line.side_effect = [first, other, first]
            t.sd._raw_text = 'A line.\n  \nOther line.'

            ret = t.sd.lines

            t.assertEqual(
                description_line.mock_calls,
                [call('A line.'), call('  '), call('Other line.')],
            )
            t.assertEqual(
                ret, ['a read line', 'other read line', 'a read line']
            )

        with t.subTest('a carriage return stays on its line'):
            description_line.reset_mock()
            description_line.side_effect = [first, other]
            t.sd._raw_text = 'A line.\r\nOther line.'

            ret = t.sd.lines

            t.assertEqual(
                description_line.mock_calls,
                [call('A line.\r'), call('Other line.')],
            )
            t.assertEqual(ret, ['a read line', 'other read line'])

        with t.subTest('a refused line: no later line is read'):
            description_line.reset_mock()
            refused = Mock(spec=['text'])
            type(refused).text = PropertyMock(
                side_effect=ValueError('a refused line')
            )
            description_line.side_effect = [refused, other]
            t.sd._raw_text = 'A line.\nOther line.'

            with t.assertRaises(ValueError) as caught:
                _ = t.sd.lines

            t.assertEqual(str(caught.exception), 'a refused line')
            t.assertEqual(description_line.mock_calls, [call('A line.')])


class DescriptionLineTests(TestCase):
    """Unit tests for battodo.supplied.description.DescriptionLine."""

    def setUp(t) -> None:
        t.dl = DescriptionLine('  An indented line.  \r')

    @patch.object(DescriptionLine, '_refusal', new_callable=PropertyMock)
    def test_text(t, refusal: PropertyMock) -> None:
        with t.subTest('the line, stripped of its indent'):
            refusal.return_value = None
            ret = t.dl.text
            t.assertEqual(ret, 'An indented line.')

        with t.subTest('a refusal names the line as given'):
            refusal.reset_mock()
            refusal.return_value = 'reads as a heading'

            with t.assertRaises(RefusalError) as caught:
                _ = t.dl.text

            t.assertEqual(
                str(caught.exception),
                "description line '  An indented line.  \\r' "
                'reads as a heading',
            )
            t.assertEqual(caught.exception.field, 'description')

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
            'a tab in the indent': ('\tA line.', 'holds a tab'),
            'a control character': (
                'A \x1bline.',
                'holds a control character U+001B',
            ),
            'a tab before a carriage return': (
                'A\tline.\r',
                'holds a carriage return',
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
