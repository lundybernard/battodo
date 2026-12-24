"""Behavioral tests for a text view with no table, against real files."""

from pathlib import Path
from unittest import TestCase

from battodo.lists import TodoSource
from battodo.present import View
from battodo.view import Selection
from tests.integration.view_test import NOW, write
from tests.sources import source_dir

HEADER = 'Wednesday 2026-08-05 10:30'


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
