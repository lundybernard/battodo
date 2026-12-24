"""CLI tests for the close of a repeating task that has several steps.

Each test closes a step on a given day. It compares the whole output,
the whole text of the list, the completed log, and each journal event.
"""

from pathlib import Path
from unittest import TestCase

from tests.integration.lists_test import write
from tests.sources import source_dir

from .close_record_cli_test import records
from .reopen_record_cli_test import cli_done

# The titles name the role of each line.
TASKS = (
    '- [ ] A chore [REPEAT:7d] [ID:ch01ab]',
    '  - [x] A closed step [ID:cs01ab]',
    '  - [ ] A last open step [ID:ls01ab]',
    '- [ ] A task that stays [P:1] [ID:ts01ab]',
)


class DoneRecurrenceTests(TestCase):
    """CLI tests for `done` on a repeating task with several steps."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.path = write(t.source, 'a-list', *TASKS)

    def test_last_open_step(t) -> None:
        """Every step goes, and the chore stays with its next due date.

        The attributes go to the step alone.
        """
        ret = cli_done(
            t.source, 'ls01ab', '--date', '2026-08-05', '--attrs', 'cost=1'
        )

        log = (
            '2026-08-05 | a-list | DONE | A chore > A last open step '
            '[attrs:{"cost": "1"}]\n'
            '2026-08-05 | a-list | DONE | A chore [REPEAT:7d]\n'
        )
        step = (
            '{"delta": {"done": [false, true]}, '
            '"snapshot": {"title": "A last open step", "done": false, '
            '"fields": {"ID": "ls01ab"}, "list": "a-list"}, '
            '"ancestry": "A chore > A last open step", '
            '"attrs": {"cost": "1"}, "completed_on": "2026-08-05"}'
        )
        chore = (
            '{"delta": {"done": [false, true], "DUE": [null, "2026-08-12"], '
            '"ADDED": [null, "2026-08-05"]}, '
            '"snapshot": {"title": "A chore", "done": false, '
            '"fields": {"REPEAT": "7d", "ID": "ch01ab"}, "children": ['
            '{"title": "A closed step", "done": true, '
            '"fields": {"ID": "cs01ab"}}, '
            '{"title": "A last open step", "done": false, '
            '"fields": {"ID": "ls01ab"}}], "list": "a-list"}, '
            '"ancestry": "A chore", "completed_on": "2026-08-05"}'
        )
        t.assertEqual(ret, (log, '', 0))
        t.assertEqual(
            t.path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [REPEAT:7d] [ID:ch01ab] [DUE:2026-08-12] '
            '[ADDED:2026-08-05]\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n',
        )
        t.assertEqual(logged(t.source), log)
        t.assertEqual(
            records(t.source),
            [
                ('TaskCompleted', 'task/ls01ab', step),
                ('TaskCompleted', 'task/ch01ab', chore),
            ],
        )

    def test_scratched_step(t) -> None:
        """The step alone goes, and the chore keeps its closed step."""
        ret = cli_done(t.source, 'ls01ab', '--date', '2026-08-05', '--scratch')

        log = '2026-08-05 | a-list | SCRATCHED | A chore > A last open step\n'
        step = (
            '{"delta": {"removed": [false, true]}, '
            '"snapshot": {"title": "A last open step", "done": false, '
            '"fields": {"ID": "ls01ab"}, "list": "a-list"}, '
            '"ancestry": "A chore > A last open step", '
            '"completed_on": "2026-08-05"}'
        )
        t.assertEqual(ret, (log, '', 0))
        t.assertEqual(
            t.path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [REPEAT:7d] [ID:ch01ab]\n'
            '  - [x] A closed step [ID:cs01ab]\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n',
        )
        t.assertEqual(logged(t.source), log)
        t.assertEqual(
            records(t.source), [('TaskScratched', 'task/ls01ab', step)]
        )


def logged(source: Path) -> str:
    """The text of the completed log of `source`."""
    return (source / 'completed.md').read_text(encoding='utf-8')
