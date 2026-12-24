"""Behavioral tests for the views of a selection, against real files."""

from json import loads
from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from battodo.lists import TodoSource
from battodo.present import SelectionJsonView, View
from battodo.view import Selection
from tests.environment import NOW
from tests.sources import source_dir, write

HEADER = 'Wednesday 2026-08-05 10:30'
LONG_TITLE = 'A very long task title that has to be clipped to fit'


class EmptyViewTests(TestCase):
    """Behavioral tests for battodo.present.View.text with no table."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def test_no_open_item_reads_as_no_items(t) -> None:
        write(t.source, 'a-list', '- [x] Done')
        ret = view_text(t.source)
        t.assertEqual(ret, f'{HEADER}\n\nno items')

    def test_new_source_reads_as_no_items(t) -> None:
        ret = view_text(t.source)
        t.assertEqual(ret, f'{HEADER}\n\nno items')

    def test_open_item_outside_its_window_adds_no_note(t) -> None:
        write(t.source, 'shut-list', '- [ ] A task')
        ret = view_text(t.source)
        t.assertEqual(ret, HEADER)

    def test_open_item_of_a_parked_list_adds_no_note(t) -> None:
        write(t.source, 'a-list', '- [ ] A task', parked=True)
        ret = view_text(t.source)
        t.assertEqual(ret, HEADER)


def view_text(source: Path) -> str:
    """The view of `source` at NOW, with the window of shut-list shut."""
    selection = Selection(
        TodoSource(source),
        NOW,
        show_all=False,
        windows='shut-list=sun 1-2',
    )
    return View(selection).text


class RenderedViewTests(TestCase):
    """Behavioral tests for battodo.present.View.text with a table.

    The layout reads the terminal width from COLUMNS first.
    """

    def setUp(t) -> None:
        t.source = source_dir(t)

    @patch.dict(environ, {'COLUMNS': '80'})
    def test_header_without_a_schedule_is_the_clock_alone(t) -> None:
        write(t.source, 'another-list', '- [ ] A shut category task [P:3]')
        write(t.source, 'a-list', '- [ ] An open category task [P:2]')

        ret = unscheduled_text(t.source)

        t.assertEqual(ret.split('\n')[0], HEADER)

    @patch.dict(environ, {'COLUMNS': '60'})
    def test_table_keeps_to_the_terminal_width(t) -> None:
        write(t.source, 'career', f'- [ ] {LONG_TITLE} [P:3]')

        ret = unscheduled_text(t.source)

        # The header line is prose, not columns.
        table = ret.split('\n')[1:]
        t.assertLessEqual(max(len(line) for line in table), 60)

    @patch.dict(environ, {'COLUMNS': '60'})
    def test_title_wider_than_its_table_is_clipped(t) -> None:
        write(t.source, 'career', f'- [ ] {LONG_TITLE} [P:3]')

        ret = unscheduled_text(t.source)

        t.assertNotIn(LONG_TITLE, ret)
        t.assertIn('…', ret)

    @patch.dict(environ, {'COLUMNS': '120'})
    def test_title_that_fits_its_table_is_whole(t) -> None:
        write(t.source, 'career', f'- [ ] {LONG_TITLE} [P:3]')
        ret = unscheduled_text(t.source)
        t.assertIn(LONG_TITLE, ret)


def unscheduled_text(source: Path) -> str:
    """The view of `source` at NOW, with no schedule."""
    selection = Selection(TodoSource(source), NOW, show_all=False)
    return View(selection).text


class SelectionJsonViewTests(TestCase):
    """Behavioral tests for battodo.present.SelectionJsonView.json."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def test_category_holds_five_tasks_by_default(t) -> None:
        write_seven_items(t.source)

        ret = loads(selection_json(t.source))

        tasks = ret['categories'][0]['tasks']
        t.assertEqual(tasks[-1]['title'], 'Item 5')

    def test_top_n_replaces_the_default(t) -> None:
        write_seven_items(t.source)
        selection = Selection(
            TodoSource(t.source), NOW, show_all=False, top_n=2
        )

        ret = loads(SelectionJsonView(selection).json)

        tasks = ret['categories'][0]['tasks']
        t.assertEqual(len(tasks), 2)

    def test_show_all_emits_every_task(t) -> None:
        write_seven_items(t.source)

        ret = loads(selection_json(t.source, show_all=True))

        tasks = ret['categories'][0]['tasks']
        t.assertEqual(len(tasks), 7)

    def test_show_all_holds_nothing_back(t) -> None:
        write_seven_items(t.source)
        ret = loads(selection_json(t.source, show_all=True))
        t.assertEqual(ret['categories'][0]['hidden'], 0)

    def test_task_names_its_list(t) -> None:
        write_seven_items(t.source)

        ret = loads(selection_json(t.source))

        tasks = ret['categories'][0]['tasks']
        t.assertEqual({task['list'] for task in tasks}, {'career'})

    def test_rank_carries_two_decimals(t) -> None:
        # Seven days over a 30-day scale is a repeating fraction, so
        # the raw rank has more decimals than the document publishes.
        write(
            t.source,
            'career',
            '- [ ] A fractional rank task [ADDED:2026-07-29]',
        )

        ret = loads(selection_json(t.source))

        task = ret['categories'][0]['tasks'][0]
        t.assertEqual(task['rank'], 1.23)
        t.assertNotEqual(task['rank'], 1 + 7 / 30)

    def test_document_is_indented_two_spaces_to_the_level(t) -> None:
        write(t.source, 'career', '- [ ] A single task [P:2]')

        ret = selection_json(t.source)

        lines = ret.split('\n')
        t.assertGreater(len(lines), 1)
        t.assertTrue(lines[1].startswith('  "'))
        t.assertFalse(lines[1].startswith('   '))


def write_seven_items(source: Path) -> None:
    """Write a list of seven open items, Item 1 to Item 7."""
    write(source, 'career', *(f'- [ ] Item {n} [P:3]' for n in range(1, 8)))


def selection_json(source: Path, *, show_all: bool = False) -> str:
    """The JSON view of `source` at NOW, with no schedule."""
    selection = Selection(TodoSource(source), NOW, show_all=show_all)
    return SelectionJsonView(selection).json
