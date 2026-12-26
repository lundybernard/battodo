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
from tests.sources import source_dir, write

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)

# The due date of the task is empty: its row is the label, then blanks.
ZEROED_TEXT = (
    'A zeroed task\n'
    '  list  a-list\n'
    '  id    zt01ab\n'
    '  rank  2.0\n'
    '  P     2.0\n'
    '  LOE   0\n'
    '  DUE   \n'
    '  subtasks\n'
    '    [ ] A zeroed subtask, undated [LOE:0] [DUE:] [ID:zs01ab]\n'
    '    [ ] The fieldless subtask\n'
)
ZEROED_JSON = """\
{
  "list": "a-list",
  "id": "zt01ab",
  "title": "A zeroed task",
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
      "id": "zs01ab",
      "title": "A zeroed subtask, undated",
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
      "title": "The fieldless subtask",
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

── A list ─────────────────────────────────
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
      "name": "a-list",
      "hidden": 0,
      "tasks": [
        {
          "list": "a-list",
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
          "list": "a-list",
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

── A list ────────────────────────────────────────
  RANK    P  LOE  TASK                  DUE
   1.0  2.0       D due first           2026-09-30
   1.0  2.0       C due later           2026-10-30
   1.0  1.0       A undated
   1.0  1.0       B empty due
   1.0  1.0       a small letter
"""
TWINS_TEXT = """\
Wednesday 2026-08-05 10:30

── A list ─────────────────────────────────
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
      "name": "a-list",
      "hidden": 0,
      "tasks": [
        {
          "list": "a-list",
          "id": "ct01ab",
          "title": "A caf\u00e9 task",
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
  "list": "a-list",
  "id": "ct01ab",
  "title": "A caf\u00e9 task",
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
  "title": "A caf\u00e9 task",
  "entries": [
    {
      "kind": "TaskAnnotated",
      "day": "2026-08-04",
      "attrs": {
        "note": "A caf\u00e9 note"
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
      "name": "a-list",
      "entries": [
        {
          "date": "2026-08-04",
          "title": "A caf\u00e9 record",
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
            'a-list',
            '- [ ] A zeroed task [P:2] [LOE:0] [DUE:] [ID:zt01ab]',
            '  - [ ] A zeroed subtask, undated [LOE:0] [DUE:] [ID:zs01ab]',
            '  - [ ] The fieldless subtask',
        )

        with t.subTest('the text shows both, on the task and on its step'):
            ret = output(t, t.source, 'task', 'zt01ab', 'show')
            t.assertEqual(ret, ZEROED_TEXT)

        with t.subTest('the document holds 0 and an empty text, not null'):
            ret = output(
                t, t.source, 'task', 'zt01ab', 'show', '--format', 'json'
            )
            t.assertEqual(ret, ZEROED_JSON)

    def test_view(t) -> None:
        write(
            t.source,
            'a-list',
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
                'a-list',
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
                'a-list',
                '- [ ] A twin [P:2] [LOE:5] [ID:tw03ab]',
                '- [ ] A twin [P:2] [LOE:3] [ID:tw01ab]',
                '- [ ] A twin [P:2] [LOE:8] [ID:tw02ab]',
            )

            ret = output(t, t.source, 'view')

            t.assertEqual(ret, TWINS_TEXT)

    def test_history(t) -> None:
        # An update has the later hour: no order by kind or by hour passes.
        update = {'kind': 'TaskUpdated', 'time': '20:00'}
        annotate(t.source, 'tt01ab', 'Tied task 1', 'A first note')
        annotate(t.source, 'tt02ab', 'Tied task 2', 'A note', **update)
        annotate(t.source, 'tt01ab', 'Tied task 1', 'An update', **update)
        annotate(t.source, 'tt03ab', 'Tied task 3', 'A note')
        annotate(t.source, 'tt01ab', 'Tied task 1', 'A third note')

        with t.subTest('entries of one day: the last recorded first'):
            ret = output(t, t.source, 'task', 'tt01ab', 'history')
            t.assertEqual(
                ret,
                'Tied task 1 [ID:tt01ab]\n'
                '  2026-08-04  TaskAnnotated\n'
                '    note=A third note\n'
                '  2026-08-04  TaskUpdated\n'
                '    note=An update\n'
                '  2026-08-04  TaskAnnotated\n'
                '    note=A first note\n',
            )

        with t.subTest('tasks of one day: the last recorded first'):
            ret = refusal(t, t.source, 'task', 'tied', 'history')
            t.assertEqual(
                ret,
                "'tied' matches 3 tasks in the journal:\n"
                'tt01ab  2026-08-04  Tied task 1\n'
                'tt03ab  2026-08-04  Tied task 3\n'
                'tt02ab  2026-08-04  Tied task 2\n',
            )


class AccentTests(TestCase):
    """Pins on a letter outside ASCII in the JSON of each read command."""

    maxDiff = None

    def setUp(t) -> None:
        pin_clock(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', '- [ ] A café task [ID:ct01ab]')
        (t.source / 'completed.md').write_text(
            '2026-08-04 | a-list | DONE | A café record\n',
            encoding='utf-8',
        )
        annotate(t.source, 'ct01ab', 'A café task', 'A café note')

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
        write(t.source, 'a-readable-list', '- [ ] A readable task [ID:rt01ab]')
        (t.source / 'an-undecodable-list.md').write_bytes(
            b'## Open\n\n- [ ] A caf\xe9 task\n'
        )

    def test_refusal(t) -> None:
        cases = {
            'view shows no list': ('view',),
            'show finds no task, not even in the other list': (
                'task',
                'rt01ab',
                'show',
            ),
        }

        for name, args in cases.items():
            with t.subTest(name):
                ret = refusal(t, t.source, *args)
                t.assertEqual(
                    ret,
                    "'utf-8' codec can't decode byte 0xe9 in position 20: "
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
        source_file='a-list.md',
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
