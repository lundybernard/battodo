"""Behavioral tests for the objects that the reads of the library return."""

from functools import partial
from shutil import copytree, rmtree
from typing import Any
from unittest import TestCase

from battodo.lib import get_completed, get_history, get_item, get_view
from battodo.present import (
    DigestJsonView,
    DigestView,
    HistoryJsonView,
    HistoryView,
    ItemJsonView,
    ItemView,
    SelectionJsonView,
    View,
)
from tests.environment import NOW, configured
from tests.sources import source_dir, write

from .refusals import source_and_fixture


class ReadTests(TestCase):
    """Behavioral tests for the reads of battodo.lib that return an object."""

    maxDiff = None

    def test_files(t) -> None:
        """A read needs no file after it returns: each form lays it out."""
        source, fixture = source_and_fixture(t)
        (fixture / 'completed.md').write_text(
            '2026-08-05 | a-list | DONE | A finished task\n', encoding='utf-8'
        )
        conf: Any = configured({'source_dir': str(source)})
        # Each case: the read, its text form, its JSON form.
        cases: dict[str, tuple[Any, Any, Any]] = {
            'get_view': (
                partial(get_view, show_all=True),
                View,
                SelectionJsonView,
            ),
            'get_item': (
                partial(get_item, selector='ta01aa'),
                ItemView,
                ItemJsonView,
            ),
            'get_history': (
                partial(get_history, selector='cl01aa'),
                HistoryView,
                HistoryJsonView,
            ),
            'get_completed': (
                partial(get_completed, period='week'),
                DigestView,
                DigestJsonView,
            ),
        }

        for name, (read, text_view, json_view) in cases.items():
            with t.subTest(name):
                copytree(fixture, source)
                held = read(conf, NOW)
                expected = (text_view(held).text, json_view(held).json)
                found = read(conf, NOW)
                rmtree(source)

                ret = (text_view(found).text, json_view(found).json)

                t.assertEqual(ret, expected)

    def test_due_label(t) -> None:
        """A row of a view holds the label of its earliest due date."""
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A late task [DUE:2026-08-04]',
            '- [ ] A task of the day [DUE:2026-08-05]',
            '- [ ] A later task [DUE:2026-08-20]',
            '- [ ] A parent [DUE:2026-08-20]',
            '  - [ ] A late step [DUE:2026-08-04]',
            '- [ ] An undated task',
        )
        conf: Any = configured({'source_dir': str(source)})

        ret = get_view(conf, NOW, show_all=True)

        labels = {
            row.task.title: (row.due_label, row.due_below)
            for row in ret.categories[0].rows
        }
        t.assertEqual(
            labels,
            {
                'A late task': ('OVERDUE', False),
                'A task of the day': ('TODAY', False),
                'A later task': ('2026-08-20', False),
                'A parent': ('OVERDUE', True),
                'An undated task': ('', False),
            },
        )
