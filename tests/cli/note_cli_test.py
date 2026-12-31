"""Round-trip test for the `note` command.

The fixture lists are copied to a temporary directory first: `note`
writes, and the committed fixtures are read-only inputs to the `view`
and `show` goldens.

The narrative is a note on an open task between its writes. Note an
item that carries no `[ID:]`, find the note on the task's stream, then
note it again by the id the first note stamped.
"""

from datetime import datetime
from json import loads
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import source_dir

from .cli_runner import run_cli

FIXTURES = Path(__file__).parent / 'data' / 'todo'
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
SELECTOR = 'Legacy priority'


class NoteCommandTests(TestCase):
    """Round-trip tests for the `note` command."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t, FIXTURES)
        t.env = {SOURCE_VAR: str(t.source)}

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

    def run_ok(t, *args: str) -> str:
        """Run `args`, require it to succeed, and return its stdout."""
        out, err, code = run_cli(list(args), t.env)
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        return out

    def show(t, selector: str) -> dict[str, Any]:
        return loads(t.run_ok('task', selector, 'show', '--format', 'json'))

    def test_note(t) -> None:
        before = t.show(SELECTOR)

        echoed = t.run_ok(
            'task',
            SELECTOR,
            'note',
            'A note',
            '--attrs',
            'a_key=a value, with a comma',
        )

        after = t.show(SELECTOR)
        task_id = after['id']
        stamp, annotated = Journal(t.source).events

        with t.subTest('the written line and its file are echoed'):
            t.assertIn('- [ ] Legacy priority task', echoed)
            t.assertIn('work.md', echoed)

        with t.subTest('the task is stamped first, on an event of its own'):
            t.assertEqual(stamp['type'], 'TaskUpdated')
            t.assertEqual(stamp['payload']['delta'], {'ID': [None, task_id]})

        with t.subTest('the note goes on the stream of the task'):
            t.assertEqual(annotated['type'], 'TaskAnnotated')
            t.assertEqual(annotated['stream_id'], f'task/{task_id}')
            t.assertEqual(
                annotated['payload']['attrs'],
                {
                    'a_key': 'a value, with a comma',
                    'note': 'A note',
                },
            )

        with t.subTest('the note changes nothing else in the task'):
            t.assertNotIn('delta', annotated['payload'])
            t.assertEqual({**after, 'id': None}, before)

        with t.subTest('a second note by id stamps nothing'):
            t.run_ok('task', task_id, 'note', 'A second note')

            events = Journal(t.source).events
            t.assertEqual(len(events), 3)
            t.assertEqual(events[-1]['type'], 'TaskAnnotated')

    def test_note_on_a_day(t) -> None:
        """The record holds the day given, beside the time of the write."""
        t.run_ok(
            'task',
            SELECTOR,
            'note',
            'Called the office',
            '--date',
            '2026-07-22',
        )

        _, annotated = Journal(t.source).events
        t.assertEqual(annotated['payload']['date'], '2026-07-22')
        t.assertEqual(
            annotated['payload']['attrs'], {'note': 'Called the office'}
        )
        t.assertNotIn('2026-07-22', annotated['occurred_at'])

        with t.subTest('the day leads the echoed line'):
            task_id = annotated['stream_id'][len('task/') :]

            echoed = t.run_ok(
                'task',
                task_id,
                'note',
                'Called the office again',
                '--date',
                '2026-07-22',
            )

            line = f'Legacy priority task [P:95] [LOE:2] [ID:{task_id}]'
            t.assertEqual(
                echoed,
                f'2026-07-22 | - [ ] {line}\n{t.source / "work.md"}\n',
            )

    def test_note_fieldless_subtask(t) -> None:
        """A subtask with no field is stamped, then noted."""
        t.run_ok('task', 'Open fieldless subtask', 'note', 'A note')

        stamp, annotated = Journal(t.source).events
        ((_, task_id),) = stamp['payload']['delta'].values()
        t.assertEqual(annotated['stream_id'], f'task/{task_id}')
        t.assertEqual(annotated['payload']['attrs'], {'note': 'A note'})

    def test_note_rejected(t) -> None:
        """A rejected note reports on stderr and writes nothing."""
        cases = {
            'a note with no text and no attributes': (
                'task',
                SELECTOR,
                'note',
            ),
            'a done task is out of reach': (
                'task',
                'Completed task',
                'note',
                'A note',
            ),
            'a note given twice never reaches the file': (
                'task',
                SELECTOR,
                'note',
                'A note',
                '--attrs',
                'note=A note',
            ),
        }
        original = (t.source / 'work.md').read_text(encoding='utf-8')

        for name, args in cases.items():
            with t.subTest(name):
                out, err, code = run_cli(list(args), t.env)

                t.assertEqual(code, 1)
                t.assertEqual(out, '')
                t.assertNotEqual(err, '')
                t.assertEqual(
                    (t.source / 'work.md').read_text(encoding='utf-8'),
                    original,
                )
                t.assertEqual(Journal(t.source).events, [])
