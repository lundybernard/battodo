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

    @patch.object(RecordedTask, '_children', new_callable=PropertyMock)
    @patch.object(
        RecordedTask, '_description_lines', new_callable=PropertyMock
    )
    @patch.object(RecordedTask, '_line', new_callable=PropertyMock)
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

    def test__line(t) -> None:
        with t.subTest('checked off, whatever the record says'):
            ret = t.rt._line
            t.assertEqual(ret, '  - [x] A task [P:4] [ID:9o71lx]')

        with t.subTest('an empty title keeps both spaces around it'):
            t.snapshot['title'] = ''
            ret = t.rt._line
            t.assertEqual(ret, '  - [x]  [P:4] [ID:9o71lx]')

    def test__indent(t) -> None:
        for depth, indent in {0: '', 1: '  ', 2: '    '}.items():
            with t.subTest('two spaces for each level above', depth=depth):
                t.rt._depth = depth
                ret = t.rt._indent
                t.assertEqual(ret, indent)

    def test__fields(t) -> None:
        with t.subTest('each field, in recorded order'):
            ret = t.rt._fields
            t.assertEqual(ret, ' [P:4] [ID:9o71lx]')

        with t.subTest('an empty value keeps its field'):
            t.snapshot['fields'] = {'P': '', 'ID': '9o71lx'}
            ret = t.rt._fields
            t.assertEqual(ret, ' [P:] [ID:9o71lx]')

        with t.subTest('nothing without a field'):
            t.snapshot['fields'] = {}
            ret = t.rt._fields
            t.assertEqual(ret, '')

    @patch.object(RecordedTask, '_description', new_callable=PropertyMock)
    @patch.object(RecordedTask, '_description_indent', '    ')
    def test__description_lines(t, description: PropertyMock) -> None:
        for empty in (None, ''):
            with t.subTest('none without a description', description=empty):
                description.reset_mock()
                description.return_value = empty

                ret = t.rt._description_lines

                t.assertEqual(ret, [])

        with t.subTest('each line under the title'):
            description.reset_mock()
            description.return_value = 'A line.\nAnother line.'

            ret = t.rt._description_lines

            t.assertEqual(ret, ['    A line.', '    Another line.'])

        with t.subTest('a Unicode line separator does not end a line'):
            description.reset_mock()
            description.return_value = 'A line.\N{LINE SEPARATOR}Its end.'

            ret = t.rt._description_lines

            t.assertEqual(ret, ['    A line.\N{LINE SEPARATOR}Its end.'])

    def test__description(t) -> None:
        with t.subTest('None without one'):
            ret = t.rt._description
            t.assertIsNone(ret)

        with t.subTest('the description as recorded'):
            t.snapshot['description'] = 'A line.\nAnother line.'
            ret = t.rt._description
            t.assertEqual(ret, 'A line.\nAnother line.')

    def test__description_indent(t) -> None:
        ret = t.rt._description_indent
        t.assertEqual(ret, '        ')

    @patch(f'{SRC}.RecordedTask', autospec=True)
    def test__children(t, recorded_task: MagicMock) -> None:
        with t.subTest('none recorded'):
            ret = t.rt._children
            t.assertEqual(ret, [])

        with t.subTest('each one level deeper'):
            t.snapshot['children'] = [sentinel.child]
            ret = t.rt._children
            recorded_task.assert_called_once_with(sentinel.child, 2)
            t.assertEqual(ret, [recorded_task.return_value])

    @patch.object(RecordedTask, '_children', new_callable=PropertyMock)
    @patch.object(RecordedTask, '_own_ids', {'9o71lx'})
    def test_ids(t, children: PropertyMock) -> None:
        with t.subTest('its own id and each below it'):
            children.return_value = [
                Mock(spec=['ids'], ids={'cc03ef', 'gc04gh'}),
                Mock(spec=['ids'], ids={'sc05ij'}),
            ]

            ret = t.rt.ids

            t.assertEqual(ret, {'9o71lx', 'cc03ef', 'gc04gh', 'sc05ij'})

        with t.subTest('no task below it: its own id'):
            children.reset_mock()
            children.return_value = []

            ret = t.rt.ids

            t.assertEqual(ret, {'9o71lx'})

    def test__own_ids(t) -> None:
        with t.subTest('the id of the task'):
            ret = t.rt._own_ids
            t.assertEqual(ret, {'9o71lx'})

        for name, fields in {
            'no id': {'P': '4'},
            'an empty id counts as none': {'P': '4', 'ID': ''},
        }.items():
            with t.subTest(name):
                t.snapshot['fields'] = fields
                ret = t.rt._own_ids
                t.assertEqual(ret, set())
