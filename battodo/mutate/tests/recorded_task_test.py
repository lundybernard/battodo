from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, patch, sentinel

from ..recorded_task import RecordedTask

SRC = 'battodo.mutate.recorded_task'


class RecordedTaskTests(TestCase):
    """Unit tests for battodo.mutate.recorded_task.RecordedTask."""

    def setUp(t) -> None:
        t.snapshot: dict[str, Any] = {
            'title': 'A task',
            'done': False,
            'fields': {'P': '4', 'ID': '9o71lx'},
        }
        t.rt = RecordedTask(t.snapshot, 1)

    @patch.object(RecordedTask, 'children', new_callable=PropertyMock)
    @patch.object(RecordedTask, 'description_lines', new_callable=PropertyMock)
    @patch.object(RecordedTask, 'line', new_callable=PropertyMock)
    def test_lines(
        t,
        line: PropertyMock,
        description_lines: PropertyMock,
        children: PropertyMock,
    ) -> None:
        line.return_value = 'the task line'
        description_lines.return_value = ['a description line']
        children.return_value = [
            Mock(spec=['lines'], lines=['a child line', 'its child line']),
        ]

        ret = t.rt.lines

        t.assertEqual(
            ret,
            [
                'the task line',
                'a description line',
                'a child line',
                'its child line',
            ],
        )

    def test_line(t) -> None:
        ret = t.rt.line
        # Checked off, whatever the record says: the task is closed.
        t.assertEqual(ret, '  - [x] A task [P:4] [ID:9o71lx]')

    def test_indent(t) -> None:
        ret = t.rt.indent
        t.assertEqual(ret, '  ')

    def test_description_lines(t) -> None:
        with t.subTest('none without a description'):
            ret = t.rt.description_lines
            t.assertEqual(ret, [])

        with t.subTest('each line under the title'):
            t.snapshot['description'] = 'A line.\nAnother line.'
            ret = t.rt.description_lines
            t.assertEqual(
                ret,
                ['        A line.', '        Another line.'],
            )

    @patch(f'{SRC}.RecordedTask', autospec=True)
    def test_children(t, recorded_task: MagicMock) -> None:
        with t.subTest('none recorded'):
            ret = t.rt.children
            t.assertEqual(ret, [])

        with t.subTest('each one level deeper'):
            t.snapshot['children'] = [sentinel.child]
            ret = t.rt.children
            recorded_task.assert_called_once_with(sentinel.child, 2)
            t.assertEqual(ret, [recorded_task.return_value])

    @patch.object(RecordedTask, 'children', new_callable=PropertyMock)
    def test_ids(t, children: PropertyMock) -> None:
        children.return_value = [
            Mock(spec=['ids'], ids={'cc03ef', 'gc04gh'}),
            Mock(spec=['ids'], ids=set()),
        ]

        with t.subTest('its own id and each below it'):
            ret = t.rt.ids
            t.assertEqual(ret, {'9o71lx', 'cc03ef', 'gc04gh'})

        with t.subTest('a task with no id adds none'):
            t.snapshot['fields'] = {'P': '4'}
            ret = t.rt.ids
            t.assertEqual(ret, {'cc03ef', 'gc04gh'})
