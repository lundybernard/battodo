"""Contract tests for the single-item read, against real files.

One test per public name, one subtest per code path. Inputs are real
directories that hold real todo lists. This layer asserts return
values; interaction checks stay in the isolation tests beside the code.
"""

from json import loads
from unittest import TestCase

from battodo.present import ItemJsonView, ItemView
from tests.items import a_three_task_source, read

PARENT_TEXT = """A parent task
  list         a-list
  id           pt01ab
  rank         8.0
  P            4.0
  LOE          8
  DUE          2026-08-12
  TAGS         b-tag, a-tag
  ADDED        2026-07-06
  description  A description of the task.
               Its second line.
  subtasks
    [ ] An open subtask [LOE:2]
    [ ] The fieldless subtask
    [x] A closed subtask [LOE:1]"""


class ItemJsonViewTests(TestCase):
    """Contract tests for battodo.present.ItemJsonView.json."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_three_task_source(t)

    def test_json(t) -> None:
        with t.subTest('the item, its fields, and its children'):
            ret = ItemJsonView(read(t.source, 'pt01ab')).json
            t.assertEqual(
                loads(ret),
                {
                    'list': 'a-list',
                    'id': 'pt01ab',
                    'title': 'A parent task',
                    'done': False,
                    'rank': 8.0,
                    'priority': 4.0,
                    'loe': 8,
                    'due': '2026-08-12',
                    'earliest_due': '2026-08-12',
                    'added': '2026-07-06',
                    'repeat': None,
                    'tags': ['b-tag', 'a-tag'],
                    'description': (
                        'A description of the task.\nIts second line.'
                    ),
                    'subtasks': [
                        {
                            'id': None,
                            'title': 'An open subtask',
                            'done': False,
                            'loe': 2,
                            'due': None,
                            'earliest_due': None,
                            'repeat': None,
                            'tags': [],
                            'description': None,
                            'subtasks': [],
                        },
                        {
                            'id': None,
                            'title': 'The fieldless subtask',
                            'done': False,
                            'loe': None,
                            'due': None,
                            'earliest_due': None,
                            'repeat': None,
                            'tags': [],
                            'description': None,
                            'subtasks': [],
                        },
                        {
                            'id': None,
                            'title': 'A closed subtask',
                            'done': True,
                            'loe': 1,
                            'due': None,
                            'earliest_due': None,
                            'repeat': None,
                            'tags': [],
                            'description': None,
                            'subtasks': [],
                        },
                    ],
                },
            )


class ItemViewTests(TestCase):
    """Contract tests for battodo.present.ItemView.text."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_three_task_source(t)

    def test_text(t) -> None:
        with t.subTest('every stored field, the description, the children'):
            ret = ItemView(read(t.source, 'pt01ab')).text
            t.assertEqual(ret, PARENT_TEXT)

        with t.subTest('part of a title selects the same task'):
            ret = ItemView(read(t.source, 'a parent')).text
            t.assertEqual(ret, PARENT_TEXT)
