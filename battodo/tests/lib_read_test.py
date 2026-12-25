from datetime import UTC, datetime
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, PropertyMock, call, patch, sentinel

from ..lib import (
    get_closed_tasks,
    get_completed,
    get_history,
    get_item,
    get_lists,
    get_view,
)

SRC = 'battodo.lib'


class GetViewTests(TestCase):
    """Unit tests for battodo.lib.get_view."""

    @patch(f'{SRC}.Selection', autospec=True)
    def test_selection(t, selection_class):
        selection, reads = lazy_object('active', 'categories')
        selection_class.from_config.return_value = selection

        ret = get_view(sentinel.conf, sentinel.now, show_all=True)

        t.assertIs(ret, selection)
        selection_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, show_all=True
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.active(), call.categories()])


class GetCompletedTests(TestCase):
    """Unit tests for battodo.lib.get_completed."""

    @patch(f'{SRC}.Digest', autospec=True)
    def test_digest(t, digest_class):
        digest, reads = lazy_object('start', 'groups')
        digest_class.from_config.return_value = digest

        ret = get_completed(sentinel.conf, sentinel.now, period='a period')

        t.assertIs(ret, digest)
        digest_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, period='a period'
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.start(), call.groups()])


class GetItemTests(TestCase):
    """Unit tests for battodo.lib.get_item."""

    @patch(f'{SRC}.Item', autospec=True)
    def test_item(t, item_class):
        item, reads = lazy_object('node', 'rank')
        item_class.from_config.return_value = item

        ret = get_item(sentinel.conf, sentinel.now, selector='a selector')

        t.assertIs(ret, item)
        item_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, selector='a selector'
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.node(), call.rank()])

    @patch(f'{SRC}.Item', autospec=True)
    def test_exact_id(t, item_class):
        item, reads = lazy_object('node', 'rank')
        item.require_id = Mock(spec=[])
        reads.attach_mock(item.require_id, 'require_id')
        item_class.from_config.return_value = item

        get_item(sentinel.conf, sentinel.now, selector='an id', exact_id=True)

        t.assertEqual(
            reads.mock_calls, [call.require_id(), call.node(), call.rank()]
        )


class GetHistoryTests(TestCase):
    """Unit tests for battodo.lib.get_history."""

    @patch(f'{SRC}.TaskHistory', autospec=True)
    def test_history(t, history_class):
        history, reads = lazy_object('title', 'entries')
        history_class.from_config.return_value = history

        ret = get_history(sentinel.conf, sentinel.now, selector='a selector')

        t.assertIs(ret, history)
        history_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, selector='a selector'
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.title(), call.entries()])

    @patch(f'{SRC}.TaskHistory', autospec=True)
    def test_exact_id(t, history_class):
        history, reads = lazy_object('title', 'entries')
        history.require_id = Mock(spec=[])
        reads.attach_mock(history.require_id, 'require_id')
        history_class.from_config.return_value = history

        get_history(
            sentinel.conf, sentinel.now, selector='an id', exact_id=True
        )

        t.assertEqual(
            reads.mock_calls,
            [call.require_id(), call.title(), call.entries()],
        )


class GetListsTests(TestCase):
    """Unit tests for battodo.lib.get_lists."""

    @patch(f'{SRC}.Selection', autospec=True)
    def test_categories(t, selection_class):
        category, reads = lazy_object('rows')
        selection_class.from_config.return_value = Mock(
            spec=['every_category'], every_category=[category]
        )

        ret = get_lists(sentinel.conf, sentinel.now)

        t.assertEqual(ret, [category])
        # A category then holds no row back.
        selection_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, show_all=True
        )
        # The call sorts the rows, so each task is read before it returns.
        t.assertEqual(reads.mock_calls, [call.rows()])


class GetClosedTasksTests(TestCase):
    """Unit tests for battodo.lib.get_closed_tasks."""

    @patch(f'{SRC}.TaskStream', autospec=True)
    @patch(f'{SRC}.TodoSource', autospec=True)
    def test_streams(t, source_class, stream_class):
        source_class.from_config.return_value = Mock(
            spec=['journal'], journal=sentinel.journal
        )
        now = datetime(2026, 8, 5, tzinfo=UTC)

        ret = get_closed_tasks(sentinel.conf, now)

        t.assertIs(ret, stream_class.closed_from_journal.return_value)
        source_class.from_config.assert_called_once_with(sentinel.conf)
        stream_class.closed_from_journal.assert_called_once_with(
            sentinel.journal, UTC
        )


def lazy_object(*names: str) -> tuple[Any, Mock]:
    """An object with a property per name, and a mock that logs each read."""
    reads = Mock(spec=[*names])
    members = {name: PropertyMock() for name in names}
    for name, member in members.items():
        reads.attach_mock(member, name)
    return type('LazyObject', (), members)(), reads
