from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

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
    """Unit tests for battodo.supplied.attributes.AttributePair."""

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
    """Unit tests for battodo.supplied.attributes.AttributeSegment."""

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
