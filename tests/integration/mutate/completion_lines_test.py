"""Contract tests for CompletionLines, against real files."""

from datetime import date
from pathlib import Path
from unittest import TestCase

from battodo.mutate.completion import CompletionLines
from battodo.repeat import RepeatError

from .samples import (
    GIVEN_DAY,
    TODAY,
    a_no_id_parent_source,
    a_source,
    a_stepped_source,
    a_task,
)


class CompletionLinesTests(TestCase):
    """Contract tests for battodo.mutate.completion.CompletionLines."""

    def setUp(t) -> None:
        t.source = a_source(t)
        t.stepped = a_stepped_source(t)

    def test_stamps(t) -> None:
        with t.subTest('a task that stays gains the id of its stream'):
            lines = lines_of(t.source, 'A subtask of it')
            ret = lines.stamps
            t.assertEqual(ret, {6: {'ID': lines.ids[6]}})

        cases = {
            'a recurrence: its next due date, the day as its ADDED': (
                lines_of(t.source, 'A subtask that does not'),
                {
                    9: {
                        'DUE': '2026-08-15',
                        'ADDED': '2026-08-08',
                        'ID': 'rr01ab',
                    }
                },
            ),
            'a repeating subtask: its next due date, no ADDED': (
                lines_of(t.stepped, 'rs01ab'),
                {2: {'DUE': '2026-08-15', 'ID': 'rs01ab'}},
            ),
            'a finished block: nothing, as its lines go': (
                lines_of(t.source, 'A task with no id'),
                {},
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.stamps
                t.assertEqual(ret, expected)

    def test_gained(t) -> None:
        # Each case: the lines, and the fields that each task of the close
        # gains, deepest first.
        cases = {
            'a top-level recurrence: its next due date, the day as ADDED': (
                lines_of(t.source, 'A subtask that does not'),
                [{}, {'DUE': '2026-08-15', 'ADDED': '2026-08-08'}],
            ),
            'from the given day': (
                lines_of(t.source, 'A subtask that does not', GIVEN_DAY),
                [{}, {'DUE': '2026-08-08', 'ADDED': '2026-08-01'}],
            ),
            'a repeating subtask: its next due date alone': (
                lines_of(t.stepped, 'rs01ab'),
                [{'DUE': '2026-08-15'}],
            ),
            'a monthly repeat of a subtask': (
                lines_of(t.stepped, 'os01ab'),
                [{'DUE': '2026-09-05'}],
            ),
            'none without a recurrence': (
                lines_of(t.source, 'A subtask of it'),
                [{}],
            ),
            'none for a scratch': (
                lines_of(t.source, 'rr01ab', scratched=True),
                [{}],
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = [
                    lines.gained(ancestry.node)
                    for ancestry in lines.ancestries
                ]
                t.assertEqual(ret, expected)

        with t.subTest('a repeat that does not read is refused'):
            odd = t.source / 'a-list.md'
            odd.write_text('## Open\n- [ ] An odd one [REPEAT:often]\n')
            lines = lines_of(t.source, 'An odd one')
            (ancestry,) = lines.ancestries

            with t.assertRaisesRegex(RepeatError, "'often'"):
                _ = lines.gained(ancestry.node)

    def test_checked_off(t) -> None:
        cases = {
            'a task that stays': (lines_of(t.source, 'A subtask of it'), [6]),
            'the last plain step beside a repeating one': (
                lines_of(t.stepped, 'ps01ab'),
                [3],
            ),
            'none where a recurrence stays open': (
                lines_of(t.source, 'A subtask that does not'),
                [],
            ),
            'none once the block goes': (
                lines_of(t.source, 'A task with no id'),
                [],
            ),
            'none for a scratch': (
                lines_of(t.source, 'A subtask of it', scratched=True),
                [],
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.checked_off
                t.assertEqual(ret, expected)

    def test_dropped(t) -> None:
        cases = {
            'nothing where the block stays': (
                lines_of(t.source, 'A subtask of it'),
                set(),
            ),
            'a finished block: every line of it': (
                lines_of(t.source, 'A task with no id'),
                {8},
            ),
            'a recurrence: its children, not it': (
                lines_of(t.source, 'A subtask that does not'),
                {10},
            ),
            'a repeating subtask: its children': (
                lines_of(t.stepped, 'rw01ab'),
                {5},
            ),
            'a scratch: the block of the task, its note and children': (
                lines_of(t.source, '9o71lx', scratched=True),
                {4, 5, 6, 7},
            ),
            'a scratched subtask: its line alone': (
                lines_of(t.source, 'A subtask of it', scratched=True),
                {6},
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.dropped
                t.assertEqual(ret, expected)

    def test_ids(t) -> None:
        with t.subTest('a task keeps its id'):
            lines = lines_of(t.source, 'A subtask that does not')
            ret = lines.ids
            t.assertEqual(ret[9], 'rr01ab')

        with t.subTest('a fieldless subtask takes one, drawn once'):
            lines = lines_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            ret = lines.ids
            again = lines.ids

            t.assertEqual(list(ret), [3])
            t.assertEqual(again, ret)

    def test_ancestries(t) -> None:
        cases = {
            'an open sibling stops the cascade': (
                lines_of(t.source, 'A subtask of it'),
                ['A task > A subtask of it'],
            ),
            'the last open child completes its parent': (
                lines_of(t.source, 'A subtask that does not'),
                [
                    'A recurring task > A subtask that does not recur',
                    'A recurring task',
                ],
            ),
            'a repeating subtask finishes no parent': (
                lines_of(t.stepped, 'os01ab'),
                ['A chore with one open step > Its only open step'],
            ),
            'a scratch finishes nothing above it': (
                lines_of(t.source, 'A subtask that does not', scratched=True),
                ['A recurring task > A subtask that does not recur'],
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = [ancestry.path for ancestry in lines.ancestries]
                t.assertEqual(ret, expected)


def lines_of(
    source: Path,
    selector: str,
    day: date = TODAY,
    scratched: bool = False,
) -> CompletionLines:
    """The lines a close of the task `selector` names edits, on `day`."""
    task = a_task(source, selector, day)
    return CompletionLines(task.source, task.ancestry, day, scratched)
