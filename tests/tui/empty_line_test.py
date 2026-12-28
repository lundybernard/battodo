"""End-to-end tests of a copy from an empty last line of a page."""

from unittest import IsolatedAsyncioTestCase, TestCase

from textual.selection import Selection

from tests.sources import source_dir, write

from .apps import copied, todo_app
from .history_test import write_events

TITLE = f'{"word " * 8}end'
# The empty note ends the details of the event with an empty line.
EVENT = (
    'TaskUpdated',
    {'delta': {'title': [None, TITLE]}, 'attrs': {'note': ''}},
)


class HistoryScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.history_screen.HistoryScreen."""

    async def test_copy(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', '- [ ] A task [ID:ab12cd]')
        write_events(source, EVENT)
        # The details start at x=12. The empty line is the row 3 at 40 columns,
        # and the row 1 at 80, where the title takes one row.
        for label, drag, widths, expected in (
            ('inside the empty line', ((12, 3), (20, 3)), [40], ''),
            (
                'from the line above to the empty line',
                ((12, 0), (20, 3)),
                [40],
                f'Title  {TITLE}',
            ),
            (
                'inside the empty line, then on a wider screen',
                ((12, 3), (20, 3)),
                [40, 80],
                '',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, source)

                ret = await copied(app, 'jli', '.details', drag, widths)

                t.assertEqual(ret, (expected, None))


# Workaround for a fault of Textual, in `IndentedText._unwrapped_text`.
class PlainSelectionTests(TestCase):
    """Guard test for textual.selection.Selection.extract."""

    def test_extract(t) -> None:
        fixed = (
            '`extract` of Textual keeps an empty last line: remove the line '
            'feed at the end of the text in `IndentedText._unwrapped_text`, '
            'and this test'
        )

        ret = Selection(None, None).extract('A line\n')

        t.assertEqual(ret, 'A line', msg=fixed)
