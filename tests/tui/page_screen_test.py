"""Tests of the parts that the screens of the terminal UI share."""

from unittest import TestCase
from unittest.mock import patch

from textual.binding import Binding
from textual.content import Content
from textual.geometry import Offset
from textual.selection import Selection

from battodo.tui.key_table import Act
from battodo.tui.page_screen import IndentedText, Line, bound

ROWS = {
    'a_row': Act(
        ('shown', 'second'), 'Footer word', 'what it does', ('fixed',)
    ),
    'a_fixed_row': Act(
        (), 'Fixed word', 'what it does', ('fixed', 'other_fixed')
    ),
}


# The pages call `bound` at their import, so a driven test never runs it.
@patch('battodo.tui.page_screen.TABLE', ROWS)
class BoundTests(TestCase):
    """Contract test for battodo.tui.page_screen.bound."""

    def test_bound(t) -> None:
        with t.subTest('default parameters'):
            ret = bound('a_row', 'an_action')
            t.assertEqual(
                ret,
                Binding(
                    'shown,second',
                    'an_action',
                    'Footer word',
                    show=True,
                    id='a_row',
                ),
            )

        with t.subTest('a binding that the footer leaves out'):
            ret = bound('a_row', 'an_action', show=False)
            t.assertFalse(ret.show)

        with t.subTest('a row without a key that can change'):
            ret = bound('a_fixed_row', 'an_action')
            t.assertEqual(ret.key, 'fixed,other_fixed')


class IndentedTextTests(TestCase):
    """Contract test for battodo.tui.page_screen.IndentedText."""

    def test_get_selection(t) -> None:
        with t.subTest('a selection that goes on behind an empty last line'):
            text = IndentedText([Line(Content('One')), Line(Content(''))])
            ret = text.get_selection(Selection(None, None))
            t.assertEqual(ret, ('One\n', '\n'))

    def test__unwrapped(t) -> None:
        # No copy can show a line number that is too high: Textual reads it as
        # the end of the text.
        with t.subTest('a place below the last row'):
            text = IndentedText([Line(Content('One')), Line(Content('last'))])
            ret = text._unwrapped(Offset(0, 2), rows=[])
            t.assertEqual(ret, Offset(4, 1))
