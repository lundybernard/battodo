"""CLI tests for the whole record of a close, and for a refused one.

Each test runs one `done` on a given day and compares the whole output.
A close compares the text of the list, the completed log and each event
too. A refusal leaves every file of the source as it is.
"""

from json import dumps
from pathlib import Path
from unittest import TestCase

from battodo.journal import Journal
from tests.integration.lists_test import source_dir, write
from tests.integration.mutate_test import an_id_choice
from tests.integration.refusal_order_test import held

from .reopen_record_cli_test import cli_done


class CloseRecordTests(TestCase):
    """CLI tests for `done` on a step and on a task with steps."""

    maxDiff = None

    def test_step_of_a_repeating_task(t) -> None:
        """The only step closes its chore, which stays open on new dates.

        The note goes to the step alone. The chore loses the step, and its
        delta holds each date with the date before it.
        """
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A chore [REPEAT:7d] [DUE:2026-08-01] [ADDED:2026-07-01] '
            '[ID:ch01ab]',
            '  - [ ] Its only step [ID:st01ab]',
        )

        ret = cli_done(
            source, 'st01ab', '--date', '2026-08-05', '--note', 'a note'
        )

        entries = (
            '2026-08-05 | a-list | DONE | A chore > Its only step '
            '[attrs:{"note": "a note"}]\n'
            '2026-08-05 | a-list | DONE | A chore [DUE:2026-08-01] '
            '[REPEAT:7d]\n'
        )
        log = source / 'completed.md'
        step = (
            '{"delta": {"done": [false, true]}, '
            '"snapshot": {"title": "Its only step", "done": false, '
            '"fields": {"ID": "st01ab"}, "list": "a-list"}, '
            '"ancestry": "A chore > Its only step", '
            '"attrs": {"note": "a note"}, "completed_on": "2026-08-05"}'
        )
        chore = (
            '{"delta": {"done": [false, true], '
            '"DUE": ["2026-08-01", "2026-08-12"], '
            '"ADDED": ["2026-07-01", "2026-08-05"]}, '
            '"snapshot": {"title": "A chore", "done": false, '
            '"fields": {"REPEAT": "7d", "DUE": "2026-08-01", '
            '"ADDED": "2026-07-01", "ID": "ch01ab"}, '
            '"children": [{"title": "Its only step", "done": false, '
            '"fields": {"ID": "st01ab"}}], "list": "a-list"}, '
            '"ancestry": "A chore", "completed_on": "2026-08-05"}'
        )
        t.assertEqual(ret, (entries, '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [REPEAT:7d] [DUE:2026-08-12] [ADDED:2026-08-05] '
            '[ID:ch01ab]\n',
        )
        t.assertEqual(log.read_text(encoding='utf-8'), entries)
        t.assertEqual(
            records(source),
            [
                ('TaskCompleted', 'task/st01ab', step),
                ('TaskCompleted', 'task/ch01ab', chore),
            ],
        )

    def test_scratched_step(t) -> None:
        """A scratch removes the step alone, and its chore stays as it is.

        No repeat stops it or gives a new date, and no event records the
        new id of the line that goes.
        """
        an_id_choice(t).side_effect = 'ns01ab'
        source = source_dir(t)
        chore = (
            '- [ ] A chore [REPEAT:7d] [DUE:2026-08-01] [ADDED:2026-07-01] '
            '[ID:ch01ab]'
        )
        path = write(
            source,
            'a-list',
            chore,
            '  - [ ] Its only step [REPEAT:1w]',
            '    - [ ] An inner step [REPEAT:1w]',
        )

        ret = cli_done(
            source,
            'only step',
            '--scratch',
            '--date',
            '2026-08-05',
            '--note',
            'a note',
        )

        entry = (
            '2026-08-05 | a-list | SCRATCHED | A chore > Its only step '
            '[REPEAT:1w] [attrs:{"note": "a note"}]\n'
        )
        log = source / 'completed.md'
        step = (
            '{"delta": {"removed": [false, true]}, '
            '"snapshot": {"title": "Its only step", "done": false, '
            '"fields": {"REPEAT": "1w"}, '
            '"children": [{"title": "An inner step", "done": false, '
            '"fields": {"REPEAT": "1w"}}], "list": "a-list"}, '
            '"ancestry": "A chore > Its only step", '
            '"attrs": {"note": "a note"}, "completed_on": "2026-08-05"}'
        )
        t.assertEqual(ret, (entry, '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{chore}\n',
        )
        t.assertEqual(log.read_text(encoding='utf-8'), entry)
        t.assertEqual(
            records(source), [('TaskScratched', 'task/ns01ab', step)]
        )

    def test_repeating_steps(t) -> None:
        """A refusal names the first of two open steps that repeat."""
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A chore [ID:ch01ab]',
            '  - [ ] A first step [REPEAT:1w] [ID:fs01ab]',
            '  - [ ] A last step [REPEAT:1w] [ID:ls01ab]',
        )
        before = held(source)

        ret = cli_done(source, 'ch01ab', '--date', '2026-08-05')

        refusal = (
            "'A chore' has a repeating subtask, 'A first step' [ID:fs01ab]: "
            'remove its repeat first with update fs01ab --repeat None\n'
        )
        t.assertEqual(ret, ('', refusal, 1))
        t.assertEqual(held(source), before)


def records(source: Path) -> list[tuple[str, str, str]]:
    """The type, the stream and the payload of each event of `source`.

    The payload is JSON text, because two equal dicts can differ in their
    order.
    """
    return [
        (event['type'], event['stream_id'], dumps(event['payload']))
        for event in Journal(source).events
    ]
