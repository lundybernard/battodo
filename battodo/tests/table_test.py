from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..table import (
    ElasticColumn,
    Page,
    PageSection,
    Table,
    _clip,
    column_widths,
    page_text,
    table_width,
)

SRC = 'battodo.table'
COLUMNS = ('NUM', 'TEXT')
ALIGN = ('>', '<')
# Two columns wide enough to lay a short row out without a cut.
WIDTHS = [4, 20]
# One short row's cells, in the order the columns run.
CELLS = ('4.2', 'A cell')


def table(heading: str, *lines: str) -> Mock:
    """A stand-in table, holding only the text a page reads off one."""
    stub = Mock(spec=['heading', 'lines'])
    stub.heading = heading
    stub.lines = list(lines)
    return stub


class PageTests(TestCase):
    """Unit tests for battodo.table.Page."""

    def setUp(t) -> None:
        rows: list[tuple[str, ...]] = [('1', 'A cell'), ('12345', 'A')]
        other_rows: list[tuple[str, ...]] = [('2', 'Another')]
        t.sections = [
            PageSection('a-list', rows),
            PageSection('another-list', other_rows, hidden=3),
        ]
        t.page = Page(
            'a-header',
            COLUMNS,
            ALIGN,
            t.sections,
            # Default: elastic=None,
        )

    @patch.object(Page, '_tables', new_callable=PropertyMock)
    def test_text(t, tables: PropertyMock) -> None:
        with t.subTest('the header alone'):
            tables.return_value = []
            ret = t.page.text
            t.assertEqual(ret, 'a-header')

        with t.subTest('then each table under a blank line'):
            tables.reset_mock()
            tables.return_value = [
                Mock(spec=Table, text='a-table\na-line'),
                Mock(spec=Table, text='another-table'),
            ]

            ret = t.page.text

            t.assertEqual(
                ret,
                'a-header\n\na-table\na-line\n\nanother-table',
            )

    @patch(f'{SRC}.Table', autospec=True)
    @patch.object(Page, '_widths', new_callable=PropertyMock)
    def test_tables(t, widths: PropertyMock, table: MagicMock) -> None:
        ret = t.page._tables

        # A table per section, each at the widths of the page.
        t.assertEqual(ret, [table.return_value] * 2)
        t.assertEqual(
            table.call_args_list,
            [
                call(
                    'a-list',
                    COLUMNS,
                    ALIGN,
                    t.sections[0].rows,
                    widths.return_value,
                    0,
                ),
                call(
                    'another-list',
                    COLUMNS,
                    ALIGN,
                    t.sections[1].rows,
                    widths.return_value,
                    3,
                ),
            ],
        )

    @patch.object(Page, '_content_widths', new_callable=PropertyMock)
    def test_widths(t, content_widths: PropertyMock) -> None:
        with t.subTest('default parameters'):
            ret = t.page._widths
            t.assertIs(ret, content_widths.return_value)

        with t.subTest('an elastic column fits itself to its line'):
            content_widths.reset_mock()
            t.page.__dict__.pop('_widths', None)
            t.page._elastic = Mock(spec=ElasticColumn)

            ret = t.page._widths

            t.page._elastic.fit.assert_called_once_with(
                content_widths.return_value
            )
            t.assertIs(ret, t.page._elastic.fit.return_value)

    @patch.object(Page, '_rows', new_callable=PropertyMock)
    def test_content_widths(t, rows: PropertyMock) -> None:
        with t.subTest('the widest cell of any row'):
            rows.return_value = [('1', 'A cell'), ('12345', 'Another')]
            ret = t.page._content_widths
            t.assertEqual(ret, [5, 7])

        with t.subTest('the column name counts too'):
            rows.reset_mock()
            rows.return_value = [('1', 'A')]
            ret = t.page._content_widths
            t.assertEqual(ret, [len('NUM'), len('TEXT')])

        with t.subTest('with no rows, the names alone'):
            rows.reset_mock()
            rows.return_value = []
            ret = t.page._content_widths
            t.assertEqual(ret, [len('NUM'), len('TEXT')])

    def test_rows(t) -> None:
        ret = t.page._rows
        # The rows of every section, in the order of the page.
        t.assertEqual(ret, [('1', 'A cell'), ('12345', 'A'), ('2', 'Another')])


class ElasticColumnTests(TestCase):
    """Unit tests for battodo.table.ElasticColumn."""

    def test_fit(t) -> None:
        # The indent, the gap and the other column take 9 of each line.
        cases = {
            'the room left over, when the column needs more': (29, 20),
            'no more than the column needs, when there is more': (100, 40),
            'the minimum, when the line has less room than that': (12, 8),
        }

        for name, (line_width, expected) in cases.items():
            with t.subTest(name):
                column = ElasticColumn(1, minimum=8, line_width=line_width)
                ret = column.fit([5, 40])
                t.assertEqual(ret, [5, expected])

        with t.subTest('a short column still gets the minimum'):
            column = ElasticColumn(1, minimum=8, line_width=100)
            ret = column.fit([5, 4])
            t.assertEqual(ret, [5, 8])

        with t.subTest('the widths passed in stay as they are'):
            widths = [5, 40]
            ElasticColumn(1, minimum=8, line_width=29).fit(widths)
            t.assertEqual(widths, [5, 40])


class PageTextTests(TestCase):
    """Unit tests for battodo.table.page_text."""

    def test_header(t) -> None:
        ret = page_text('a-header', [])
        t.assertEqual(ret, 'a-header')

    def test_tables(t) -> None:
        tables: list[Table] = [
            table('a-heading', 'a-line', 'another-line'),
            table('another-heading', 'a-last-line'),
        ]

        ret = page_text('a-header', tables)

        t.assertEqual(
            ret,
            'a-header\n'
            '\n'
            'a-heading\n'
            'a-line\n'
            'another-line\n'
            '\n'
            'another-heading\n'
            'a-last-line',
        )


class TableTests(TestCase):
    """Unit tests for battodo.table.Table."""

    def setUp(t) -> None:
        t.tb = Table(
            'another-list',
            COLUMNS,
            ALIGN,
            [CELLS],
            WIDTHS,
            # Default: hidden=0,
        )

    @patch.object(Table, 'lines', new_callable=PropertyMock)
    @patch.object(Table, 'heading', new_callable=PropertyMock)
    def test_text(t, heading: PropertyMock, lines: PropertyMock) -> None:
        heading.return_value = 'a-heading'
        lines.return_value = ['a-line', 'another-line']

        ret = t.tb.text

        t.assertEqual(ret, 'a-heading\na-line\nanother-line')

    def test_title(t) -> None:
        with t.subTest('a plain name is capitalized'):
            t.tb._name = 'list'
            ret = t.tb._title
            t.assertEqual(ret, 'List')

        with t.subTest('a hyphen reads as the space it stands in for'):
            t.tb._name = 'another-list'
            ret = t.tb._title
            t.assertEqual(ret, 'Another list')

    def test_heading(t) -> None:
        with t.subTest('the title sits in a rule spanning the table'):
            ret = t.tb.heading
            t.assertEqual(ret, '── Another list ' + '─' * 12)

        with t.subTest('which is as wide as the table itself'):
            ret = t.tb.heading
            t.assertEqual(len(ret), 2 + 24 + 2)

        with t.subTest('a table too narrow for the title is not padded'):
            # The rule would have to run backwards to fit. A heading
            # that overruns its own narrow table beats one that wraps,
            # and a negative count must not eat the title.
            t.tb._widths = [1, 1]
            ret = t.tb.heading
            t.assertEqual(ret, '── Another list ')

    def test_lines(t) -> None:
        with t.subTest('the column names lead, then a line per row'):
            ret = t.tb.lines
            t.assertEqual(ret, ['   NUM  TEXT', '   4.2  A cell'])

        with t.subTest('an abridged table says how much it holds back'):
            t.tb._hidden = 3
            ret = t.tb.lines
            t.assertEqual(ret[-1], '  … and 3 more')

    def test__line(t) -> None:
        with t.subTest('cells are padded and aligned to the widths'):
            ret = t.tb._line(CELLS)
            t.assertEqual(ret, '   4.2  A cell')

        with t.subTest('trailing space is not left on the line'):
            ret = t.tb._line(('4.2', ''))
            t.assertEqual(ret, '   4.2')

        with t.subTest('a cell too wide for its column is clipped'):
            ret = t.tb._line(('12345', 'A' * 40))
            t.assertEqual(ret, '  123…  ' + 'A' * 19 + '…')

        with t.subTest('each column aligns the way the table says'):
            t.tb._align = ('<', '<')
            ret = t.tb._line(CELLS)
            t.assertEqual(ret, '  4.2   A cell')

    def test_name(t) -> None:
        ret = t.tb._name
        t.assertEqual(ret, 'another-list')

    def test_columns(t) -> None:
        ret = t.tb._columns
        t.assertEqual(ret, COLUMNS)

    def test_align(t) -> None:
        ret = t.tb._align
        t.assertEqual(ret, ALIGN)

    def test_rows(t) -> None:
        ret = t.tb._rows
        t.assertEqual(ret, [CELLS])

    def test_widths(t) -> None:
        ret = t.tb._widths
        t.assertEqual(ret, WIDTHS)

    def test_hidden(t) -> None:
        ret = t.tb._hidden
        t.assertEqual(ret, 0)


class TableWidthTests(TestCase):
    """Unit tests for battodo.table.table_width."""

    def test_columns(t) -> None:
        ret = table_width([1, 1, 1, 1, 1])

        # Two of indent, the cells themselves, and a gap between each
        # neighbouring pair.
        t.assertEqual(ret, 2 + 5 + 8)

    def test_gaps(t) -> None:
        ret = table_width([10, 20])

        # Two columns have one pair of neighbours between them.
        t.assertEqual(ret, 2 + 30 + 2)


class ClipTests(TestCase):
    """Unit tests for battodo.table._clip."""

    def test_fits(t) -> None:
        ret = _clip('abc', 3)
        t.assertEqual(ret, 'abc')

    def test_cut(t) -> None:
        ret = _clip('abcdef', 3)

        with t.subTest('text too long is cut, and says so'):
            t.assertEqual(ret, 'ab…')

        with t.subTest('the mark counts towards the width'):
            t.assertEqual(len(ret), 3)


class ColumnWidthsTests(TestCase):
    """Unit tests for battodo.table.column_widths."""

    def test_cells(t) -> None:
        ret = column_widths(COLUMNS, [('1', 'A cell'), ('12345', 'Another')])
        t.assertEqual(ret, [5, 7])

    def test_names(t) -> None:
        ret = column_widths(COLUMNS, [('1', 'A')])
        t.assertEqual(ret, [len('NUM'), len('TEXT')])

    def test_no_rows(t) -> None:
        ret = column_widths(COLUMNS, [])
        t.assertEqual(ret, [len('NUM'), len('TEXT')])
