"""Behavioral tests for the views of a selection, against real files."""

from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from battodo.lists import TodoSource
from battodo.present import View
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
