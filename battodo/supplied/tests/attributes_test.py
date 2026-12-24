from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..attributes import (
    AttributePair,
    AttributeSegment,
    SuppliedAttributes,
)

SRC = 'battodo.supplied.attributes'


class SuppliedAttributesTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedAttributes."""

    def setUp(t) -> None:
        t.sa = SuppliedAttributes('a_key=a value', 'a note')

    @patch(f'{SRC}.AttributePair', autospec=True)
    @patch.object(SuppliedAttributes, '_pairs', new_callable=PropertyMock)
    def test_checked(
        t, pairs: PropertyMock, attribute_pair: MagicMock
    ) -> None:
        first = Mock(spec=['checked'], checked=('a_read_key', 'a read value'))
        other = Mock(
            spec=['checked'], checked=('other_read_key', 'other read value')
        )

        with t.subTest('each read key against its value, in the order given'):
            pairs.return_value = [
                ('a_key', 'a value'),
                ('other_key', 'other value'),
            ]
            attribute_pair.side_effect = [first, other]

            ret = t.sa.checked

            t.assertEqual(
                attribute_pair.mock_calls,
                [call('a_key', 'a value'), call('other_key', 'other value')],
            )
            in_order = [
                ('a_read_key', 'a read value'),
                ('other_read_key', 'other read value'),
            ]
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('no pair: no attribute'):
            attribute_pair.reset_mock()
            pairs.reset_mock()
            pairs.return_value = []

            ret = t.sa.checked

            t.assertEqual(ret, {})

        with t.subTest('a refused pair: no later pair is read'):
            attribute_pair.reset_mock()
            pairs.reset_mock()
            pairs.return_value = [
                ('a_key', 'a value'),
                ('other_key', 'other value'),
            ]
            refused = Mock(spec=['checked'])
            type(refused).checked = PropertyMock(
                side_effect=ValueError('a refused pair')
            )
            attribute_pair.side_effect = [refused, other]

            with t.assertRaises(ValueError) as caught:
                _ = t.sa.checked

            t.assertEqual(str(caught.exception), 'a refused pair')
            t.assertEqual(
                attribute_pair.mock_calls, [call('a_key', 'a value')]
            )

        with t.subTest('a key given twice is refused before a later pair'):
            attribute_pair.reset_mock()
            pairs.reset_mock()
            pairs.return_value = [
                ('a_key', 'a value'),
                ('other_key', 'other value'),
                ('a_key', 'a second value'),
                ('a_later_key', 'a later value'),
            ]
            attribute_pair.side_effect = [first, other, first]

            with t.assertRaises(ValueError) as caught:
                _ = t.sa.checked

            t.assertEqual(
                str(caught.exception), "attribute 'a_read_key' is given twice"
            )
            t.assertEqual(
                attribute_pair.mock_calls,
                [
                    call('a_key', 'a value'),
                    call('other_key', 'other value'),
                    call('a_key', 'a second value'),
                ],
            )

    @patch.object(
        SuppliedAttributes, '_segment_pairs', new_callable=PropertyMock
    )
    def test_pairs(t, segment_pairs: PropertyMock) -> None:
        segment_pairs.return_value = [('a_key', 'a value')]

        with t.subTest('each segment pair, then the note'):
            ret = t.sa._pairs
            t.assertEqual(ret, [('a_key', 'a value'), ('note', 'a note')])

        with t.subTest('the note enters whole, never split'):
            t.sa._raw_note = 'a note, b_key=b value'
            ret = t.sa._pairs
            t.assertEqual(
                ret, [('a_key', 'a value'), ('note', 'a note, b_key=b value')]
            )

        with t.subTest('no note: the segment pairs alone'):
            t.sa._raw_note = None
            ret = t.sa._pairs
            t.assertEqual(ret, [('a_key', 'a value')])

    @patch(f'{SRC}.AttributeSegment', autospec=True)
    @patch.object(SuppliedAttributes, '_segments', new_callable=PropertyMock)
    def test_segment_pairs(
        t, segments: PropertyMock, attribute_segment: MagicMock
    ) -> None:
        segments.return_value = ['a segment', 'other segment']
        first = Mock(spec=['pair'], pair=('a_key', 'a value'))
        other = Mock(spec=['pair'], pair=('other_key', 'other value'))

        with t.subTest('the pair of each segment, in the order given'):
            attribute_segment.side_effect = [first, other]

            ret = t.sa._segment_pairs

            t.assertEqual(
                attribute_segment.mock_calls,
                [call('a segment'), call('other segment')],
            )
            t.assertEqual(
                ret, [('a_key', 'a value'), ('other_key', 'other value')]
            )

        with t.subTest('a refused segment: no later segment is read'):
            segments.reset_mock()
            attribute_segment.reset_mock()
            refused = Mock(spec=['pair'])
            type(refused).pair = PropertyMock(
                side_effect=ValueError('a refused segment')
            )
            attribute_segment.side_effect = [refused, other]

            with t.assertRaises(ValueError) as caught:
                _ = t.sa._segment_pairs

            t.assertEqual(str(caught.exception), 'a refused segment')
            t.assertEqual(attribute_segment.mock_calls, [call('a segment')])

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
                'a_key=a value,  b_key=b value',
                ['a_key=a value', 'b_key=b value'],
            ),
            'and needs none': (
                'a_key=a value,b_key=b value',
                ['a_key=a value', 'b_key=b value'],
            ),
            'a line feed after the comma stays': (
                'a_key=a value,\nb_key=b value',
                ['a_key=a value,\nb_key=b value'],
            ),
            'a carriage return after the comma stays': (
                'a_key=a value,\r\nb_key=b value',
                ['a_key=a value,\r\nb_key=b value'],
            ),
            'a comma before a key outside the grammar stays': (
                'a_key=a value, B_key=b value, 2nd=b',
                ['a_key=a value, B_key=b value, 2nd=b'],
            ),
            'a comma before a word with no = stays': (
                'a_key=a value, b_key',
                ['a_key=a value, b_key'],
            ),
            'an empty text is one empty segment': ('', ['']),
        }
        for name, (text, expected) in split.items():
            with t.subTest(name):
                t.sa._raw_text = text
                ret = t.sa._segments
                t.assertEqual(ret, expected)


class AttributePairTests(TestCase):
    """Unit tests for battodo.supplied.attributes.AttributePair."""

    def setUp(t) -> None:
        t.ap = AttributePair('a_number', '4.50')

    @patch(f'{SRC}.LineText', autospec=True)
    def test_checked(t, line_text: MagicMock) -> None:
        with t.subTest('the key against its value, on one line'):
            ret = t.ap.checked
            line_text.assert_called_once_with("attribute 'a_number'", '4.50')
            t.assertEqual(ret, ('a_number', line_text.return_value.checked))

        refused = {
            'a key with a capital': (
                ('Place', 'Main St'),
                "attribute key must be a lowercase identifier, not 'Place'",
            ),
            'a key that starts with a digit': (
                ('1st', 'Main St'),
                "attribute key must be a lowercase identifier, not '1st'",
            ),
            'a key with a line break': (
                ('b_key\n', 'b value'),
                "attribute key must be a lowercase identifier, not 'b_key\\n'",
            ),
            'an empty value': (
                ('b_key', ''),
                "attribute 'b_key' must hold a value",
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
    """Unit tests for battodo.supplied.attributes.AttributeSegment."""

    def setUp(t) -> None:
        t.as_ = AttributeSegment('a_key=a value')

    def test_pair(t) -> None:
        with t.subTest('the key against its value'):
            ret = t.as_.pair
            t.assertEqual(ret, ('a_key', 'a value'))

        split = {
            'split at the first =': ('sum=1+1=2', ('sum', '1+1=2')),
            'an empty value': ('b_key=', ('b_key', '')),
            'spaces round the = stay': (
                'a_key = a value',
                ('a_key ', ' a value'),
            ),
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
