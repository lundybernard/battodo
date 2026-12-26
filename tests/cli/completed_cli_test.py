"""Golden tests for the rendered output of the `completed` command.

The entry point runs against the fixture log in `data/todo/completed.md`
and its stdout is compared, byte for byte, with a committed file in
`data/golden/`. Nothing below the entry point is imported.

The clock is pinned: every period is measured back from it.

Each fixture record pins one behaviour: a record outside every period,
a record one day outside the week, a date out of file order, the pair
inside the week but outside the month, a SCRATCHED record, an ancestry
title, a title carrying fields, an ad-hoc category, a record carrying
attributes behind a title that holds a separator, and a line that is
no record at all.

`work`, `chores` and `career` keep their names: `CATEGORY_ORDER` holds
the three, and the goldens show its order.
"""

from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import empty_dir, temporary_source

from .cli_runner import run_cli

DATA = Path(__file__).parent / 'data'
TODO_DIR = DATA / 'todo'
GOLDEN_DIR = DATA / 'golden'

# Wednesday. The week reaches back to 2026-07-30, the month to
# 2026-08-01.
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)


def golden(name: str) -> str:
    """Return the committed output named `name`."""
    return (GOLDEN_DIR / name).read_text(encoding='utf-8')


class CompletedCommandTests(TestCase):
    """Golden tests for the output of the `completed` command."""

    maxDiff = None

    def setUp(t) -> None:
        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN
        t.env = {SOURCE_VAR: str(TODO_DIR)}

    def render(t, *args: str, env: dict[str, str] | None = None) -> str:
        """Run `completed` with `args` and return what it wrote."""
        out, err, code = run_cli(['completed', *args], t.env | (env or {}))
        # A failed run reports on stderr and exits non-zero. Check that
        # before diffing stdout.
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        return out

    def test_completed(t) -> None:
        cases = {
            'the week is the default period': ((), 'completed.txt'),
            'one day of it': (('today',), 'completed_today.txt'),
            'or the month so far': (('month',), 'completed_month.txt'),
            'and a document for a machine to read': (
                ('--format', 'json'),
                'completed_json.json',
            ),
        }

        for name, (args, recorded) in cases.items():
            with t.subTest(name):
                out = t.render(*args)
                t.assertEqual(out, golden(recorded))

    def test_completed_ignores_the_terminal_width(t) -> None:
        out = t.render(env={'COLUMNS': '40'})
        # A digest clips no title, however narrow the terminal is.
        t.assertEqual(out, golden('completed.txt'))

    def test_completed_without_records(t) -> None:
        # A day long after the last record of the log.
        t.datetime.now.return_value = datetime(2027, 3, 1, 10, 30, tzinfo=TZ)

        with t.subTest('the text is the header alone'):
            out = t.render()
            t.assertEqual(
                out,
                'Completed week: 2027-02-23 to 2027-03-01 — 0 done\n',
            )

        with t.subTest('and the document holds no category'):
            out = t.render('--format', 'json')
            t.assertEqual(
                out,
                '{\n'
                '  "period": "week",\n'
                '  "start": "2027-02-23",\n'
                '  "end": "2027-03-01",\n'
                '  "total": 0,\n'
                '  "categories": []\n'
                '}\n',
            )

    def test_completed_unknown_format(t) -> None:
        """A bad format is named before a directory that is no source."""
        env = {SOURCE_VAR: str(empty_dir(t)), 'BATTODO_FORMAT': 'xml'}

        out, err, code = run_cli(['completed'], env)

        t.assertEqual(err, "unknown format 'xml'; choose one of text, json\n")
        t.assertEqual((out, code), ('', 1))

    def test_completed_without_a_log(t) -> None:
        """A source with no log is an error a consumer can branch on."""
        with temporary_source() as empty:
            out, err, code = run_cli(['completed'], {SOURCE_VAR: str(empty)})

        with t.subTest('the message goes to stderr'):
            t.assertEqual(
                err,
                f'completed log not found: {empty}/completed.md\n',
            )

        with t.subTest('stdout stays parseable'):
            t.assertEqual(out, '')

        with t.subTest('the exit code is non-zero'):
            t.assertEqual(code, 1)
