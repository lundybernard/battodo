from datetime import date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..selection import (
    TOP_N,
    Category,
    Row,
    Selection,
    SelectionJsonView,
    SourceError,
    _CategoryJsonView,
    _RowJsonView,
)

SRC = 'battodo.view.selection'
TODAY = date(2026, 8, 5)


class SelectionTests(TestCase):
    """Unit tests for battodo.view.selection.Selection."""

    def setUp(t) -> None:
        t.source = Mock(spec=['path'])
        t.s = Selection(
            t.source,
            at('2026-08-05T10:30'),
            show_all=False,
            # Default: top_n=TOP_N,
        )

    def todo(t, name: str, *, parked: bool = False) -> Mock:
        """A stand-in list, holding only what a selection reads off one."""
        found = Mock(spec=['name', 'parked', 'order'])
        found.name = name
        found.parked = parked
        found.order = (0, name)
        return found

    def test_today(t) -> None:
        ret = t.s.today
        t.assertEqual(ret, TODAY)

    def test_limit(t) -> None:
        with t.subTest('an abridged view stops at the top few'):
            ret = t.s._limit
            t.assertEqual(ret, TOP_N)

        with t.subTest('an explicit count replaces the default'):
            t.s._top_n = 2
            ret = t.s._limit
            t.assertEqual(ret, 2)

        with t.subTest('asking for everything lifts the limit'):
            t.s._show_all = True
            ret = t.s._limit
            t.assertIsNone(ret)

    def test__refusal(t) -> None:
        resolved = Mock(spec=['path'], path=MagicMock(spec=Path))
        resolved.path.__str__.return_value = '/a-source'
        t.s._resolved = resolved

        with t.subTest('a directory that is not there'):
            resolved.path.is_dir.return_value = False
            ret = t.s._refusal
            t.assertEqual(ret, 'todo source directory not found: /a-source')

        with t.subTest('a directory that holds no todo list'):
            resolved.reset_mock()
            resolved.path.is_dir.return_value = True

            ret = t.s._refusal

            t.assertEqual(
                ret,
                'no todo lists (no file with a "## Open" heading) '
                'in: /a-source',
            )

    @patch(f'{SRC}.TodoSource', autospec=True)
    def test__resolved(t, todo_source: MagicMock) -> None:
        t.source.path = Mock(spec=Path)

        # Two reads: one source answers every reader.
        ret = t.s._resolved
        t.assertIs(ret, todo_source.return_value)

        again = t.s._resolved
        t.assertIs(again, ret)
        todo_source.assert_called_once_with(t.source.path.resolve.return_value)

    def test_active(t) -> None:
        t.s._schedule = Mock(spec=['active'], active={'a-list'})
        ret = t.s.active
        t.assertEqual(ret, {'a-list'})

    @patch(f'{SRC}.Schedule', autospec=True)
    def test__schedule(t, schedule: MagicMock) -> None:
        with t.subTest('no windows and no always-open names by default'):
            ret = t.s._schedule

            t.assertIs(ret, schedule.return_value)
            schedule.assert_called_once_with(
                t.s.now, windows='', always_active=''
            )

        with t.subTest('the configured text, in one schedule for two reads'):
            schedule.reset_mock()
            t.s.__dict__.pop('_schedule', None)
            t.s._raw_windows = 'some-windows'
            t.s._raw_always_active = 'some-names'

            first, second = t.s._schedule, t.s._schedule

            t.assertIs(first, second)
            schedule.assert_called_once_with(
                t.s.now, windows='some-windows', always_active='some-names'
            )

    @patch(f'{SRC}.parse_curve', autospec=True)
    def test_curve(t, parse_curve: MagicMock) -> None:
        ret = t.s._curve

        # Decoded from the default, since the fixture names no curve.
        t.assertIs(ret, parse_curve.return_value)
        parse_curve.assert_called_once_with('-30:0.5, -7:1.0, 0:2.0, 14:4.0')

    @patch.object(Selection, '_refusal', new_callable=PropertyMock)
    def test__lists(t, refusal: PropertyMock) -> None:
        refusal.return_value = 'the reason'
        t.s._resolved = Mock(spec=['lists'], lists=[])

        with t.subTest('a source that yields no list is an error'):
            with t.assertRaises(SourceError) as caught:
                _ = t.s._lists

            t.assertEqual(str(caught.exception), 'the reason')

        with t.subTest('every list of the source, in display order'):
            later, earlier = t.todo('study'), t.todo('work')
            later.order, earlier.order = (2, 'study'), (0, 'work')
            t.s._resolved.lists = [later, earlier]

            ret = t.s._lists

            t.assertEqual(ret, [earlier, later])

    def test__shows(t) -> None:
        t.s._schedule = Mock(spec=['shuts'])
        t.s._schedule.shuts.side_effect = lambda name: name == 'another-list'

        cases = {
            'a category that the schedule does not shut shows': (
                t.todo('a-list'),
                True,
            ),
            'a category that the schedule shuts does not': (
                t.todo('another-list'),
                False,
            ),
            'a list that opted out never shows': (
                t.todo('a-list', parked=True),
                False,
            ),
        }
        for name, (found, expected) in cases.items():
            with t.subTest(name):
                ret = t.s._shows(found)
                t.assertEqual(ret, expected)

        t.s._show_all = True
        everything = {
            'asking for everything reaches past a shut window': (
                t.todo('another-list'),
                True,
            ),
            'an open one is unaffected by the asking': (
                t.todo('a-list'),
                True,
            ),
            'and a list that opted out is still not shown': (
                t.todo('backlog', parked=True),
                False,
            ),
        }
        for name, (found, expected) in everything.items():
            with t.subTest(name):
                ret = t.s._shows(found)
                t.assertEqual(ret, expected)

    @patch.object(Selection, '_shows', autospec=True)
    @patch.object(Selection, '_every_category', new_callable=PropertyMock)
    def test_categories(
        t,
        every_category: PropertyMock,
        shows: MagicMock,
    ) -> None:
        shown, shut, empty = (
            Mock(spec=['todo', 'rows'], todo=todo, rows=rows)
            for todo, rows in (
                (sentinel.shown, [sentinel.row]),
                (sentinel.shut, [sentinel.row]),
                (sentinel.empty, []),
            )
        )
        every_category.return_value = [shown, shut, empty]
        shows.side_effect = lambda _, todo: todo is not sentinel.shut

        ret = t.s.categories

        # Neither a list the view does not show, nor one with no open task.
        t.assertEqual(ret, [shown])

    @patch(f'{SRC}.Category', autospec=True)
    def test__every_category(t, category: MagicMock) -> None:
        listed, parked = t.todo('a-list'), t.todo('another-list', parked=True)
        t.s._lists = [listed, parked]
        t.s._curve = sentinel.curve
        category.side_effect = [sentinel.category, sentinel.parked]

        ret = t.s._every_category

        # Each ranks its list on the selection's day and curve.
        t.assertEqual(ret, [sentinel.category, sentinel.parked])
        t.assertEqual(
            category.mock_calls,
            [
                call(listed, TODAY, sentinel.curve, TOP_N),
                call(parked, TODAY, sentinel.curve, TOP_N),
            ],
        )


class SelectionFromConfigTests(TestCase):
    """Unit tests for battodo.view.selection.Selection.from_config.

    The decode from configuration strings to what a selection takes.
    """

    full_view: MagicMock
    TodoSource: MagicMock

    def setUp(t) -> None:
        for target in ('full_view', 'TodoSource'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.full_view.return_value = False
        t.TodoSource.from_config.return_value = sentinel.source

        t.now = at('2026-08-05T10:30')
        t.conf = Mock(spec=['view'])
        t.conf.view = Mock(
            spec=[
                'top',
                'all',
                'rank_due_curve',
                'windows',
                'always_active',
            ]
        )
        t.conf.view.top = '2'
        t.conf.view.all = 'false'
        t.conf.view.rank_due_curve = 'a-curve'
        t.conf.view.windows = 'some-windows'
        t.conf.view.always_active = 'some-names'

    def test_from_config(t) -> None:
        selection = Selection.from_config(t.conf, t.now, show_all=True)

        with t.subTest('the source is the one the configuration names'):
            t.TodoSource.from_config.assert_called_once_with(t.conf)
            t.assertIs(selection._source, sentinel.source)

        with t.subTest('the clock is the one it was given'):
            t.assertEqual(selection.now, t.now)

        with t.subTest('the count is read as a number'):
            t.assertEqual(selection._top_n, 2)

        with t.subTest('the flag is the one given'):
            t.assertTrue(selection._show_all)

        with t.subTest('view.all is decoded, also under the flag'):
            t.full_view.assert_called_once_with('false')

        with t.subTest('the curve is carried as written'):
            t.assertEqual(selection._raw_curve, 'a-curve')

        with t.subTest('and so are the schedule fields'):
            t.assertEqual(selection._raw_windows, 'some-windows')
            t.assertEqual(selection._raw_always_active, 'some-names')

        with t.subTest('a decoded true shows every item without the flag'):
            t.full_view.return_value = True
            shown = Selection.from_config(t.conf, t.now, show_all=False)
            t.assertTrue(shown._show_all)

        with t.subTest('a decoded false leaves the choice to the flag'):
            t.full_view.return_value = False
            abridged = Selection.from_config(t.conf, t.now, show_all=False)
            t.assertFalse(abridged._show_all)

        with t.subTest('a schedule field the lookup cannot find is empty'):
            t.conf.view = Mock(spec=['top', 'all', 'rank_due_curve'])
            t.conf.view.top = '2'
            t.conf.view.all = 'false'
            t.conf.view.rank_due_curve = 'a-curve'

            unset = Selection.from_config(t.conf, t.now, show_all=True)

            t.assertEqual(unset._raw_windows, '')
            t.assertEqual(unset._raw_always_active, '')

        with t.subTest('a count below one is refused'):
            t.conf.view.top = '0'
            with t.assertRaises(ValueError):
                Selection.from_config(t.conf, t.now, show_all=False)


class CategoryTests(TestCase):
    """Unit tests for battodo.view.selection.Category."""

    def setUp(t) -> None:
        t.todo = Mock(spec=['name', 'document'])
        t.todo.name = 'work'
        t.c = Category(t.todo, TODAY, sentinel.curve, 2)
        t.rows = [getattr(sentinel, f'row_{n}') for n in range(6)]

    def test_name(t) -> None:
        ret = t.c.name
        t.assertEqual(ret, 'work')

    @patch.object(Category, '_open_rows', new_callable=PropertyMock)
    def test_rows(t, open_rows: PropertyMock) -> None:
        with t.subTest('the rows come back in the order their keys give'):
            low, high = Mock(spec=['key']), Mock(spec=['key'])
            low.key = (-1.0, 'zzzz', 'Low')
            high.key = (-5.0, 'zzzz', 'High')
            open_rows.return_value = [low, high]

            ret = t.c.rows

            t.assertEqual(ret, [high, low])

        with t.subTest('a list with nothing open comes back empty'):
            t.c.__dict__.pop('rows', None)
            open_rows.return_value = []

            ret = t.c.rows

            t.assertEqual(ret, [])

    def test__open_rows(t) -> None:
        t.todo.document = Mock(spec=['tasks'])
        t.todo.document.tasks = [
            stored('An open task'),
            stored('A finished task', done=True),
            stored('A later recurrence', due='2026-08-20', repeat='7d'),
        ]

        ret = t.c._open_rows

        # Every open task is shown, a recurrence due later included:
        # its due date lowers its rank instead of hiding it.
        t.assertEqual(
            [row.task.title for row in ret],
            ['An open task', 'A later recurrence'],
        )
        t.assertEqual([row.today for row in ret], [TODAY] * 2)
        t.assertEqual([row._curve for row in ret], [sentinel.curve] * 2)

    def test_shown(t) -> None:
        t.c.rows = t.rows

        with t.subTest('a limit takes the top of the list'):
            ret = t.c.shown
            t.assertEqual(ret, t.rows[:2])

        with t.subTest('no limit shows every one'):
            t.c._limit = None
            ret = t.c.shown
            t.assertEqual(ret, t.rows)

        with t.subTest('a limit past the end shows every one too'):
            t.c._limit = 99
            ret = t.c.shown
            t.assertEqual(ret, t.rows)

    def test_hidden(t) -> None:
        t.c.rows = t.rows

        with t.subTest('what the limit held back is counted'):
            ret = t.c.hidden
            t.assertEqual(ret, 4)

        with t.subTest('nothing is held back without a limit'):
            t.c._limit = None
            ret = t.c.hidden
            t.assertEqual(ret, 0)


class RowTests(TestCase):
    """Unit tests for battodo.view.selection.Row."""

    rank: MagicMock
    multiplier: MagicMock
    parse_date: MagicMock

    def setUp(t) -> None:
        patches = ['rank', 'multiplier', 'parse_date']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)

        t.rank.return_value = 4.25
        t.multiplier.return_value = 3.0
        t.parse_date.return_value = None

        t.task = Mock(spec=['title', 'earliest_due', 'children'])
        t.task.title = 'A task'
        t.task.earliest_due = None
        t.task.children = []

        t.r = Row(t.task, TODAY, sentinel.curve)

    def test_key(t) -> None:
        with t.subTest('an undated task sorts behind every dated one'):
            ret = t.r.key
            t.assertEqual(ret, (-4.25, 'zzzz', 'A task'))

        with t.subTest('the earliest date takes the place the marker held'):
            t.r.__dict__.pop('key', None)
            t.task.earliest_due = '2026-08-20'

            ret = t.r.key

            t.assertEqual(ret, (-4.25, '2026-08-20', 'A task'))

    def test_rank(t) -> None:
        ret = t.r.rank

        t.assertEqual(ret, 4.25)
        t.rank.assert_called_once_with(t.task, TODAY, sentinel.curve)

    def test_priority(t) -> None:
        ret = t.r.priority

        t.assertEqual(ret, 3.0)
        t.multiplier.assert_called_once_with(t.task)

    def test_subtasks(t) -> None:
        with t.subTest('a task with nothing open under it counts none'):
            ret = t.r.subtasks
            t.assertEqual(ret, 0)

        with t.subTest('otherwise the open children are counted'):
            t.r.__dict__.pop('subtasks', None)
            t.r._open_children = [sentinel.child, sentinel.child]

            ret = t.r.subtasks

            t.assertEqual(ret, 2)

    def test__open_children(t) -> None:
        finished, open_child = Mock(spec=['done']), Mock(spec=['done'])
        finished.done = True
        open_child.done = False
        t.task.children = [finished, open_child]

        ret = t.r._open_children

        # A finished child does not count.
        t.assertEqual(ret, [open_child])

    def test_parsed_due(t) -> None:
        with t.subTest('the earliest date is read through the parser'):
            t.parse_date.return_value = date(2026, 8, 20)
            t.task.earliest_due = '2026-08-20'

            ret = t.r.parsed_due

            t.assertEqual(ret, date(2026, 8, 20))
            t.parse_date.assert_called_once_with('2026-08-20')

        with t.subTest('and one the parser cannot read comes back empty'):
            t.r.__dict__.pop('parsed_due', None)
            t.parse_date.return_value = None

            ret = t.r.parsed_due

            t.assertIsNone(ret)


class SelectionJsonViewTests(TestCase):
    """Unit tests for battodo.view.selection.SelectionJsonView."""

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
    """Unit tests for battodo.view.selection._CategoryJsonView."""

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
    """Unit tests for battodo.view.selection._RowJsonView."""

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
        t.task.tags = ['home']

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
                    'tags': ['home'],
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


def at(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def stored(
    title: str,
    *,
    done: bool = False,
    due: str | None = None,
    repeat: str | None = None,
) -> Mock:
    """A stand-in task, holding what a list reads off one."""
    found = Mock(spec=['title', 'done', 'due', 'repeat'])
    found.title = title
    found.done = done
    found.due = due
    found.repeat = repeat
    return found
