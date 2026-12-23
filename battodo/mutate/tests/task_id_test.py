from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, call, patch, sentinel

from ...tests.samples import bare_node
from ..task_id import TaskId

SRC = 'battodo.mutate.task_id'


class TaskIdTests(TestCase):
    """Unit tests for battodo.mutate.task_id.TaskId."""

    def setUp(t) -> None:
        t.node = bare_node()
        t.ti = TaskId(t.node)

    @patch(f'{SRC}.new_task_id', autospec=True)
    def test_value(t, new_task_id: MagicMock) -> None:
        cases: dict[str, tuple[dict[str, str], str, list[Any]]] = {
            'the id on the line, and none is drawn': (
                {'P': '4', 'ID': '9o71lx'},
                '9o71lx',
                [],
            ),
            'an id in upper case stays in upper case': (
                {'ID': 'UC01AB'},
                'UC01AB',
                [],
            ),
            'no id: a new one, drawn once': ({'P': '2'}, 'nw01ab', [call()]),
            'an empty id: a new one, drawn once': (
                {'ID': ''},
                'nw01ab',
                [call()],
            ),
        }
        for name, (fields, expected, draws) in cases.items():
            with t.subTest(name):
                new_task_id.reset_mock()
                new_task_id.return_value = 'nw01ab'
                t.ti.__dict__.pop('value', None)
                t.node.fields = fields

                # Two reads: an id drawn at random must name one task.
                ret = t.ti.value
                again = t.ti.value

                t.assertEqual(ret, expected)
                t.assertEqual(again, expected)
                t.assertEqual(new_task_id.mock_calls, draws)

    def test_new(t) -> None:
        cases = {
            'an id on the line is not new': ({'ID': '9o71lx'}, False),
            'an id in upper case is not new': ({'ID': 'UC01AB'}, False),
            'a line with no id takes a new one': ({'P': '2'}, True),
            'a line with an empty id takes a new one': ({'ID': ''}, True),
        }
        for name, (fields, expected) in cases.items():
            with t.subTest(name):
                t.node.fields = fields
                ret = t.ti.new
                t.assertIs(ret, expected)

        with t.subTest('a new id stays new once it is drawn'):
            t.node.fields = {'P': '2'}
            t.ti.value = 'nw01ab'

            ret = t.ti.new

            t.assertIs(ret, True)

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(TaskId, 'delta', sentinel.delta)
    def test_assignment(t, task_event: MagicMock) -> None:
        t.ti.value = 'nw01ab'

        ret = t.ti.assignment('a-list')

        task_event.assert_called_once_with(
            'TaskUpdated',
            'nw01ab',
            t.node,
            'a-list',
            delta=sentinel.delta,
        )
        t.assertIs(ret, task_event.return_value.event)

    def test_delta(t) -> None:
        t.ti.value = 'nw01ab'
        cases: dict[str, tuple[dict[str, str], dict[str, list[Any]]]] = {
            'an id on the line: no change': ({'ID': '9o71lx'}, {}),
            'no id: the new id against null': (
                {'P': '2'},
                {'ID': [None, 'nw01ab']},
            ),
            'an empty id: against null too': (
                {'ID': ''},
                {'ID': [None, 'nw01ab']},
            ),
        }
        for name, (fields, expected) in cases.items():
            with t.subTest(name):
                t.node.fields = fields
                ret = t.ti.delta
                t.assertEqual(ret, expected)
