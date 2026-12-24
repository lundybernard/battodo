"""The due date and the rank of a task with dated subtasks.

Each test writes a small list, runs the console entry point in process
on the day of FROZEN, 2026-08-05, and reads what the command prints.
"""

from json import loads
from typing import Any
from unittest import TestCase

from tests.integration.view_test import write
from tests.sources import source_dir

from .read_output_cli_test import output, pin_clock


class ViewTextTests(TestCase):
    """CLI tests for the date and the order of the rows of `view`."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)

    def rows(t, *items: str) -> list[str]:
        """The table lines of a view of one list that holds `items`."""
        write(t.source, 'chores', *items)
        return output(t, t.source, 'view').splitlines()[4:]

    def test_earlier_subtask(t) -> None:
        ret = t.rows(
            '- [ ] A rival [P:2]',
            '- [ ] A parent task [DUE:2026-08-12]',
            '  - [ ] A dated step [DUE:2026-08-04]',
        )
        t.assertEqual(
            ret,
            [
                '   2.1  1.0       A parent task (+1)    OVERDUE (+)',
                '   2.0  2.0       A rival',
            ],
        )

    def test_undated_parent(t) -> None:
        ret = t.rows(
            '- [ ] A rival [P:1]',
            '- [ ] A parent task',
            '  - [ ] A dated step [DUE:2026-08-05]',
        )
        t.assertEqual(
            ret,
            [
                '   2.0  1.0       A parent task (+1)    TODAY (+)',
                '   1.0  1.0       A rival',
            ],
        )

    def test_deep_subtask(t) -> None:
        # The two ranks are equal, so the dates decide the order.
        ret = t.rows(
            '- [ ] A rival [DUE:2026-10-30]',
            '- [ ] A parent task',
            '  - [ ] A step',
            '    - [ ] A deep step [DUE:2026-09-30]',
        )
        t.assertEqual(
            ret,
            [
                '   0.5  1.0       A parent task (+1)    2026-09-30 (+)',
                '   0.5  1.0       A rival               2026-10-30',
            ],
        )

    def test_closed_subtask(t) -> None:
        with t.subTest('its own date does not count'):
            ret = t.rows(
                '- [ ] A parent task',
                '  - [x] A closed step [DUE:2026-08-01]',
                '  - [ ] An open step [DUE:2026-08-05]',
            )
            t.assertEqual(
                ret,
                ['   2.0  1.0       A parent task (+1)    TODAY (+)'],
            )

        with t.subTest('the date of an open step below it counts'):
            ret = t.rows(
                '- [ ] A parent task',
                '  - [x] A closed step',
                '    - [ ] An open step [DUE:2026-08-05]',
            )
            t.assertEqual(
                ret,
                ['   2.0  1.0       A parent task         TODAY (+)'],
            )

    def test_own_date(t) -> None:
        cases = {
            'the date of the parent is the earliest': [
                '- [ ] A parent task [DUE:2026-08-04]',
                '  - [ ] A dated step [DUE:2026-08-05]',
            ],
            'the two dates are equal': [
                '- [ ] A parent task [DUE:2026-08-04]',
                '  - [ ] A dated step [DUE:2026-08-04]',
            ],
        }

        for name, items in cases.items():
            with t.subTest(name):
                ret = t.rows(*items)
                t.assertEqual(
                    ret,
                    ['   2.1  1.0       A parent task (+1)    OVERDUE'],
                )

        with t.subTest('the task has no subtask'):
            ret = t.rows('- [ ] A parent task [DUE:2026-08-04]')
            t.assertEqual(
                ret,
                ['   2.1  1.0       A parent task         OVERDUE'],
            )


class ViewJsonTests(TestCase):
    """CLI tests for the dates and the order of `view --format json`."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)

    def test_dates(t) -> None:
        write(
            t.source,
            'chores',
            '- [ ] A deep subtask',
            '  - [ ] A step',
            '    - [ ] A detail [DUE:2026-09-30]',
            '- [ ] A closed subtask',
            '  - [x] A closed step [DUE:2026-08-01]',
            '  - [ ] A step [DUE:2026-08-12]',
            '- [ ] An undated parent',
            '  - [ ] A step [DUE:2026-08-05]',
            '- [ ] An earlier subtask [DUE:2026-08-12]',
            '  - [ ] A step [DUE:2026-08-04]',
            '- [ ] An own date [DUE:2026-08-03]',
            '  - [ ] A step [DUE:2026-08-05]',
            '- [ ] No subtask [DUE:2026-08-01]',
        )

        ret = output(t, t.source, 'view', '--all', '--format', 'json')

        tasks = loads(ret)['categories'][0]['tasks']
        t.assertEqual(
            [
                (
                    task['title'],
                    task['rank'],
                    task['due'],
                    task['earliest_due'],
                )
                for task in tasks
            ],
            [
                ('No subtask', 2.57, '2026-08-01', '2026-08-01'),
                ('An own date', 2.29, '2026-08-03', '2026-08-03'),
                ('An earlier subtask', 2.14, '2026-08-12', '2026-08-04'),
                ('An undated parent', 2.0, None, '2026-08-05'),
                ('A closed subtask', 1.0, None, '2026-08-12'),
                ('A deep subtask', 0.5, None, '2026-09-30'),
            ],
        )


class ShowJsonTests(TestCase):
    """CLI tests for the dates of `show --format json`."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)

    def test_dates(t) -> None:
        write(
            t.source,
            'chores',
            '- [ ] A parent task [DUE:2026-08-12] [ID:pt01ab]',
            '  - [ ] A parent step [DUE:2026-08-20]',
            '    - [ ] A deep step [DUE:2026-08-04]',
            '  - [x] A closed step [DUE:2026-08-01]',
        )

        ret = output(t, t.source, 'task', 'pt01ab', 'show', '--format', 'json')

        # A subtask that is a parent takes the earliest date of its block.
        t.assertEqual(
            dates(loads(ret)),
            [
                ('A parent task', '2026-08-12', '2026-08-04'),
                ('A parent step', '2026-08-20', '2026-08-04'),
                ('A deep step', '2026-08-04', '2026-08-04'),
                ('A closed step', '2026-08-01', '2026-08-01'),
            ],
        )


def dates(record: dict[str, Any]) -> list[tuple[str, str, str]]:
    """The title and the two dates of `record`, then of each subtask."""
    found = [(record['title'], record['due'], record['earliest_due'])]
    for subtask in record['subtasks']:
        found.extend(dates(subtask))
    return found


class ShowTextTests(TestCase):
    """CLI tests for the rank and the stored dates of `show`."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)

    def test_earlier_subtask(t) -> None:
        write(
            t.source,
            'chores',
            '- [ ] A parent task [DUE:2026-08-12] [ID:pt01ab]',
            '  - [ ] A dated step [DUE:2026-08-04] [ID:ds01ab]',
        )

        ret = output(t, t.source, 'task', 'pt01ab', 'show')

        # The rank is that of the view, and each DUE is the stored one.
        t.assertEqual(
            ret,
            'A parent task\n'
            '  list  chores\n'
            '  id    pt01ab\n'
            '  rank  2.1\n'
            '  P     1.0\n'
            '  DUE   2026-08-12\n'
            '  subtasks\n'
            '    [ ] A dated step [DUE:2026-08-04] [ID:ds01ab]\n',
        )
