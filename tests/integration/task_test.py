"""Contract test for the task a command works on, against real files.

The source is a real directory holding a real list. This layer asserts
state; interaction checks stay in the isolation tests beside the code.
"""

from datetime import date
from unittest import TestCase

from battodo.lists import TodoSource
from battodo.task import Task
from tests.environment import TZ
from tests.sources import source_dir

TODAY = date(2026, 8, 8)
A_LIST = """# A list

## Open

- [ ] An identified task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:1t01ab]
- [ ] Unidentified task [P:2]

## Done
"""


class TaskTests(TestCase):
    """Contract tests for battodo.task.Task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.path = t.source / 'a-list.md'
        t.path.write_text(A_LIST, encoding='utf-8')
        t.tk = Task(TodoSource(t.source), '1t01ab', TODAY, TZ)

    def test_path(t) -> None:
        ret = t.tk.path
        t.assertEqual(ret, t.path)

    def test_doc(t) -> None:
        ret = t.tk.doc
        t.assertEqual(ret.text, A_LIST)

    def test_ancestry(t) -> None:
        ret = t.tk.ancestry
        t.assertEqual([task.title for task in ret], ['An identified task'])

    def test_node(t) -> None:
        ret = t.tk.node
        t.assertEqual(ret.title, 'An identified task')

    def test_selection(t) -> None:
        ret = t.tk.selection
        t.assertEqual(
            (ret.record.path, ret.record.task_id),
            (t.path, '1t01ab'),
        )
