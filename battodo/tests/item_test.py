from datetime import UTC, date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..item import Item, TaskNode
from .samples import bare_node

SRC = 'battodo.item'
TODAY = date(2026, 8, 5)


class ItemTests(TestCase):
    """Unit tests for battodo.item.Item."""

    rank: MagicMock
    multiplier: MagicMock

    def setUp(t) -> None:
        patches = ['rank', 'multiplier']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)

        t.rank.return_value = 10.006
        t.multiplier.return_value = 4.0
        t.node = bare_node()
        t.task = Mock(spec=['path', 'node', 'today'])
        t.task.path = Path('/source-dir/a-list.md')
        t.task.node = t.node
        t.task.today = TODAY
        t.it = Item(t.task)

    @patch(f'{SRC}.Task', autospec=True)
    def test_from_config(t, task: MagicMock) -> None:
        conf = Mock(spec=['view'])
        conf.view = Mock(spec=['rank_due_curve'], rank_due_curve='a-curve')
        now = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)

        ret = Item.from_config(conf, now, selector='a selector')

        # No date goes on, so the clock's day ranks the task.
        task.from_config.assert_called_once_with(
            conf, now, selector='a selector'
        )
        t.assertIs(ret._task, task.from_config.return_value)
        t.assertEqual(ret._raw_curve, 'a-curve')

    def test_require_id(t) -> None:
        selection = Mock(spec=['require_id'])
        t.it._task = Mock(spec=['selection'], selection=selection)

        t.it.require_id()

        selection.require_id.assert_called_once_with()

    def test_category(t) -> None:
        ret = t.it.category
        t.assertEqual(ret, 'a-list')

    def test_node(t) -> None:
        ret = t.it.node
        t.assertIs(ret, t.node)

    @patch(f'{SRC}.parse_curve', autospec=True)
    def test_curve(t, parse_curve: MagicMock) -> None:
        ret = t.it._curve

        # Decoded from the default, since the fixture names no curve.
        t.assertIs(ret, parse_curve.return_value)
        parse_curve.assert_called_once_with('-30:0.5, -7:1.0, 0:2.0, 14:4.0')

    def test_rank(t) -> None:
        t.it._curve = sentinel.curve

        ret = t.it.rank

        # Asked for against the day the task carries, on the item's curve.
        t.assertEqual(ret, 10.006)
        t.rank.assert_called_once_with(t.node, TODAY, sentinel.curve)

    def test_priority(t) -> None:
        ret = t.it.priority
        t.assertEqual(ret, 4.0)
        t.multiplier.assert_called_once_with(t.node)

    def test_subtasks(t) -> None:
        first = TaskNode(
            raw_index=1,
            indent=2,
            done=False,
            title='A fieldless subtask',
            fields={},
        )
        second = TaskNode(
            raw_index=2,
            indent=2,
            done=True,
            title='A closed subtask',
            fields={},
        )
        third = TaskNode(
            raw_index=3,
            indent=2,
            done=False,
            title='A last subtask of it',
            fields={},
        )
        t.node.children = [first, second, third]

        ret = t.it.subtasks

        # The parser's children, done ones included, in file order. No
        # order of the titles is the order of the file.
        t.assertEqual(ret, [first, second, third])
