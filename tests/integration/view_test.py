"""Contract tests for the public rendering API, against real files.

One test per public name, one subtest per code path. Inputs are real
directories that hold real todo lists. This layer asserts return
values; interaction checks stay in the isolation tests beside the
code.
"""

from json import loads
from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from battodo.lists import TodoSource
from battodo.parser import TodoDocument
from battodo.present import SelectionJsonView, View
from battodo.rank import DEFAULT_DUE_CURVE, parse_curve
from battodo.view import Category, Row, Selection
from tests.environment import NOW
from tests.sources import (
    source_dir,
    temporary_source,
    write,
    write_seven_items,
)

# The width the layout probes, through the variable the terminal size
# reads first.
WIDTH = 80


class RenderedViewTests(TestCase):
    """Contract tests for battodo.present.View.text."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    @patch.dict(environ, {'COLUMNS': str(WIDTH)})
    def test_text(t) -> None:
        write_seven_items(t.source)

        with t.subTest('a count of what is held back ends the table'):
            ret = View(a_selection(t.source)).text
            t.assertEqual(
                ret,
                'Wednesday 2026-08-05 10:30\n'
                '\n'
                '── A list ─────────────────────────────────\n'
                '  RANK    P  LOE  TASK                  DUE\n'
                '   3.0  3.0       Item 1\n'
                '   3.0  3.0       Item 2\n'
                '   3.0  3.0       Item 3\n'
                '   3.0  3.0       Item 4\n'
                '   3.0  3.0       Item 5\n'
                '  … and 2 more',
            )

        with t.subTest('the count follows an explicit top_n'):
            selection = Selection(
                TodoSource(t.source), NOW, show_all=False, top_n=2
            )

            ret = View(selection).text

            t.assertEqual(ret.split('\n')[-1], '  … and 5 more')

        with t.subTest('with nothing held back, the last item ends the table'):
            ret = View(a_selection(t.source, show_all=True)).text
            t.assertEqual(ret.split('\n')[-1], '   3.0  3.0       Item 7')

        with temporary_source() as source:
            write(source, 'another-list', '- [ ] A shut category task [P:3]')
            write(source, 'a-list', '- [ ] An open category task [P:2]')
            write(
                source,
                'a-parked-list',
                '- [ ] A parked task [P:4]',
                parked=True,
            )

            with t.subTest('the header names only what is open now'):
                # Which categories are active is a fact about the clock.
                # Asking to see everything does not reopen their windows.
                ret = View(scheduled(source, show_all=True)).text
                t.assertEqual(
                    ret.split('\n')[0],
                    'Wednesday 2026-08-05 10:30 — active: a-list, a-third-list',
                )


def a_selection(source: Path, *, show_all: bool = False) -> Selection:
    """A selection of `source` at NOW, with no schedule."""
    return Selection(TodoSource(source), NOW, show_all=show_all)


def scheduled(source: Path, *, show_all: bool) -> Selection:
    """A selection of `source` under a schedule that is shut at NOW.

    At NOW, a Wednesday at 10:30, the window of another-list is shut
    and the window of a-list is open.
    """
    return Selection(
        TodoSource(source),
        NOW,
        show_all=show_all,
        windows='a-list=wed 10-11; another-list=mon-fri 17-21',
        always_active='a-third-list',
    )


class SelectionJsonViewTests(TestCase):
    """Contract tests for battodo.present.SelectionJsonView.json."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def test_json(t) -> None:
        write_seven_items(t.source)
        selection = Selection(TodoSource(t.source), NOW, show_all=False)

        ret = loads(SelectionJsonView(selection).json)

        # A reader that cannot tell an abridged document from a
        # complete one has no way of knowing to ask for the rest.
        t.assertEqual(list(ret), ['date', 'active', 'categories'])
        t.assertEqual(
            list(ret['categories'][0]),
            ['name', 'hidden', 'tasks'],
        )
        t.assertEqual(ret['categories'][0]['hidden'], 2)


class SelectionTests(TestCase):
    """Contract tests for battodo.view.Selection."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def test_categories(t) -> None:
        write(t.source, 'a-list', '- [ ] A dated task [P:2] [DUE:2026-09-30]')

        with t.subTest('the default curve ranks a far due date'):
            selection = Selection(TodoSource(t.source), NOW, show_all=False)
            ret = selection.categories
            t.assertAlmostEqual(ret[0].shown[0].rank, 1.0)

        with t.subTest('a curve given in its place decides instead'):
            selection = Selection(
                TodoSource(t.source),
                NOW,
                show_all=False,
                rank_due_curve='0:3.0',
            )

            ret = selection.categories

            t.assertAlmostEqual(ret[0].shown[0].rank, 6.0)

        with temporary_source() as source:
            # The parked list sorts first. The scan must step over it,
            # not stop at it.
            write(
                source,
                'a-parked-list',
                '- [ ] A parked task [P:5]',
                parked=True,
            )
            write(source, 'b-list', '- [ ] A task after the parked list [P:2]')
            write(source, 'd-list', '- [ ] The last task of all [P:2]')

            with t.subTest('a parked list is out, and every list after it in'):
                ret = a_selection(source).categories
                t.assertEqual(
                    values(ret),
                    [
                        ('b-list', ['A task after the parked list'], 0),
                        ('d-list', ['The last task of all'], 0),
                    ],
                )

        with temporary_source() as source:
            write(source, 'an-empty-list')
            write(source, 'a-closed-list', '- [x] A completed task [P:3]')
            write(source, 'an-open-list', '- [ ] A visible task [P:2]')

            with t.subTest('a list with no open item is no category'):
                ret = a_selection(source).categories
                t.assertEqual(
                    values(ret), [('an-open-list', ['A visible task'], 0)]
                )

        with temporary_source() as source:
            write_seven_items(source)
            five = ['Item 1', 'Item 2', 'Item 3', 'Item 4', 'Item 5']

            with t.subTest('five items show, and the others are held back'):
                ret = a_selection(source).categories
                t.assertEqual(values(ret), [('a-list', five, 2)])

            with t.subTest('an explicit top_n replaces the default'):
                selection = Selection(
                    TodoSource(source), NOW, show_all=False, top_n=2
                )

                ret = selection.categories

                t.assertEqual(
                    values(ret), [('a-list', ['Item 1', 'Item 2'], 5)]
                )

            with t.subTest('show_all keeps every item and holds back none'):
                ret = a_selection(source, show_all=True).categories
                t.assertEqual(
                    values(ret),
                    [('a-list', [*five, 'Item 6', 'Item 7'], 0)],
                )

        with temporary_source() as source:
            write(source, 'another-list', '- [ ] A shut category task [P:3]')
            write(source, 'a-list', '- [ ] An open category task [P:2]')
            open_list = ('a-list', ['An open category task'], 0)
            shut_list = ('another-list', ['A shut category task'], 0)

            with t.subTest('with no schedule, every list shows'):
                ret = a_selection(source).categories
                t.assertEqual(values(ret), [open_list, shut_list])

            with t.subTest('a shut window keeps its category out of view'):
                ret = scheduled(source, show_all=False).categories
                t.assertEqual(values(ret), [open_list])

            with t.subTest('asking for everything reaches past the windows'):
                ret = scheduled(source, show_all=True).categories
                t.assertEqual(values(ret), [open_list, shut_list])

            with t.subTest('though a list that opted out stays out even then'):
                write(
                    source,
                    'a-parked-list',
                    '- [ ] A parked task [P:4]',
                    parked=True,
                )

                ret = scheduled(source, show_all=True).categories

                t.assertEqual(values(ret), [open_list, shut_list])


def values(categories: list[Category]) -> list[tuple[str, list[str], int]]:
    """Each category: its name, the titles it shows, and its hidden count."""
    return [
        (
            category.name,
            [row.task.title for row in category.shown],
            category.hidden,
        )
        for category in categories
    ]


class RowTests(TestCase):
    """Contract tests for battodo.view.selection.Row."""

    def test_rank(t) -> None:
        default = parse_curve(DEFAULT_DUE_CURVE)
        cases = {
            # Eight weeks out, the default curve holds a task at its floor.
            'the default curve halves a far due date': (
                '- [ ] A dated task [P:2] [DUE:2026-09-30]',
                default,
                1.0,
            ),
            'a curve given in its place decides instead': (
                '- [ ] A dated task [P:2] [DUE:2026-09-30]',
                [(0, 3.0)],
                6.0,
            ),
            # Twenty days ahead, a recurrence ranks lower:
            # 5 x (0.5 + 0.5 x 10 / 23).
            'a recurrence due later is shown, ranked lower': (
                '- [ ] A recurring task [P:5] [DUE:2026-08-25] [REPEAT:90d]',
                default,
                5 * (0.5 + 0.5 * 10 / 23),
            ),
        }
        for name, (line, curve, expected) in cases.items():
            with t.subTest(name):
                task = TodoDocument(f'## Open\n{line}').tasks[0]
                row = Row(task, NOW.date(), curve)

                ret = row.rank

                t.assertAlmostEqual(ret, expected)
