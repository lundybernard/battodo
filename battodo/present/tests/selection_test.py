from datetime import UTC, date, datetime
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..selection import (
    Category,
    ElasticColumn,
    PageSection,
    Row,
    Selection,
    SelectionJsonView,
    View,
    _CategoryJsonView,
    _CategoryView,
    _RowJsonView,
    _RowView,
)

SRC = 'battodo.present.selection'
TODAY = date(2026, 8, 5)


def category(name: str, hidden: int = 0, rows: int = 1) -> Mock:
    """A stand-in category, holding what a view reads off one."""
    stub = Mock(spec=['name', 'shown', 'hidden'])
    stub.name = name
    stub.shown = [Mock(spec=Row) for _ in range(rows)]
    stub.hidden = hidden
    return stub


class ViewTests(TestCase):
    """Unit tests for battodo.present.selection.View."""

    get_terminal_size: MagicMock

    def setUp(t) -> None:
        patches = ['get_terminal_size']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)

        t.get_terminal_size.return_value.columns = 80

        t.selection = Mock(
            spec=['now', 'active', 'categories', 'empty'], empty=False
        )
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

    @patch.object(View, '_note', new_callable=PropertyMock)
    @patch.object(View, '_page', new_callable=PropertyMock)
    def test_text(t, page: PropertyMock, note: PropertyMock) -> None:
        page.return_value.text = 'a-page'
        note.return_value = ', a-note'

        ret = t.v.text

        t.assertEqual(ret, 'a-page, a-note')

    def test_note(t) -> None:
        with t.subTest('nothing, where a list has an open item'):
            ret = t.v._note
            t.assertEqual(ret, '')

        with t.subTest('no items, where none has'):
            t.selection.empty = True
            ret = t.v._note
            t.assertEqual(ret, '\n\nno items')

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
    """Unit tests for battodo.present.selection._CategoryView."""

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
    """Unit tests for battodo.present.selection._RowView."""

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


class SelectionJsonViewTests(TestCase):
    """Unit tests for battodo.present.selection.SelectionJsonView."""

    def setUp(t) -> None:
        t.selection = Mock(spec=Selection)
        t.selection.today = TODAY
        t.selection.active = {'work', 'career'}
        t.sjv = SelectionJsonView(t.selection)

    @patch(f'{SRC}.dumps', autospec=True)
    @patch.object(SelectionJsonView, '_data', new_callable=PropertyMock)
    def test_json(t, data: PropertyMock, dumps: MagicMock) -> None:
        ret = t.sjv.json
        # Serialized, indented for a person to read too.
        dumps.assert_called_once_with(data.return_value, indent=2)
        t.assertIs(ret, dumps.return_value)

    @patch.object(SelectionJsonView, '_categories', new_callable=PropertyMock)
    def test_data(t, categories: PropertyMock) -> None:
        category = Mock(spec=_CategoryJsonView)
        category.data = {'name': 'work'}
        categories.return_value = [category]

        ret = t.sjv._data

        with t.subTest('the day is recorded in its stored form'):
            t.assertEqual(ret['date'], '2026-08-05')

        with t.subTest('the active set reads in a settled order'):
            t.assertEqual(ret['active'], ['career', 'work'])

        with t.subTest('each category as its own view records it'):
            t.assertEqual(ret['categories'], [{'name': 'work'}])

        with t.subTest('the keys are the documented ones, in order'):
            t.assertEqual(list(ret), ['date', 'active', 'categories'])

    @patch(f'{SRC}._CategoryJsonView', autospec=True)
    def test__categories(t, category_json_view: MagicMock) -> None:
        first = Mock(spec=Category)
        second = Mock(spec=Category)
        t.selection.categories = [first, second]

        ret = t.sjv._categories

        # One per category, in the selection's order.
        t.assertEqual(ret, [category_json_view.return_value] * 2)
        t.assertEqual(
            category_json_view.call_args_list,
            [call(first), call(second)],
        )


class CategoryJsonViewTests(TestCase):
    """Unit tests for battodo.present.selection._CategoryJsonView."""

    def setUp(t) -> None:
        t.category = Mock(spec=Category)
        t.category.name = 'work'
        t.category.hidden = 0
        t.cjv = _CategoryJsonView(t.category)

    @patch.object(_CategoryJsonView, '_rows', new_callable=PropertyMock)
    def test_data(t, rows: PropertyMock) -> None:
        row = Mock(spec=_RowJsonView)
        row.data = {'title': 'task'}
        rows.return_value = [row]

        with t.subTest('a category carries its name and its tasks'):
            ret = t.cjv.data
            t.assertEqual(
                ret,
                {'name': 'work', 'hidden': 0, 'tasks': [{'title': 'task'}]},
            )

        with t.subTest('and it says how many it is holding back'):
            # Without the count, an abridged document reads exactly like
            # a complete one, and a reader cannot tell it should ask for
            # the rest.
            t.category.hidden = 4

            ret = t.cjv.data

            t.assertEqual(
                ret,
                {'name': 'work', 'hidden': 4, 'tasks': [{'title': 'task'}]},
            )

    @patch(f'{SRC}._RowJsonView', autospec=True)
    def test__rows(t, row_json_view: MagicMock) -> None:
        first = Mock(spec=Row)
        second = Mock(spec=Row)
        t.category.shown = [first, second]

        ret = t.cjv._rows

        # One per row the category shows, in its order.
        t.assertEqual(ret, [row_json_view.return_value] * 2)
        t.assertEqual(
            row_json_view.call_args_list,
            [call(first, 'work'), call(second, 'work')],
        )


class RowJsonViewTests(TestCase):
    """Unit tests for battodo.present.selection._RowJsonView."""

    def setUp(t) -> None:
        t.task = Mock(
            spec=[
                'task_id',
                'title',
                'loe',
                'due',
                'earliest_due',
                'added',
                'repeat',
                'tags',
            ]
        )
        t.task.task_id = 'ab12cd'
        t.task.title = 'A task'
        t.task.loe = 2
        t.task.due = None
        t.task.earliest_due = '2026-08-03'
        t.task.added = '2026-07-29'
        t.task.repeat = None
        t.task.tags = ['a-tag']

        t.row = Mock(spec=Row)
        t.row.task = t.task
        t.row.rank = 4.25
        t.row.priority = 3.0
        t.row.subtasks = 0
        t.rjv = _RowJsonView(t.row, 'work')

    def test_data(t) -> None:
        with t.subTest('every stored field is carried through verbatim'):
            ret = t.rjv.data
            t.assertEqual(
                ret,
                {
                    'list': 'work',
                    'id': 'ab12cd',
                    'title': 'A task',
                    'rank': 4.25,
                    'priority': 3.0,
                    'loe': 2,
                    'due': None,
                    'earliest_due': '2026-08-03',
                    'added': '2026-07-29',
                    'repeat': None,
                    'tags': ['a-tag'],
                    'subtasks': 0,
                },
            )

        with t.subTest('a rank is published to two decimal places'):
            t.row.rank = 1 + 7 / 30

            ret = t.rjv.data

            t.assertEqual(ret['rank'], 1.23)

        with t.subTest('the due date keeps its stored form, unlabelled'):
            t.task.due = '2026-08-04'
            ret = t.rjv.data
            t.assertEqual(ret['due'], '2026-08-04')

        with t.subTest('and open children are counted, not nested'):
            t.row.subtasks = 2

            ret = t.rjv.data

            t.assertEqual(ret['subtasks'], 2)
