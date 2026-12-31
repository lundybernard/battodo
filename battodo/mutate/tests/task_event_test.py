from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch, sentinel

from ...tests.samples import bare_node
from ..task_event import Event, TaskEvent, TaskNode


class TaskEventTests(TestCase):
    """Unit tests for battodo.mutate.task_event.TaskEvent."""

    def setUp(t) -> None:
        t.node = bare_node()
        t.te = TaskEvent(
            'TaskUpdated',
            'pp02cd',
            t.node,
            'a-list',
            # Default: delta=None,
            # Default: path=None,
            # Default: attrs=None,
            # Default: day=None,
            # Default: details=None,
        )

    @patch.object(TaskEvent, '_payload', new_callable=PropertyMock)
    @patch.object(TaskEvent, '_stream', new_callable=PropertyMock)
    def test_event(t, stream: PropertyMock, payload: PropertyMock) -> None:
        stream.return_value = 'a stream'
        payload.return_value = sentinel.payload

        ret = t.te.event

        t.assertEqual(ret, Event('TaskUpdated', 'a stream', sentinel.payload))

    def test__stream(t) -> None:
        ret = t.te._stream
        t.assertEqual(ret, 'task/pp02cd')

    @patch.object(TaskEvent, '_snapshot', new_callable=PropertyMock)
    def test__payload(t, snapshot: PropertyMock) -> None:
        snapshot.return_value = sentinel.snapshot

        with t.subTest('default parameters: the snapshot alone'):
            ret = t.te._payload
            t.assertEqual(ret, {'snapshot': sentinel.snapshot})

        with t.subTest('every part, in the order the journal keeps'):
            t.te._delta = {'done': [False, True]}
            t.te._path = 'a path'
            t.te._attrs = {'a_key': 'a value'}
            t.te._day = date(2026, 7, 22)
            t.te._details = {'parent': 'pt01ab'}

            ret = t.te._payload

            in_order = [
                ('delta', {'done': [False, True]}),
                ('snapshot', sentinel.snapshot),
                ('ancestry', 'a path'),
                ('attrs', {'a_key': 'a value'}),
                ('date', '2026-07-22'),
                ('parent', 'pt01ab'),
            ]
            t.assertEqual([*ret.items()], in_order)

    def test__change(t) -> None:
        with t.subTest('no delta takes no key'):
            ret = t.te._change
            t.assertEqual(ret, {})

        with t.subTest('a delta'):
            t.te._delta = {'P': ['4', '5']}
            ret = t.te._change
            t.assertEqual(ret, {'delta': {'P': ['4', '5']}})

    @patch.object(TaskNode, 'listed_snapshot', autospec=True)
    def test__snapshot(t, listed_snapshot: MagicMock) -> None:
        ret = t.te._snapshot
        listed_snapshot.assert_called_once_with(t.node, 'a-list')
        t.assertIs(ret, listed_snapshot.return_value)

    def test__place(t) -> None:
        with t.subTest('no path takes no key'):
            ret = t.te._place
            t.assertEqual(ret, {})

        with t.subTest('a path'):
            t.te._path = 'A task > A subtask of it'
            ret = t.te._place
            t.assertEqual(ret, {'ancestry': 'A task > A subtask of it'})

        with t.subTest('the empty path of a task with no title'):
            t.te._path = ''
            ret = t.te._place
            t.assertEqual(ret, {'ancestry': ''})

    def test__attributes(t) -> None:
        with t.subTest('no attributes take no key'):
            ret = t.te._attributes
            t.assertEqual(ret, {})

        with t.subTest('nor does an empty map'):
            t.te._attrs = {}
            ret = t.te._attributes
            t.assertEqual(ret, {})

        with t.subTest('the attributes of the write'):
            t.te._attrs = {'a_number': '4.50'}
            ret = t.te._attributes
            t.assertEqual(ret, {'attrs': {'a_number': '4.50'}})

    def test__date(t) -> None:
        with t.subTest('no day takes no key'):
            ret = t.te._date
            t.assertEqual(ret, {})

        with t.subTest('the day in ISO form'):
            t.te._day = date(2026, 7, 22)
            ret = t.te._date
            t.assertEqual(ret, {'date': '2026-07-22'})

    def test__extras(t) -> None:
        with t.subTest('no details add no key'):
            ret = t.te._extras
            t.assertEqual(ret, {})

        with t.subTest('each detail is a key of its own'):
            t.te._details = {'parent': 'pt01ab'}
            ret = t.te._extras
            t.assertEqual(ret, {'parent': 'pt01ab'})
