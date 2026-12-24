from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..task_block import TaskBlock

SRC = 'battodo.mutate.task_block'


class TaskBlockTests(TestCase):
    """Unit tests for battodo.mutate.task_block.TaskBlock."""

    def setUp(t) -> None:
        t.tb = TaskBlock(
            'A new task',
            {'P': '3', 'ID': 'zz01ab'},
            # Default: description=None,
            # Default: indent='',
        )

    @patch.object(TaskBlock, 'lines', ['the task line', 'a description line'])
    def test_entry(t) -> None:
        ret = t.tb.entry
        t.assertEqual(ret, 'the task line')

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(TaskBlock, '_description_lines', new_callable=PropertyMock)
    @patch.object(TaskBlock, '_checked_title', new_callable=PropertyMock)
    def test_lines(
        t,
        checked_title: PropertyMock,
        description_lines: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        checked_title.return_value = 'A checked title'
        description_lines.return_value = sentinel.description_lines
        doc = todo_document.return_value

        with t.subTest('default parameters: the box starts the task line'):
            ret = t.tb.lines

            todo_document.assert_called_once_with('- [ ] A checked title')
            # The fields go on the task line, then its description lines
            # go under it.
            t.assertEqual(
                doc.method_calls,
                [
                    call.set_fields(0, {'P': '3', 'ID': 'zz01ab'}),
                    call.insert_description(0, sentinel.description_lines),
                ],
            )
            t.assertIs(ret, doc.lines)

        with t.subTest('the fields go on the task line in the order given'):
            todo_document.reset_mock()

            _ = t.tb.lines

            names = list(doc.set_fields.call_args.args[1])
            t.assertEqual(names, ['P', 'ID'])

        with t.subTest('the indent goes before the box'):
            todo_document.reset_mock()
            t.tb._indent = '  '

            _ = t.tb.lines

            todo_document.assert_called_once_with('  - [ ] A checked title')

        with t.subTest('a refused title: the description is not read'):
            description_lines.reset_mock()
            checked_title.side_effect = ValueError('a title')

            with t.assertRaisesRegex(ValueError, 'a title'):
                _ = t.tb.lines

            description_lines.assert_not_called()

    @patch(f'{SRC}.SuppliedTitle', autospec=True)
    def test__checked_title(t, supplied_title: MagicMock) -> None:
        ret = t.tb._checked_title
        supplied_title.assert_called_once_with('A new task')
        t.assertIs(ret, supplied_title.return_value.checked)

    @patch(f'{SRC}.SuppliedDescription', autospec=True)
    def test__description_lines(t, supplied_description: MagicMock) -> None:
        with t.subTest('default parameters: an empty description is read'):
            ret = t.tb._description_lines
            supplied_description.assert_called_once_with('')
            t.assertIs(ret, supplied_description.return_value.lines)

        with t.subTest('the lines of the description given, read'):
            supplied_description.reset_mock()
            t.tb._raw_description = 'A description'

            ret = t.tb._description_lines

            supplied_description.assert_called_once_with('A description')
            t.assertIs(ret, supplied_description.return_value.lines)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(TaskBlock, 'lines', ['the task line', 'a description line'])
    def test_node(t, todo_document: MagicMock) -> None:
        node = Mock(spec=['title'], title='The title as parsed')
        todo_document.return_value.tasks = [node]

        ret = t.tb.node

        todo_document.assert_called_once_with(
            '## Open\nthe task line\na description line'
        )
        t.assertIs(ret, node)
        t.assertEqual(ret.title, 'The title as parsed')

    def test_delta(t) -> None:
        with t.subTest('each field given, against nothing, in its order'):
            ret = t.tb.delta

            items = list(ret.items())
            t.assertEqual(
                items,
                [('P', [None, '3']), ('ID', [None, 'zz01ab'])],
            )

        with t.subTest('a field in the title is not in the delta'):
            t.tb._raw_title = 'A title [LOE:5] around it'
            ret = t.tb.delta
            t.assertEqual(ret, {'P': [None, '3'], 'ID': [None, 'zz01ab']})
