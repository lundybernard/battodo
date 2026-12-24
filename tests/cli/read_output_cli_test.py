"""Pins on the output of the commands that read.

Each test writes a small source of its own, runs the console entry point
in process, and compares the whole output with a literal. The committed
fixture lists hold none of these inputs.
"""

from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ
from tests.integration.view_test import source_dir, write

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
SOURCE_VAR = 'BATTODO_VIEW_SOURCE_DIR'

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
            ret = output(t, t.source, 'show', 'pf01ab')
            t.assertEqual(ret, FENCE_TEXT)

        with t.subTest('the document holds 0 and an empty text, not null'):
            ret = output(t, t.source, 'show', 'pf01ab', '--format', 'json')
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


def run_env(source: Path) -> dict[str, str]:
    """The variables of a run on `source`, at a fixed terminal width."""
    return {SOURCE_VAR: str(source), 'COLUMNS': '80'}
