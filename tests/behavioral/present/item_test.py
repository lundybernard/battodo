"""Behavioral tests for the views of one item, against real files."""

from json import loads
from unittest import TestCase

from battodo.present import ItemJsonView, ItemView
from tests.items import a_three_task_source, read

# A list whose one subtask repeats.
REPEATING_CHORES = (
    '## Open\n'
    '- [ ] A chore [P:2] [ID:ch01ab]\n'
    '  - [ ] A repeating step [DUE:2026-08-12] [REPEAT:7d] [ID:rs01ab]\n'
)

UNDATED_TEXT = """Undated task
  list  a-list
  id    -
  rank  2.0
  P     2.0"""

# The chore of REPEATING_CHORES: its subtask shows its repeat.
CHORE_TEXT = """A chore
  list  another-list
  id    ch01ab
  rank  2.0
  P     2.0
  subtasks
    [ ] A repeating step [DUE:2026-08-12] [REPEAT:7d] [ID:rs01ab]"""

# Ranked 1.952 on the day of NOW, which a view row shows as 2.0. The
# published rank, 1.95, would show as 1.9.
SOON_TEXT = """Soon task
  list   a-list
  id     -
  rank   2.0
  P      1.0
  DUE    2026-08-09
  ADDED  2026-07-25"""


class ItemJsonViewTests(TestCase):
    """Behavioral tests for battodo.present.ItemJsonView.json."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_three_task_source(t)

    def test_absent_field_is_null(t) -> None:
        ret = ItemJsonView(read(t.source, 'Undated')).json
        t.assertEqual(
            loads(ret),
            {
                'list': 'a-list',
                'id': None,
                'title': 'Undated task',
                'done': False,
                'rank': 2.0,
                'priority': 2.0,
                'loe': None,
                'due': None,
                'earliest_due': None,
                'added': None,
                'repeat': None,
                'tags': [],
                'description': None,
                'subtasks': [],
            },
        )

    def test_repeating_subtask_carries_its_repeat(t) -> None:
        listed = t.source / 'another-list.md'
        listed.write_text(REPEATING_CHORES, encoding='utf-8')

        ret = ItemJsonView(read(t.source, 'ch01ab')).json

        (subtask,) = loads(ret)['subtasks']
        t.assertEqual(subtask['repeat'], '7d')


class ItemViewTests(TestCase):
    """Behavioral tests for battodo.present.ItemView.text."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_three_task_source(t)

    def test_absent_field_and_empty_subtasks_are_left_out(t) -> None:
        ret = ItemView(read(t.source, 'Undated')).text
        t.assertEqual(ret, UNDATED_TEXT)

    def test_rank_reads_as_a_view_row_shows_it(t) -> None:
        ret = ItemView(read(t.source, 'Soon')).text
        t.assertEqual(ret, SOON_TEXT)

    def test_repeating_subtask_shows_its_repeat(t) -> None:
        listed = t.source / 'another-list.md'
        listed.write_text(REPEATING_CHORES, encoding='utf-8')

        ret = ItemView(read(t.source, 'ch01ab')).text

        t.assertEqual(ret, CHORE_TEXT)
