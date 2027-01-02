"""Behavioral tests for the objects that the reads of the library return."""

from datetime import date
from functools import partial
from json import dumps, loads
from shutil import copytree, rmtree
from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import (
    complete_item,
    get_closed_tasks,
    get_completed,
    get_history,
    get_item,
    get_lists,
    get_view,
    update_item,
)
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
from battodo.refusal import RefusalError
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

    def test_lists(t) -> None:
        """Each list holds its open tasks, and needs no file to give them."""
        source = source_dir(t)
        write(source, 'chores')
        write(source, 'a-parked-list', '- [ ] A parked task', parked=True)
        write(
            source,
            'work',
            '- [ ] A task [P:1]',
            '  - [ ] A step',
            '- [x] A closed task',
            '- [ ] An urgent task [P:5]',
        )
        conf: Any = configured({'source_dir': str(source), 'top': '1'})

        ret = get_lists(conf, NOW)

        rmtree(source)
        lists = [(each.name, each.todo.parked, tasks(each)) for each in ret]
        t.assertEqual(
            lists,
            [
                (
                    'work',
                    False,
                    [('An urgent task', []), ('A task', ['A step'])],
                ),
                ('chores', False, []),
                ('a-parked-list', True, [('A parked task', [])]),
            ],
        )

    def test_closed_tasks(t) -> None:
        """Each closed task has its id, and needs no file to give it."""
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A late task [ID:lt01ab]',
            '- [ ] A drop [ID:dt01ab]',
            '- [ ] A parent [ID:pa01ab]',
            '  - [ ] A step [ID:st01ab]',
            '  - [ ] An open step [ID:os01ab]',
            '- [ ] A weekly task [REPEAT:1w] [ID:wt01ab]',
            '- [ ] A reopened task [ID:rt01ab]',
        )
        conf: Any = configured({'source_dir': str(source)})
        close = partial(complete_item, conf, NOW, front_end='cli')
        close(selector='lt01ab', date='2026-08-04')
        close(selector='dt01ab', date='2026-08-04', scratch=True)
        close(selector='st01ab', date='2026-08-01')
        # The next two are open after the last write.
        close(selector='wt01ab')
        close(selector='rt01ab')
        update_item(conf, NOW, front_end='cli', selector='rt01ab')

        ret = get_closed_tasks(conf, NOW)

        rmtree(source)
        closed = [
            (each.task_id, each.title, each.list_name, each.day, each.nested)
            for each in ret
        ]
        t.assertEqual(
            closed,
            [
                ('dt01ab', 'A drop', 'a-list', date(2026, 8, 4), False),
                ('lt01ab', 'A late task', 'a-list', date(2026, 8, 4), False),
                ('st01ab', 'A step', 'a-list', date(2026, 8, 1), True),
            ],
        )

    def test_damaged_day(t) -> None:
        """A recorded day that is no date stops a read of several tasks."""
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A damaged task [ID:dt01ab]',
            '- [ ] A sound task [ID:st01ab]',
        )
        conf: Any = configured({'source_dir': str(source)})
        for task_id in ('dt01ab', 'st01ab'):
            complete_item(conf, NOW, front_end='cli', selector=task_id)
        path = Journal(source).path
        records = [loads(line) for line in path.read_text().splitlines()]
        records[0]['payload']['date'] = 'no date'
        lines = [f'{dumps(record)}\n' for record in records]
        path.write_text(''.join(lines), encoding='utf-8')
        reads: dict[str, Any] = {
            'the closed tasks': get_closed_tasks,
            'a history that matches both': partial(
                get_history, selector='task'
            ),
        }

        for name, read in reads.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    _ = read(conf, NOW)

                t.assertEqual(
                    str(caught.exception),
                    'date of the journal record 1 in .journal/log.jsonl must '
                    'be an ISO date',
                )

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


def tasks(category: Any) -> list[tuple[str, list[str]]]:
    """The title of each row of a category, with those of its subtasks."""
    return [
        (row.task.title, [child.title for child in row.task.children])
        for row in category.rows
    ]
