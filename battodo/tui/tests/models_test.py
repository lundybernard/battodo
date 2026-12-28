from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from ..models import (
    Answer,
    Column,
    HomePage,
    Line,
    ListLine,
    ListPage,
    TaskKey,
    TaskLine,
    column_widths,
    position_after,
    position_of_task,
    with_notices,
)

SRC = 'battodo.tui.models'
WARNED: Answer[Any] = Answer(None, ('a\nwarning', 'another'), 'a\x1brefusal')
WARNINGS = 'a\ufffdrefusal\na\ufffdwarning\nanother'


class HomePageTests(TestCase):
    """Unit tests for battodo.tui.models.HomePage."""

    def setUp(t) -> None:
        t.work = a_category('side-work', a_row('One'), a_row('Two'), hidden=1)
        t.parked = a_category('attic', a_row('Three'), parked=True)
        t.selection = Mock(
            spec=['now', 'active', 'empty', 'categories', 'every_category'],
            now=datetime(2026, 8, 5, 10, 30, tzinfo=UTC),
            active={'work', 'a\nlist'},
            empty=False,
            categories=[t.work],
            every_category=[t.work, t.parked],
        )
        t.view: Answer[Any] = Answer(t.selection)
        t.page = HomePage(t.view, every_list=False)

    def test_banner(t) -> None:
        for label, answer, expected in (
            ('no warning', t.view, ''),
            ('warnings and a refusal', WARNED, WARNINGS),
        ):
            with t.subTest(label):
                t.page._view = answer
                ret = t.page.banner
                t.assertEqual(ret, expected)

    def test_heading(t) -> None:
        with t.subTest('open windows'):
            ret = t.page.heading
            t.assertEqual(
                ret, 'Wednesday 2026-08-05 10:30 — active: a\ufffdlist, work'
            )

        with t.subTest('no open window'):
            t.selection.active = set()
            ret = t.page.heading
            t.assertEqual(ret, 'Wednesday 2026-08-05 10:30')

        with t.subTest('a refusal'):
            t.page._view = WARNED
            ret = t.page.heading
            t.assertEqual(ret, '')

    @patch.dict(
        f'{SRC}.HEADINGS',
        {
            'no_list': 'no list, {read_again}',
            'no_open_task': 'no task, {read_again}',
            'no_open_task_shown': 'every list, {read_again}',
        },
    )
    @patch(f'{SRC}.said', autospec=True)
    def test_note(t, said: Mock) -> None:
        said.side_effect = lambda text: text.format(read_again='x')
        lists = [t.work]
        for label, answer, empty, every, every_list, expected in (
            ('a task', t.view, False, lists, False, ''),
            ('no list', t.view, True, [], False, 'no list, x'),
            ('no list, every list', t.view, True, [], True, 'no list, x'),
            ('no task', t.view, True, lists, False, 'no task, x'),
            ('every list', t.view, True, lists, True, 'every list, x'),
            ('a refusal', WARNED, True, [], False, ''),
        ):
            with t.subTest(label):
                t.page._view = answer
                t.page._every_list = every_list
                t.selection.empty = empty
                t.selection.every_category = every
                ret = t.page.note
                t.assertEqual(ret, expected)

    def test_lines(t) -> None:
        section = [
            ListLine('Side work', 'side-work', heading=True),
            a_line('One', 'side-work'),
            ListLine('… and 1 more', 'side-work', heading=False),
        ]
        with t.subTest('the lists of the view'):
            ret = t.page.lines
            t.assertEqual(ret, section)

        with t.subTest('every list'):
            t.page._every_list = True

            ret = t.page.lines

            parked = [
                ListLine('Attic (parked)', 'attic', heading=True),
                a_line('Three', 'attic'),
            ]
            t.assertEqual(ret, [*section, *parked])

        with t.subTest('a refusal'):
            t.page._view = WARNED
            ret = t.page.lines
            t.assertEqual(ret, [])


class ListPageTests(TestCase):
    """Unit tests for battodo.tui.models.ListPage."""

    def setUp(t) -> None:
        t.category = a_category('a\tlist', a_row('One'), hidden=1)
        other = a_category('other', a_row('Two'))
        t.selection = Mock(
            spec=['every_category'], every_category=[other, t.category]
        )
        t.view: Answer[Any] = Answer(t.selection)
        t.page = ListPage(t.view, 'a\tlist')

    def test_banner(t) -> None:
        gone = 'this list is not in the source any more'
        for label, answer, name, expected in (
            ('the list', t.view, 'a\tlist', ''),
            ('no such list', t.view, 'gone', gone),
            ('warnings and a refusal', WARNED, 'a\tlist', WARNINGS),
        ):
            with t.subTest(label):
                t.page._view = answer
                t.page._list_name = name
                ret = t.page.banner
                t.assertEqual(ret, expected)

    def test_heading(t) -> None:
        with t.subTest('a list'):
            ret = t.page.heading
            t.assertEqual(ret, 'A\ufffdlist — a\ufffdlist')

        with t.subTest('a parked list'):
            t.category.todo.parked = True
            ret = t.page.heading
            t.assertEqual(ret, 'A\ufffdlist (parked) — a\ufffdlist')

        for name in ('gone-list', 'gone list'):
            with t.subTest('no such list', name=name):
                t.page._list_name = name
                ret = t.page.heading
                t.assertEqual(ret, f'Gone list — {name}')

    def test_note(t) -> None:
        with t.subTest('a task'):
            ret = t.page.note
            t.assertEqual(ret, '')

        with t.subTest('no task'):
            t.category.rows = []
            ret = t.page.note
            t.assertEqual(ret, 'no items')

        with t.subTest('no such list'):
            t.page._list_name = 'gone'
            ret = t.page.note
            t.assertEqual(ret, '')

    def test_lines(t) -> None:
        with t.subTest('each task, the held back one too'):
            ret = t.page.lines
            t.assertEqual(ret, [a_line('One', 'a\tlist')])

        with t.subTest('three tasks with one title'):
            places = [('One', 0), ('Two', 0), ('One', 1), ('One', 2)]
            t.category.rows = [a_row(title) for title, _ in places]

            ret = t.page.lines

            t.assertEqual(
                [line.key for line in ret],
                [TaskKey('a\tlist', None, *place) for place in places],
            )

        with t.subTest('no such list'):
            t.page._list_name = 'gone'
            ret = t.page.lines
            t.assertEqual(ret, [])

        with t.subTest('a refusal'):
            t.page._view = WARNED
            ret = t.page.lines
            t.assertEqual(ret, [])


class TaskLineTests(TestCase):
    """Unit tests for the cells of a task line on a page."""

    def test_cells(t) -> None:
        for label, values, expected in (
            ('a bare task', {}, ('6.0', '3.0', '', 'One', '')),
            (
                'a task with an effort, subtasks and a due date',
                {
                    'loe': 8,
                    'subtasks': 2,
                    'due_label': 'OVERDUE',
                    'due_below': False,
                },
                ('6.0', '3.0', '8', 'One (+2)', 'OVERDUE'),
            ),
            (
                'the due date of a subtask',
                {'due_label': 'TODAY', 'due_below': True},
                ('6.0', '3.0', '', 'One', 'TODAY (+)'),
            ),
            (
                'unsafe characters',
                {'title': 'a\x1b[2J\nb', 'due_label': 'to\tday'},
                ('6.0', '3.0', '', 'a\ufffd[2J\ufffdb', 'to\ufffdday'),
            ),
        ):
            with t.subTest(label):
                category = a_category('a-list', a_row(**values))
                selection = Mock(
                    spec=['every_category'], every_category=[category]
                )
                page = ListPage(Answer(selection), 'a-list')

                (ret,) = page.lines

                t.assertEqual(ret.cells, expected)

    def test_tones(t) -> None:
        for label, overdue, expected in (
            ('a late task', True, ('', '', '', '', 'late')),
            ('a task that is not late', False, ('', '', '', '', '')),
        ):
            with t.subTest(label):
                category = a_category('a-list', a_row(overdue=overdue))
                selection = Mock(
                    spec=['every_category'], every_category=[category]
                )
                page = ListPage(Answer(selection), 'a-list')

                (ret,) = page.lines

                t.assertEqual(ret.tones, expected)

    def test_key(t) -> None:
        for task_id, title in (('ab12cd', None), (None, 'One'), ('', 'One')):
            with t.subTest(task_id=task_id):
                category = a_category('a-list', a_row('One', task_id=task_id))
                selection = Mock(
                    spec=['every_category'], every_category=[category]
                )
                page = ListPage(Answer(selection), 'a-list')

                (ret,) = page.lines

                t.assertEqual(ret.key, TaskKey('a-list', task_id, title, 0))
                t.assertEqual(ret.list_name, 'a-list')


class TaskKeyTests(TestCase):
    """Unit tests for battodo.tui.models.TaskKey."""

    def test_found_in(t) -> None:
        with_id = a_row('One', task_id='ab12cd')
        another = a_row('One', task_id='cd34ef')
        no_id, empty_id = a_row('One'), a_row('One', task_id='')
        key = TaskKey('b', 'ab12cd', None, 0)
        no_id_key = TaskKey('b', None, 'One', 0)
        empty_id_key = TaskKey('b', '', 'One', 0)
        for label, sought, rows, expected in (
            ('its own list first', key, (with_id, with_id, with_id), 'b'),
            ('its own list, no id', no_id_key, (no_id, no_id, no_id), 'b'),
            ('the first list', key, (with_id, another, another), 'a'),
            ('the last list', key, (another, no_id, with_id), 'c'),
            ('no list', key, (another, no_id, empty_id), 'b'),
            ('no list, no id', no_id_key, (no_id, another, with_id), 'b'),
            ('no list, an empty id', empty_id_key, (empty_id, no_id), 'b'),
            ('its own list is gone', key, (with_id,), 'a'),
        ):
            with t.subTest(label):
                categories = [
                    a_category(name, a_row('Two'), row)
                    for name, row in zip('abc', rows)
                ]
                selection = Mock(
                    spec=['every_category'], every_category=categories
                )

                ret = sought.found_in(Answer(selection))

                t.assertEqual(ret, replace(sought, list_name=expected))

        with t.subTest('a refusal'):
            ret = key.found_in(WARNED)
            t.assertEqual(ret, key)

    def test_row_in(t) -> None:
        row = a_row('One', task_id='ab12cd')
        another = a_row('One', task_id='cd34ef')
        selection = Mock(
            spec=['every_category'],
            every_category=[
                a_category('a', another, row),
                a_category('b', another),
            ],
        )
        view: Answer[Any] = Answer(selection)
        for label, name, answer, expected in (
            ('the open task', 'a', view, row),
            ('a task that is not open', 'b', view, None),
            ('no such list', 'gone', view, None),
            ('a refusal', 'a', WARNED, None),
        ):
            with t.subTest(label):
                ret = TaskKey(name, 'ab12cd', None, 0).row_in(answer)
                t.assertIs(ret, expected)


class WithNoticesTests(TestCase):
    """Unit tests for battodo.tui.models.with_notices."""

    def test_text(t) -> None:
        for label, notices, banner, expected in (
            ('neither', (), '', ''),
            ('no notice', (), 'a\nbanner', 'a\nbanner'),
            ('notices', ('a\nb', 'c'), '', 'a\ufffdb\nc'),
            ('both', ('a',), 'a\nbanner', 'a\na\nbanner'),
        ):
            with t.subTest(label):
                ret = with_notices(notices, banner)
                t.assertEqual(ret, expected)

    def test_length(t) -> None:
        text = 'a' * 250 + 'b' * 250
        for label, notice, expected in (
            ('at the limit', text, text),
            ('above it', f'{text}b', f'{"a" * 250}…{"b" * 250}'),
        ):
            with t.subTest(label):
                ret = with_notices((notice,), '')
                t.assertEqual(ret, expected)


class ColumnTests(TestCase):
    """Unit tests for battodo.tui.models.Column."""

    @patch(
        f'{SRC}.COLUMNS',
        (
            Column('RANK', 6, lambda row: str(row.rank)),
            Column('NEW', None, lambda row: f'{row.task.title}\nend'),
        ),
    )
    def test_cell(t) -> None:
        category = a_category('a-list', a_row('One'))
        selection = Mock(spec=['every_category'], every_category=[category])
        page = ListPage(Answer(selection), 'a-list')

        (ret,) = page.lines

        t.assertEqual(ret.cells, ('6.0', 'One\ufffdend'))

    @patch(
        f'{SRC}.COLUMNS',
        (
            Column('PLAIN', 6, lambda row: str(row.rank)),
            Column('TONED', 6, lambda row: '', tone=lambda row: row.due_label),
        ),
    )
    def test_tone(t) -> None:
        category = a_category('a-list', a_row(due_label='a tone'))
        selection = Mock(spec=['every_category'], every_category=[category])
        page = ListPage(Answer(selection), 'a-list')

        (ret,) = page.lines

        t.assertEqual(ret.tones, ('', 'a tone'))


class ColumnWidthsTests(TestCase):
    """Unit tests for battodo.tui.models.column_widths."""

    def test_wide_line(t) -> None:
        ret = column_widths(100)
        t.assertEqual(ret, (6, 4, 4, 64, 14))

    def test_narrow_line(t) -> None:
        ret = column_widths(45)
        t.assertEqual(ret, (6, 4, 4, 10, 14))


class PositionAfterTests(TestCase):
    """Unit tests for battodo.tui.models.position_after."""

    def setUp(t) -> None:
        t.lines: list[Line] = [
            ListLine('A list', 'a-list', heading=True),
            a_line('One', 'a-list'),
            ListLine('… and 1 more', 'a-list', heading=False),
        ]

    def test_same_line(t) -> None:
        for position, line in enumerate(t.lines):
            with t.subTest(position):
                ret = position_after(t.lines, line, 0)
                t.assertEqual(ret, position)

    def test_new_text(t) -> None:
        line = ListLine('… and 9 more', 'a-list', heading=False)
        ret = position_after(t.lines, line, 0)
        t.assertEqual(ret, 2)

    def test_line_gone(t) -> None:
        gone = a_line('Gone', 'a-list')
        for label, count, position, expected in (
            ('the old place', 3, 1, 1),
            ('past the end', 3, 7, 2),
            ('no line', 0, 7, -1),
        ):
            with t.subTest(label):
                ret = position_after(t.lines[:count], gone, position)
                t.assertEqual(ret, expected)


class PositionOfTaskTests(TestCase):
    """Unit tests for battodo.tui.models.position_of_task."""

    def test_position(t) -> None:
        lines: list[Line] = [
            ListLine('A list', 'a-list', heading=True),
            TaskLine((), (), TaskKey('a-list', None, 'One', 0)),
            TaskLine((), (), TaskKey('a-list', 'ab12cd', None, 0)),
        ]
        for task_id, position, expected in (
            ('ab12cd', 0, 2),
            ('ef56ab', 1, 1),
            ('ef56ab', None, None),
        ):
            with t.subTest(task_id, position=position):
                ret = position_of_task(lines, task_id, position)
                t.assertEqual(ret, expected)


def a_category(
    name: str, *rows: Mock, hidden: int = 0, parked: bool = False
) -> Mock:
    """A list of a view that holds back its last `hidden` rows."""
    category = Mock(
        spec=['name', 'todo', 'rows', 'shown', 'hidden'],
        todo=Mock(spec=['parked'], parked=parked),
        rows=list(rows),
        shown=list(rows[: len(rows) - hidden]),
        hidden=hidden,
    )
    # `name` as a keyword names the mock itself.
    category.name = name
    return category


def a_row(title: str = 'One', **values: Any) -> Mock:
    """A row of a view. `values` replaces a value of it, or of its task."""
    task = {'title': title, 'loe': None, 'task_id': None}
    row = {
        'rank': 6.0,
        'priority': 3.0,
        'subtasks': 0,
        'due_label': '',
        'due_below': False,
        'overdue': False,
    }
    task |= {name: values[name] for name in task.keys() & values.keys()}
    row |= {name: values[name] for name in row.keys() & values.keys()}
    return Mock(spec=[*row, 'task'], task=Mock(spec=list(task), **task), **row)


def a_line(title: str, list_name: str) -> TaskLine:
    """The line of `a_row(title)` in the list `list_name`."""
    cells = ('6.0', '3.0', '', title, '')
    return TaskLine(cells, ('',) * 5, TaskKey(list_name, None, title, 0))
