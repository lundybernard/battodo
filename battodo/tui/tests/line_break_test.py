"""Unit tests for battodo.tui.line_break."""

from unittest import TestCase
from unittest.mock import Mock, call, sentinel

from ..line_break import LineBreak, Role


def row() -> Mock:
    """A row with the cursor behind three characters of one line."""
    return Mock(
        spec=['selection', 'has_lines', 'put'],
        selection=(3, 3),
        has_lines=False,
    )


class LineBreakTests(TestCase):
    """Unit tests for battodo.tui.line_break.LineBreak."""

    def setUp(t) -> None:
        t.row = row()
        t.here = (t.row, (3, 3))
        t.line_break = LineBreak()

    def test_wait(t) -> None:
        for label, is_possible, expected in (
            ('a key that can be a line break', True, t.here),
            ('a key of `save`', False, None),
        ):
            with t.subTest(label):
                t.line_break.is_possible = is_possible
                t.line_break._place = sentinel.place

                t.line_break.wait(t.row)

                t.assertEqual(t.line_break._place, expected)

    def test_drop(t) -> None:
        t.line_break._place = sentinel.place

        t.line_break.drop()

        t.assertIsNone(t.line_break._place)

    def test_meet(t) -> None:
        # A text puts a space for the line break in front of the cursor.
        moved, elsewhere = (t.row, (2, 2)), (row(), (3, 3))
        space = [call(' ')]
        for label, name, is_text, has_lines, place, calls, expected in (
            ('a text', 'a', True, False, t.here, space, None),
            ('no line break waits', 'a', True, False, None, [], None),
            ('the cursor moved', 'a', True, False, moved, [], None),
            ('another row', 'a', True, False, elsewhere, [], None),
            ('several lines', 'a', True, True, t.here, [], None),
            ('no text', 'left', False, False, t.here, [], None),
            ('a tab', 'tab', False, False, t.here, [], t.here),
        ):
            with t.subTest(label):
                t.row.reset_mock()
                t.row.has_lines = has_lines
                t.line_break.is_possible = True
                t.line_break._place = place

                t.line_break.meet(t.row, name, Role.PASS, is_text=is_text)

                t.assertEqual(t.row.put.mock_calls, calls)
                t.assertEqual(t.line_break._place, expected)

        # A line break waits for a text.
        for label, is_possible, expected in (
            ('a key that can be a line break', True, t.here),
            ('a key of `save`', False, None),
        ):
            with t.subTest(label):
                t.line_break.is_possible = is_possible
                t.line_break._place = None

                t.line_break.meet(t.row, 'enter', Role.BREAK, is_text=False)

                t.assertEqual(t.line_break._place, expected)
