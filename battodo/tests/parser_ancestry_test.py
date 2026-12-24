from unittest import TestCase

from ..parser import Ancestry, TaskNode


class AncestryTests(TestCase):
    """Unit tests for battodo.parser.Ancestry."""

    def setUp(t) -> None:
        t.task = TaskNode(
            raw_index=1,
            indent=0,
            done=False,
            title='A task',
            fields={},
        )
        t.subtask = TaskNode(
            raw_index=2,
            indent=2,
            done=False,
            title='A subtask',
            fields={'LOE': '1'},
        )
        t.leaf = TaskNode(
            raw_index=3,
            indent=4,
            done=False,
            title='A fieldless subtask',
            fields={},
        )
        t.an = Ancestry([t.task, t.subtask, t.leaf])

    def test_node(t) -> None:
        ret = t.an.node
        t.assertIs(ret, t.leaf)

    def test_nested(t) -> None:
        with t.subTest('a task below another is nested'):
            ret = t.an.nested
            t.assertTrue(ret)

        with t.subTest('a top-level task is not'):
            t.an._tasks = [t.task]
            ret = t.an.nested
            t.assertFalse(ret)

    def test_nested_path(t) -> None:
        with t.subTest('a task below another: its path'):
            ret = t.an.nested_path
            t.assertEqual(ret, 'A task > A subtask > A fieldless subtask')

        with t.subTest('a top-level task has none'):
            t.an._tasks = [t.task]
            ret = t.an.nested_path
            t.assertIsNone(ret)

    def test_path(t) -> None:
        ret = t.an.path
        t.assertEqual(ret, 'A task > A subtask > A fieldless subtask')
