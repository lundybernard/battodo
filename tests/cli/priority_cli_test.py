"""CLI tests for the priority.

The fixture lists are copied to a temporary directory first: `add` and
`update` write, and the committed fixtures are read-only inputs to the
`view` and `show` goldens.

`-p` takes a whole number that `int` reads. A superscript digit is not
one, so `add` and `update` refuse it, write nothing, and journal no event.
The help of `list <list> add` states the priority of a task with no `-p`.
"""

from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import source_dir

from .cli_runner import run_cli

FIXTURES = Path(__file__).parent / 'data' / 'todo'
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)


class PriorityCommandTests(TestCase):
    """CLI tests for the `-p` option."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t, FIXTURES)
        t.env = {SOURCE_VAR: str(t.source)}

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

    def test_add_help(t) -> None:
        # The width keeps the help of the option on one line.
        ret, _, code = run_cli(
            ['list', 'work', 'add', '--help'], t.env | {'COLUMNS': '200'}
        )

        t.assertIn(
            'priority multiplier, 0 and up; absent reads as the neutral 1\n',
            ret,
        )
        t.assertEqual(code, 0)

    def test_priority_refused(t) -> None:
        """A superscript digit reports on stderr and writes nothing."""
        commands = (
            ('list', 'work', 'add', 'A new task', '-p', '²'),
            ('task', 'Overdue task', 'update', '-p', '²'),
        )
        original = (t.source / 'work.md').read_text(encoding='utf-8')

        for args in commands:
            with t.subTest(command=args[2]):
                ret = run_cli(list(args), t.env)

                t.assertEqual(
                    ret, ('', "P must be a whole number, not '²'\n", 1)
                )
                t.assertEqual(
                    (t.source / 'work.md').read_text(encoding='utf-8'),
                    original,
                )
                t.assertEqual(Journal(t.source).events, [])
