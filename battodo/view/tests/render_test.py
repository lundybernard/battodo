from datetime import UTC, date, datetime
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..render import (
    ElasticColumn,
    PageSection,
    Row,
    View,
    _CategoryView,
    _RowView,
)

SRC = 'battodo.view.render'
TODAY = date(2026, 8, 5)


def category(name: str, hidden: int = 0, rows: int = 1) -> Mock:
    """A stand-in category, holding what a view reads off one."""
    stub = Mock(spec=['name', 'shown', 'hidden'])
    stub.name = name
    stub.shown = [Mock(spec=Row) for _ in range(rows)]
    stub.hidden = hidden
    return stub


class ViewTests(TestCase):
    """Unit tests for battodo.view.render.View."""

    get_terminal_size: MagicMock

    def setUp(t) -> None:
        patches = ['get_terminal_size']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)

        t.get_terminal_size.return_value.columns = 80

        t.selection = Mock(spec=['now', 'active', 'categories'])
        t.selection.now = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)
        t.selection.active = {'work', 'study'}
        t.selection.categories = [category('work')]

        t.v = View(t.selection)

    @patch.object(View, '_active', new_callable=PropertyMock)
    @patch.object(View, '_stamp', new_callable=PropertyMock)
    def test_header(t, stamp: PropertyMock, active: PropertyMock) -> None:
        stamp.return_value = 'a-stamp'
        active.return_value = 'a-list, another-list'

        with t.subTest('the stamp, then what is open'):
            ret = t.v._header
            t.assertEqual(ret, 'a-stamp — active: a-list, another-list')

        with t.subTest('with nothing active, the stamp alone'):
            stamp.reset_mock()
            active.reset_mock()
            t.selection.active = set()

            ret = t.v._header

            t.assertEqual(ret, 'a-stamp')

    def test_stamp(t) -> None:
        ret = t.v._stamp
        t.assertEqual(ret, 'Wednesday 2026-08-05 10:30')

    def test_active(t) -> None:
        # Given in the wrong order on purpose: a set would iterate in
        # whatever order it liked, which is no test of sorting.
        t.selection.active = ['work', 'study', 'career']
        ret = t.v._active
        t.assertEqual(ret, 'career, study, work')

    def test_columns(t) -> None:
        ret = t.v._columns

        t.assertEqual(ret, 80)
        t.get_terminal_size.assert_called_once_with()

    @patch.object(View, '_page', new_callable=PropertyMock)
    def test_text(t, page: PropertyMock) -> None:
        ret = t.v.text
        t.assertIs(ret, page.return_value.text)

    @patch(f'{SRC}.Page', autospec=True)
    @patch.object(View, '_task_column', new_callable=PropertyMock)
    @patch.object(View, '_sections', new_callable=PropertyMock)
    @patch.object(View, '_header', new_callable=PropertyMock)
    def test_page(
        t,
        header: PropertyMock,
        sections: PropertyMock,
        task_column: PropertyMock,
        page: MagicMock,
    ) -> None:
        ret = t.v._page

        page.assert_called_once_with(
            header.return_value,
            ('RANK', 'P', 'LOE', 'TASK', 'DUE'),
            ('>', '>', '>', '<', '<'),
            sections.return_value,
            task_column.return_value,
        )
        t.assertIs(ret, page.return_value)

    @patch(f'{SRC}._CategoryView', autospec=True)
    def test_sections(t, category_view: MagicMock) -> None:
        t.selection.categories = [category('work'), category('study')]

        ret = t.v._sections

        # One per category, in display order.
        t.assertEqual(ret, [category_view.return_value.section] * 2)
        t.assertEqual(
            category_view.call_args_list,
            [call(shown) for shown in t.selection.categories],
        )

    def test_task_column(t) -> None:
        ret = t.v._task_column
        # TASK is the fourth column, and it gives way to the terminal.
        t.assertEqual(ret, ElasticColumn(3, minimum=20, line_width=80))


class CategoryViewTests(TestCase):
    """Unit tests for battodo.view.render._CategoryView."""

    def setUp(t) -> None:
        t.category = category('a-list', hidden=4, rows=2)
        t.cv = _CategoryView(t.category)

    @patch.object(_CategoryView, '_rows', new_callable=PropertyMock)
    def test_section(t, rows: PropertyMock) -> None:
        ret = t.cv.section
        t.assertEqual(ret, PageSection('a-list', rows.return_value, hidden=4))

    @patch(f'{SRC}._RowView', autospec=True)
    def test_rows(t, row_view: MagicMock) -> None:
        ret = t.cv._rows

        # The cells of each row the category shows.
        t.assertEqual(ret, [row_view.return_value.cells] * 2)
        t.assertEqual(
            row_view.call_args_list,
            [call(row) for row in t.category.shown],
        )


class RowViewTests(TestCase):
    """Unit tests for battodo.view.render._RowView."""

    def setUp(t) -> None:
        t.task = Mock(spec=['title', 'loe', 'due', 'earliest_due'])
        t.task.title = 'A task'
        t.task.loe = 2
        t.task.due = None
        t.task.earliest_due = None

        t.row = Mock(spec=Row)
        t.row.task = t.task
        t.row.today = TODAY
        t.row.rank = 4.25
        t.row.priority = 3.0
        t.row.subtasks = 0
        t.row.parsed_due = None

        t.rv = _RowView(t.row)

    @patch.object(_RowView, '_due_mark', new_callable=PropertyMock)
    @patch.object(_RowView, '_due_label', new_callable=PropertyMock)
    @patch.object(_RowView, '_badge', new_callable=PropertyMock)
    def test_cells(
        t,
        badge: PropertyMock,
        due_label: PropertyMock,
        due_mark: PropertyMock,
    ) -> None:
        badge.return_value = ''
        due_label.return_value = ''
        due_mark.return_value = ''

        with t.subTest('rank and priority are shown to one decimal'):
            ret = t.rv.cells
            t.assertEqual(ret[:2], ('4.2', '3.0'))

        with t.subTest('the level of effort follows them'):
            ret = t.rv.cells
            t.assertEqual(ret[2], '2')

        with t.subTest('the title carries its badge'):
            badge.return_value = ' (+1)'
            ret = t.rv.cells
            t.assertEqual(ret[3], 'A task (+1)')

        with t.subTest('and the due column carries its label and its mark'):
            due_label.return_value = 'OVERDUE'
            due_mark.return_value = ' (+)'

            ret = t.rv.cells

            t.assertEqual(ret[4], 'OVERDUE (+)')

        with t.subTest('there is one cell for each of the five columns'):
            ret = t.rv.cells
            t.assertEqual(len(ret), 5)

    def test_loe(t) -> None:
        with t.subTest('a level of effort is shown when there is one'):
            ret = t.rv._loe
            t.assertEqual(ret, '2')

        with t.subTest('an unestimated task leaves its column empty'):
            t.task.loe = None
            ret = t.rv._loe
            t.assertEqual(ret, '')

    def test_badge(t) -> None:
        with t.subTest('a task with nothing outstanding wears no badge'):
            ret = t.rv._badge
            t.assertEqual(ret, '')

        with t.subTest('otherwise the badge carries the count'):
            t.row.subtasks = 2
            ret = t.rv._badge
            t.assertEqual(ret, ' (+2)')

    def test_due_label(t) -> None:
        cases = {
            'no due date reads as nothing at all': (None, None, ''),
            'a date already past is called out': (
                '2026-08-04',
                date(2026, 8, 4),
                'OVERDUE',
            ),
            'so is the day itself': ('2026-08-05', TODAY, 'TODAY'),
            'a date still ahead shows as written': (
                '2026-08-20',
                date(2026, 8, 20),
                '2026-08-20',
            ),
            'and a date the parser cannot read shows verbatim': (
                'YYYY-MM-DD',
                None,
                'YYYY-MM-DD',
            ),
        }

        for name, (due, parsed, expected) in cases.items():
            with t.subTest(name):
                t.task.earliest_due = due
                t.row.parsed_due = parsed
                ret = t.rv._due_label
                t.assertEqual(ret, expected)

    def test__due_mark(t) -> None:
        with t.subTest('no due date takes no mark'):
            ret = t.rv._due_mark
            t.assertEqual(ret, '')

        with t.subTest('nor does the date of the task itself'):
            t.task.due = '2026-08-20'
            t.task.earliest_due = '2026-08-20'

            ret = t.rv._due_mark

            t.assertEqual(ret, '')

        with t.subTest('the date of a subtask takes one'):
            t.task.due = '2026-08-20'
            t.task.earliest_due = '2026-08-04'

            ret = t.rv._due_mark

            t.assertEqual(ret, ' (+)')

    def test_row(t) -> None:
        ret = t.rv._row
        t.assertIs(ret, t.row)
