"""Tests of the parts that the screens of the terminal UI share."""

from unittest import TestCase

from textual.content import Content
from textual.geometry import Offset
from textual.selection import Selection

from battodo.tui.page_screen import IndentedText, Line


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
