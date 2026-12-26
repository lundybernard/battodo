from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..table import (
    ElasticColumn,
    Page,
    PageSection,
    _clip,
    _Table,
    _table_width,
)

SRC = 'battodo.present.table'
COLUMNS = ('NUM', 'TEXT')
ALIGN = ('>', '<')
# Two columns wide enough to lay a short row out without a cut.
WIDTHS = [4, 20]
# One short row's cells, in the order the columns run.
CELLS = ('4.2', 'A cell')


class PageTests(TestCase):
    """Unit tests for battodo.present.table.Page."""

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
                Mock(spec=_Table, text='a-table\na-line'),
                Mock(spec=_Table, text='another-table'),
            ]

            ret = t.page.text

            t.assertEqual(
                ret,
                'a-header\n\na-table\na-line\n\nanother-table',
            )

        with (
            t.subTest('the header reads as a terminal shows it'),
            patch(f'{SRC}.one_line', autospec=True) as one_line,
        ):
            tables.reset_mock()
            tables.return_value = []
            one_line.side_effect = 'shown {}'.format

            ret = t.page.text

            t.assertEqual(ret, 'shown a-header')

    @patch(f'{SRC}._Table', autospec=True)
    @patch.object(Page, '_widths', new_callable=PropertyMock)
    def test_tables(t, widths: PropertyMock, table: MagicMock) -> None:
        ret = t.page._tables

        # A table per section, each at the widths of the page.
        t.assertEqual(ret, [table.return_value] * 2)
        t.assertEqual(
            table.call_args_list,
            [
                call(section, COLUMNS, ALIGN, widths.return_value)
                for section in t.sections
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
        t.page._sections = [
            Mock(spec=['shown_rows'], shown_rows=[('1', 'A'), ('2', 'B')]),
            Mock(spec=['shown_rows'], shown_rows=[('3', 'C')]),
        ]

        ret = t.page._rows

        # The rows of every section, in the order of the page.
        t.assertEqual(ret, [('1', 'A'), ('2', 'B'), ('3', 'C')])


class PageSectionTests(TestCase):
    """Unit tests for battodo.present.table.PageSection."""

    @patch(f'{SRC}.one_line', autospec=True, side_effect='shown {}'.format)
    def test_shown_rows(t, one_line: MagicMock) -> None:
        section = PageSection('a-list', [('1', 'A'), ('2', 'B')])

        # The widths and the lines of a page each read the rows.
        ret = [section.shown_rows, section.shown_rows]

        expected = [('shown 1', 'shown A'), ('shown 2', 'shown B')]
        t.assertEqual(ret, [expected, expected])
        cells = [call('1'), call('A'), call('2'), call('B')]
        t.assertEqual(one_line.mock_calls, cells)


class ElasticColumnTests(TestCase):
    """Unit tests for battodo.present.table.ElasticColumn."""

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


class TableTests(TestCase):
    """Unit tests for battodo.present.table._Table."""

    def setUp(t) -> None:
        t.section = PageSection('another-list', [CELLS])
        t.tb = _Table(t.section, COLUMNS, ALIGN, WIDTHS)

    @patch.object(_Table, '_lines', new_callable=PropertyMock)
    @patch.object(_Table, '_heading', new_callable=PropertyMock)
    def test_text(t, heading: PropertyMock, lines: PropertyMock) -> None:
        heading.return_value = 'a-heading'
        lines.return_value = ['a-line', 'another-line']

        ret = t.tb.text

        t.assertEqual(ret, 'a-heading\na-line\nanother-line')

    def test_title(t) -> None:
        with t.subTest('a plain name is capitalized'):
            t.tb._section = PageSection('list', [])
            ret = t.tb._title
            t.assertEqual(ret, 'List')

        with t.subTest('a hyphen reads as the space it stands in for'):
            t.tb._section = PageSection('another-list', [])
            ret = t.tb._title
            t.assertEqual(ret, 'Another list')

        with (
            t.subTest('a name reads as a terminal shows it'),
            patch(f'{SRC}.one_line', autospec=True) as one_line,
        ):
            one_line.side_effect = 'shown {}'.format
            ret = t.tb._title
            t.assertEqual(ret, 'Shown another list')

    def test_heading(t) -> None:
        with t.subTest('the title sits in a rule spanning the table'):
            ret = t.tb._heading
            t.assertEqual(ret, '── Another list ' + '─' * 12)

        with t.subTest('which is as wide as the table itself'):
            ret = t.tb._heading
            t.assertEqual(len(ret), 2 + 24 + 2)

        with t.subTest('a table too narrow for the title is not padded'):
            # The rule would have to run backwards to fit. A heading
            # that overruns its own narrow table beats one that wraps,
            # and a negative count must not eat the title.
            t.tb._widths = [1, 1]
            ret = t.tb._heading
            t.assertEqual(ret, '── Another list ')

    def test_lines(t) -> None:
        with t.subTest('the column names lead, then a line per row'):
            ret = t.tb._lines
            t.assertEqual(ret, ['   NUM  TEXT', '   4.2  A cell'])

        with t.subTest('an abridged table says how much it holds back'):
            t.tb._section = PageSection('a-list', [CELLS], hidden=3)
            ret = t.tb._lines
            t.assertEqual(ret[-1], '  … and 3 more')

        with t.subTest('a cell reads as a terminal shows it'):
            t.tb._section = Mock(
                spec=['shown_rows', 'hidden'],
                shown_rows=[('4.2', 'A shown cell')],
                hidden=0,
            )

            ret = t.tb._lines

            t.assertEqual(ret[-1], '   4.2  A shown cell')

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

    def test_section(t) -> None:
        ret = t.tb._section
        t.assertIs(ret, t.section)

    def test_columns(t) -> None:
        ret = t.tb._columns
        t.assertEqual(ret, COLUMNS)

    def test_align(t) -> None:
        ret = t.tb._align
        t.assertEqual(ret, ALIGN)

    def test_widths(t) -> None:
        ret = t.tb._widths
        t.assertEqual(ret, WIDTHS)


class TableWidthTests(TestCase):
    """Unit tests for battodo.present.table._table_width."""

    def test_columns(t) -> None:
        ret = _table_width([1, 1, 1, 1, 1])

        # Two of indent, the cells themselves, and a gap between each
        # neighbouring pair.
        t.assertEqual(ret, 2 + 5 + 8)

    def test_gaps(t) -> None:
        ret = _table_width([10, 20])

        # Two columns have one pair of neighbours between them.
        t.assertEqual(ret, 2 + 30 + 2)


class ClipTests(TestCase):
    """Unit tests for battodo.present.table._clip."""

    def test_fits(t) -> None:
        ret = _clip('abc', 3)
        t.assertEqual(ret, 'abc')

    def test_cut(t) -> None:
        ret = _clip('abcdef', 3)

        with t.subTest('text too long is cut, and says so'):
            t.assertEqual(ret, 'ab…')

        with t.subTest('the mark counts towards the width'):
            t.assertEqual(len(ret), 3)
