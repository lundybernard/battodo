"""Tests of the one line that shows a task, with no application behind it."""

from unittest import TestCase

from textual.style import Style
from textual.visual import RenderOptions

from battodo.tui.line_list import CellRow


class CellRowTests(TestCase):
    """Tests for battodo.tui.line_list.CellRow."""

    def setUp(t) -> None:
        t.row = CellRow(('12345.67', '3.0', '8', 'A [b]title[/b]', 'x' * 20))

    def test_render_strips(t) -> None:
        due = '  ' + 'x' * 13 + '…'
        for label, size, expected in (
            (
                'a wide line',
                (60, 1),
                [f'12345…   3.0     8  A [b]title[/b]{" " * 10}{due}'],
            ),
            (
                'a line with the least room for a title',
                (46, 1),
                [f'12345…   3.0     8  A [b]titl…{due}'],
            ),
            ('no room for a line', (60, 0), []),
        ):
            with t.subTest(label):
                options = RenderOptions(
                    lambda _: Style.null(), {'text_wrap': 'nowrap'}
                )

                ret = t.row.render_strips(*size, Style.null(), options)

                t.assertEqual([strip.text for strip in ret], expected)

        with t.subTest('the tone of a cell, without the space that aligns it'):
            cells = ('12345.67', '3.0', '8', 'A [b]title[/b]', 'a due date')
            row = CellRow(cells, ('late', '', 'late', 'late', ''))
            options = RenderOptions(
                lambda _: Style(dim=True), {'text_wrap': 'nowrap'}
            )

            ret = row.render_strips(46, 1, Style.null(), options)

            dim = [
                part.text
                for strip in ret
                for part in strip
                    if part.style and part.style.dim
            ]  # fmt: skip
            t.assertEqual(dim, ['12345…', '8', 'A [b]titl…'])

    def test_get_optimal_width(t) -> None:
        ret = t.row.get_optimal_width({}, 80)
        t.assertEqual(ret, 80)

    def test_get_height(t) -> None:
        ret = t.row.get_height({}, 20)
        t.assertEqual(ret, 1)
