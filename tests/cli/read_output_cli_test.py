"""Pins on the output of the commands that read.

Each test writes a small source of its own, runs the console entry point
in process, and compares the whole output with a literal. The committed
fixture lists hold none of these inputs.
"""

from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.integration.view_test import write
from tests.sources import source_dir

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)

# The due date of the fence is empty: its row is the label, then blanks.
FENCE_TEXT = (
    'Paint a fence\n'
    '  list  chores\n'
    '  id    pf01ab\n'
    '  rank  2.0\n'
    '  P     2.0\n'
    '  LOE   0\n'
    '  DUE   \n'
    '  subtasks\n'
    '    [ ] Pick a colour [LOE:0] [DUE:] [ID:pc01ab]\n'
    '    [ ] Sand a board\n'
)
FENCE_JSON = """\
{
  "list": "chores",
  "id": "pf01ab",
  "title": "Paint a fence",
  "done": false,
  "rank": 2.0,
  "priority": 2.0,
  "loe": 0,
  "due": "",
  "earliest_due": "",
  "added": null,
  "repeat": null,
  "tags": [],
  "description": null,
  "subtasks": [
    {
      "id": "pc01ab",
      "title": "Pick a colour",
      "done": false,
      "loe": 0,
      "due": "",
      "earliest_due": "",
      "repeat": null,
      "tags": [],
      "description": null,
      "subtasks": []
    },
    {
      "id": null,
      "title": "Sand a board",
      "done": false,
      "loe": null,
      "due": null,
      "earliest_due": null,
      "repeat": null,
      "tags": [],
      "description": null,
      "subtasks": []
    }
  ]
}
"""

UNSIZED_TEXT = """\
Wednesday 2026-08-05 10:30

── Chores ─────────────────────────────────
  RANK    P  LOE  TASK                  DUE
   2.0  2.0    0  A free task
   1.0  1.0       An unsized task
"""
UNSIZED_JSON = """\
{
  "date": "2026-08-05",
  "active": [],
  "categories": [
    {
      "name": "chores",
      "hidden": 0,
      "tasks": [
        {
          "list": "chores",
          "id": null,
          "title": "A free task",
          "rank": 2.0,
          "priority": 2.0,
          "loe": 0,
          "due": "",
          "earliest_due": "",
          "added": null,
          "repeat": null,
          "tags": [],
          "subtasks": 0
        },
        {
          "list": "chores",
          "id": null,
          "title": "An unsized task",
          "rank": 1.0,
          "priority": 1.0,
          "loe": null,
          "due": null,
          "earliest_due": null,
          "added": null,
          "repeat": null,
          "tags": [],
          "subtasks": 0
        }
      ]
    }
  ]
}
"""

# Every rank is 1.0: a due date 30 days ahead or more halves a priority.
# Titles compare by code point, so each capital sorts before a small letter.
ONE_RANK_TEXT = """\
Wednesday 2026-08-05 10:30

── Chores ────────────────────────────────────────
  RANK    P  LOE  TASK                  DUE
   1.0  2.0       D due first           2026-09-30
   1.0  2.0       C due later           2026-10-30
   1.0  1.0       A undated
   1.0  1.0       B empty due
   1.0  1.0       a small letter
"""
TWINS_TEXT = """\
Wednesday 2026-08-05 10:30

── Chores ─────────────────────────────────
  RANK    P  LOE  TASK                  DUE
   2.0  2.0    5  A twin
   2.0  2.0    3  A twin
   2.0  2.0    8  A twin
"""

ACCENT_VIEW = r"""{
  "date": "2026-08-05",
  "active": [],
  "categories": [
    {
      "name": "chores",
      "hidden": 0,
      "tasks": [
        {
          "list": "chores",
          "id": "ct01ab",
          "title": "Order a caf\u00e9 table",
          "rank": 1.0,
          "priority": 1.0,
          "loe": null,
          "due": null,
          "earliest_due": null,
          "added": null,
          "repeat": null,
          "tags": [],
          "subtasks": 0
        }
      ]
    }
  ]
}
"""
ACCENT_SHOW = r"""{
  "list": "chores",
  "id": "ct01ab",
  "title": "Order a caf\u00e9 table",
  "done": false,
  "rank": 1.0,
  "priority": 1.0,
  "loe": null,
  "due": null,
  "earliest_due": null,
  "added": null,
  "repeat": null,
  "tags": [],
  "description": null,
  "subtasks": []
}
"""
ACCENT_HISTORY = r"""{
  "id": "ct01ab",
  "title": "Order a caf\u00e9 table",
  "entries": [
    {
      "kind": "TaskAnnotated",
      "day": "2026-08-04",
      "attrs": {
        "note": "Ask the caf\u00e9"
      }
    }
  ]
}
"""
ACCENT_COMPLETED = r"""{
  "period": "week",
  "start": "2026-07-30",
  "end": "2026-08-05",
  "total": 1,
  "categories": [
    {
      "name": "chores",
      "entries": [
        {
          "date": "2026-08-04",
          "title": "Book a caf\u00e9 table",
          "attrs": {}
        }
      ]
    }
  ]
}
"""


class EmptyFieldTests(TestCase):
    """Pins on how show and view write an `[LOE:0]` and a `[DUE:]`."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)

    def test_show(t) -> None:
        write(
            t.source,
            'chores',
            '- [ ] Paint a fence [P:2] [LOE:0] [DUE:] [ID:pf01ab]',
            '  - [ ] Pick a colour [LOE:0] [DUE:] [ID:pc01ab]',
            '  - [ ] Sand a board',
        )

        with t.subTest('the text shows both, on the task and on its step'):
            ret = output(t, t.source, 'task', 'pf01ab', 'show')
            t.assertEqual(ret, FENCE_TEXT)

        with t.subTest('the document holds 0 and an empty text, not null'):
            ret = output(
                t, t.source, 'task', 'pf01ab', 'show', '--format', 'json'
            )
            t.assertEqual(ret, FENCE_JSON)

    def test_view(t) -> None:
        write(
            t.source,
            'chores',
            '- [ ] A free task [P:2] [LOE:0] [DUE:]',
            '- [ ] An unsized task [P:1]',
        )

        with t.subTest('the LOE column shows 0'):
            ret = output(t, t.source, 'view')
            t.assertEqual(ret, UNSIZED_TEXT)

        with t.subTest('the document holds 0 and an empty text, not null'):
            ret = output(t, t.source, 'view', '--format', 'json')
            t.assertEqual(ret, UNSIZED_JSON)


class TieTests(TestCase):
    """Pins on the order of tasks and of events that share a rank or a day."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)

    def test_view(t) -> None:
        with t.subTest('one rank: by due, then no due and empty due by title'):
            write(
                t.source,
                'chores',
                '- [ ] a small letter [P:1]',
                '- [ ] B empty due [P:1] [DUE:]',
                '- [ ] A undated [P:1]',
                '- [ ] D due first [P:2] [DUE:2026-09-30]',
                '- [ ] C due later [P:2] [DUE:2026-10-30]',
            )

            ret = output(t, t.source, 'view')

            t.assertEqual(ret, ONE_RANK_TEXT)

        with t.subTest('one rank, due date and title: in file order'):
            # The LOE tells the twins apart, and no sort key reads it.
            write(
                t.source,
                'chores',
                '- [ ] A twin [P:2] [LOE:5] [ID:tw03ab]',
                '- [ ] A twin [P:2] [LOE:3] [ID:tw01ab]',
                '- [ ] A twin [P:2] [LOE:8] [ID:tw02ab]',
            )

            ret = output(t, t.source, 'view')

            t.assertEqual(ret, TWINS_TEXT)

    def test_history(t) -> None:
        # An update has the later hour: no order by kind or by hour passes.
        update = {'kind': 'TaskUpdated', 'time': '20:00'}
        annotate(t.source, 'pf01ab', 'Paint a fence', 'A first note')
        annotate(t.source, 'pg02ab', 'Paint a gate', 'A note', **update)
        annotate(t.source, 'pf01ab', 'Paint a fence', 'An update', **update)
        annotate(t.source, 'pw03ab', 'Paint a wall', 'A note')
        annotate(t.source, 'pf01ab', 'Paint a fence', 'A third note')

        with t.subTest('entries of one day: the last recorded first'):
            ret = output(t, t.source, 'task', 'pf01ab', 'history')
            t.assertEqual(
                ret,
                'Paint a fence [ID:pf01ab]\n'
                '  2026-08-04  TaskAnnotated\n'
                '    note=A third note\n'
                '  2026-08-04  TaskUpdated\n'
                '    note=An update\n'
                '  2026-08-04  TaskAnnotated\n'
                '    note=A first note\n',
            )

        with t.subTest('tasks of one day: the last recorded first'):
            ret = refusal(t, t.source, 'task', 'paint', 'history')
            t.assertEqual(
                ret,
                "'paint' matches 3 tasks in the journal:\n"
                'pf01ab  2026-08-04  Paint a fence\n'
                'pw03ab  2026-08-04  Paint a wall\n'
                'pg02ab  2026-08-04  Paint a gate\n',
            )


class AccentTests(TestCase):
    """Pins on a letter outside ASCII in the JSON of each read command."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)
        write(t.source, 'chores', '- [ ] Order a café table [ID:ct01ab]')
        (t.source / 'completed.md').write_text(
            '2026-08-04 | chores | DONE | Book a café table\n',
            encoding='utf-8',
        )
        annotate(t.source, 'ct01ab', 'Order a café table', 'Ask the café')

    def test_json(t) -> None:
        cases = {
            'view writes an escape': (('view',), ACCENT_VIEW),
            'show writes an escape': (('task', 'ct01ab', 'show'), ACCENT_SHOW),
            'history writes an escape': (
                ('task', 'ct01ab', 'history'),
                ACCENT_HISTORY,
            ),
            'completed writes an escape': (('completed',), ACCENT_COMPLETED),
        }

        for name, (args, expected) in cases.items():
            with t.subTest(name):
                ret = output(t, t.source, *args, '--format', 'json')
                t.assertEqual(ret, expected)


class UndecodableListTests(TestCase):
    """Pins on a list that is not UTF-8, beside one that is."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'chores', '- [ ] Sand a board [ID:sb01ab]')
        (t.source / 'work.md').write_bytes(
            b'## Open\n\n- [ ] Order a caf\xe9 table\n'
        )

    def test_refusal(t) -> None:
        cases = {
            'view shows no list': ('view',),
            'show finds no task, not even in the other list': (
                'task',
                'sb01ab',
                'show',
            ),
        }

        for name, args in cases.items():
            with t.subTest(name):
                ret = refusal(t, t.source, *args)
                t.assertEqual(
                    ret,
                    "'utf-8' codec can't decode byte 0xe9 in position 26: "
                    'invalid continuation byte\n',
                )


def pin_clock(t: TestCase) -> None:
    """Stop the clock of each run at FROZEN until the test ends."""
    patcher = patch(CLOCK, autospec=True)
    patcher.start().now.return_value = FROZEN
    t.addCleanup(patcher.stop)


def output(t: TestCase, source: Path, *args: str) -> str:
    """Run `args` on `source`, require success, and return the stdout."""
    out, err, code = run_cli(list(args), run_env(source))
    t.assertEqual(err, '')
    t.assertEqual(code, 0)
    return out


def annotate(
    source: Path,
    task_id: str,
    title: str,
    note: str,
    kind: str = 'TaskAnnotated',
    time: str = '19:00',
) -> None:
    """Record a note on a task in the journal, at `time` UTC on 2026-08-04."""
    journal = Journal(source)
    event = journal.append(
        kind,
        f'task/{task_id}',
        {'snapshot': {'title': title}, 'attrs': {'note': note}},
        actor='agent',
        source_file='chores.md',
    )
    # `append` raises a time that goes back, so the file takes `time` here.
    records = journal.text.replace(
        event['occurred_at'], f'2026-08-04T{time}:00+00:00'
    )
    journal.path.write_text(records)


def refusal(t: TestCase, source: Path, *args: str) -> str:
    """Run `args` on `source`, require a refusal, and return the stderr."""
    out, err, code = run_cli(list(args), run_env(source))
    t.assertEqual(out, '')
    t.assertEqual(code, 1)
    return err


def run_env(source: Path) -> dict[str, str]:
    """The variables of a run on `source`, at a fixed terminal width."""
    return {SOURCE_VAR: str(source), 'COLUMNS': '80'}
