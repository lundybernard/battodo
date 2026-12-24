"""CLI tests for a new id that repeats an id of the source.

The draw gives an id that is taken, then a free one. Each test reads which
stream the journal records. One test makes the journal unreadable instead.
"""

from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.integration.lists_test import write
from tests.integration.mutate.events import (
    a_parent_close,
    a_task_close,
    journal_events,
    journaled,
)
from tests.integration.mutate.samples import an_id_choice
from tests.sources import source_dir

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
TAKEN = 'ta01ab'
FREE = 'fr01ab'
LAST = 'la01ab'
CHORE = '- [ ] A chore [ADDED:2026-08-01] [ID:ch01ab]'
NO_ID_TASK = '- [ ] A task with no id'
HOLDER = f'- [ ] A holder [ADDED:2026-08-01] [ID:{TAKEN}]'


class NewIdTests(TestCase):
    """CLI tests for each command that draws an id."""

    maxDiff = None

    def setUp(t) -> None:
        patcher = patch(CLOCK, autospec=True)
        patcher.start().now.return_value = FROZEN
        t.addCleanup(patcher.stop)
        t.id_choice = an_id_choice(t)
        t.id_choice.side_effect = TAKEN + FREE

    def test_add(t) -> None:
        for place, source in taken_sources(t).items():
            with t.subTest(place):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = TAKEN + FREE

                ret, streams = run_on(
                    source, 'list', 'a-list', 'add', 'A new task'
                )

                line = f'- [ ] A new task [ADDED:2026-08-05] [ID:{FREE}]'
                t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))
                t.assertEqual(streams, [FREE])

    def test_add_parent(t) -> None:
        source = a_chore_source(t, HOLDER)

        ret, streams = run_on(source, 'task', 'ch01ab', 'add', 'A new step')

        line = f'  - [ ] A new step [ID:{FREE}]'
        t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))
        t.assertEqual(streams, [FREE])

    def test_note(t) -> None:
        source = a_chore_source(t, HOLDER)

        ret, streams = run_on(source, 'task', 'no id', 'note', 'a note')

        line = f'{NO_ID_TASK} [ID:{FREE}]'
        t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))
        # The stamp of the id, then the note.
        t.assertEqual(streams, [FREE, FREE])

    def test_update(t) -> None:
        source = a_chore_source(t, HOLDER)

        ret, streams = run_on(source, 'task', 'no id', 'update', '-p', '2')

        line = f'{NO_ID_TASK} [P:2] [ID:{FREE}]'
        t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))
        t.assertEqual(streams, [FREE])

    def test_reopen(t) -> None:
        """A reopen draws an id for a subtask that its record holds bare."""
        source = a_chore_source(t, HOLDER)
        step = {'title': 'A closed step', 'done': True, 'fields': {}}
        journal_events(source, a_parent_close('cl01ab', 'A closed task', step))

        ret, streams = run_on(
            source, 'task', 'cl01ab', 'update', '--with-subtasks'
        )

        line = '- [ ] A closed task [P:1] [ID:cl01ab]'
        t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', '', 0))
        t.assertEqual(streams, ['cl01ab', FREE])

    def test_done(t) -> None:
        source = a_chore_source(t, HOLDER)

        ret, streams = run_on(source, 'task', 'no id', 'done')

        entry = '2026-08-05 | a-list | DONE | A task with no id\n'
        t.assertEqual(ret, (entry, '', 0))
        t.assertEqual(streams, [FREE])

    def test_backfill(t) -> None:
        source = a_chore_source(t, HOLDER)

        ret, streams = run_on(source, 'backfill')

        t.assertEqual(ret, ('a-list.md: stamped 1\n', '', 0))
        t.assertEqual(streams, [FREE])

    def test_ids_of_one_command(t) -> None:
        """An id that a command draws is taken for its next draw."""
        steps = {
            'title': 'A closed step',
            'done': True,
            'fields': {},
            'children': [{'title': 'Its step', 'done': True, 'fields': {}}],
        }
        # Each case: the command, and the stream of each event it records.
        cases = {
            # The subtask draws before its parent, whose stamp leads.
            'a subtask and its parent': (
                ['task', 'no id', 'add', 'A new step'],
                [LAST, FREE],
            ),
            'a cascade, deepest first': (
                ['task', 'bare step', 'done'],
                [FREE, LAST],
            ),
            'the tasks of two lists': (['backfill'], [FREE, LAST]),
            'the subtasks of a reopen': (
                ['task', 'cl01ab', 'update', '--with-subtasks'],
                ['cl01ab', FREE, LAST],
            ),
        }
        for name, (args, expected) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = FREE + FREE + LAST
                source = source_dir(t)
                write(source, 'a-list', NO_ID_TASK)
                write(source, 'b-list', '- [ ] A chore', '  - [ ] A bare step')
                journal_events(source, a_parent_close('cl01ab', 'Done', steps))

                (_, err, code), streams = run_on(source, *args)

                t.assertEqual((err, code), ('', 0))
                t.assertEqual(streams, expected)

    def test_unreadable_journal(t) -> None:
        """The draw skips the unreadable line, and reads the lists."""
        source = a_chore_source(t, HOLDER)
        log = source / '.journal' / 'log.jsonl'
        log.write_text('{"seq": 1\n', encoding='utf-8')

        ret = run_cli(
            ['list', 'a-list', 'add', 'A new task'],
            {SOURCE_VAR: str(source)},
        )

        line = f'- [ ] A new task [ADDED:2026-08-05] [ID:{FREE}]'
        warning = f'warning: {log}: skipped each unreadable line: 1\n'
        t.assertEqual(ret, (f'{line}\n{source}/a-list.md\n', warning, 0))


def taken_sources(t: TestCase) -> dict[str, Path]:
    """A source for each place where TAKEN lives, by the place."""
    parent = '- [ ] A parent [ADDED:2026-08-01]'
    child, step = '  - [ ] A child', f'    - [ ] A holder [ID:{TAKEN}]'
    sources = {
        'an open task of the list': a_chore_source(t, HOLDER),
        'a subtask two levels down': a_chore_source(t, parent, child, step),
        'a checked-off subtask': a_chore_source(
            t, parent, f'  - [x] A holder [ID:{TAKEN}]'
        ),
        'another list': a_chore_source(t),
        'a parked list': a_chore_source(t),
        'a closed task, in the journal alone': a_chore_source(t),
    }
    write(sources['another list'], 'b-list', HOLDER)
    write(sources['a parked list'], 'b-list', HOLDER, parked=True)
    journal_events(
        sources['a closed task, in the journal alone'],
        a_task_close(TAKEN, 'A closed task', {'ID': TAKEN}),
    )
    return sources


def a_chore_source(t: TestCase, *lines: str) -> Path:
    """A source whose `a-list` holds CHORE, NO_ID_TASK, then `lines`."""
    source = source_dir(t)
    write(source, 'a-list', CHORE, NO_ID_TASK, *lines)
    return source


def run_on(source: Path, *args: str) -> tuple[tuple[str, str, Any], list[str]]:
    """What `args` prints on `source`, and the id of each new event."""
    known = len(journaled(source))
    ret = run_cli([*args], {SOURCE_VAR: str(source)})
    added = journaled(source)[known:]
    return ret, [stream.removeprefix('task/') for _, stream in added]
