from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..list_text import ListText, TaskText

SRC = 'battodo.list_text'


class ListTextTests(TestCase):
    """Unit tests for battodo.list_text.ListText."""

    def setUp(t) -> None:
        t.state = Mock(spec=['header', 'children', 'footer'])
        t.lt = ListText(t.state)

    @patch.object(ListText, '_task_lines', new_callable=PropertyMock)
    def test_text(t, task_lines: PropertyMock) -> None:
        t.state.header = ['# A list', '', '## Open']
        t.state.footer = ['', '## Done', '']

        with t.subTest('the task lines stand between header and footer'):
            task_lines.return_value = ['a task line', 'a subtask line']

            ret = t.lt.text

            t.assertEqual(
                ret,
                '# A list\n\n## Open\na task line\na subtask line\n'
                '\n## Done\n',
            )

        with t.subTest('header and footer meet in a list without tasks'):
            task_lines.return_value = []
            ret = t.lt.text
            t.assertEqual(ret, '# A list\n\n## Open\n\n## Done\n')

    @patch(f'{SRC}.TaskText', autospec=True)
    def test__task_lines(t, task_text: MagicMock) -> None:
        t.state.children = [sentinel.first, sentinel.last]
        task_text.side_effect = [
            Mock(spec=['lines'], lines=['the first', 'its subtask']),
            Mock(spec=['lines'], lines=['the last']),
        ]

        ret = t.lt._task_lines

        t.assertEqual(ret, ['the first', 'its subtask', 'the last'])
        t.assertEqual(
            task_text.call_args_list,
            [call(sentinel.first, 0), call(sentinel.last, 0)],
        )


class TaskTextTests(TestCase):
    """Unit tests for battodo.list_text.TaskText."""

    def setUp(t) -> None:
        t.state = Mock(
            spec=['title', 'fields', 'description', 'done', 'children']
        )
        t.state.title = 'A title'
        t.state.fields = {'P': '3', 'TAGS': '', 'ID': 'ab12cd'}
        t.tt = TaskText(t.state, 2)

    @patch.object(TaskText, '_subtask_lines', new_callable=PropertyMock)
    @patch.object(TaskText, '_description_lines', new_callable=PropertyMock)
    @patch.object(TaskText, '_line', new_callable=PropertyMock)
    def test_lines(
        t,
        line: PropertyMock,
        description_lines: PropertyMock,
        subtask_lines: PropertyMock,
    ) -> None:
        line.return_value = 'the task line'
        description_lines.return_value = ['a description line', 'and another']
        subtask_lines.return_value = ['a subtask line', 'and another']

        ret = t.tt.lines

        t.assertEqual(
            ret,
            [
                'the task line',
                'a description line',
                'and another',
                'a subtask line',
                'and another',
            ],
        )

    def test__line(t) -> None:
        with t.subTest('an open task, two spaces for each level'):
            t.state.done = False
            ret = t.tt._line
            t.assertEqual(ret, '    - [ ] A title [P:3] [TAGS:] [ID:ab12cd]')

        with t.subTest('a closed task carries an x'):
            t.state.done = True
            ret = t.tt._line
            t.assertEqual(ret, '    - [x] A title [P:3] [TAGS:] [ID:ab12cd]')

        with t.subTest('one space before the first field without a title'):
            t.state.title = ''
            ret = t.tt._line
            t.assertEqual(ret, '    - [x] [P:3] [TAGS:] [ID:ab12cd]')

    def test__description_lines(t) -> None:
        with t.subTest('no line without a description'):
            t.state.description = None
            ret = t.tt._description_lines
            t.assertEqual(ret, [])

        with t.subTest('one line for an empty description'):
            t.state.description = ''
            ret = t.tt._description_lines
            t.assertEqual(ret, ['          '])

        with t.subTest('each line six spaces past the task line'):
            t.state.description = 'the first line\nthe last line'

            ret = t.tt._description_lines

            t.assertEqual(
                ret,
                [
                    '          the first line',
                    '          the last line',
                ],
            )

    @patch(f'{SRC}.TaskText', autospec=True)
    def test__subtask_lines(t, task_text: MagicMock) -> None:
        t.state.children = [sentinel.first, sentinel.last]
        task_text.side_effect = [
            Mock(spec=['lines'], lines=['the first', 'its subtask']),
            Mock(spec=['lines'], lines=['the last']),
        ]

        ret = t.tt._subtask_lines

        t.assertEqual(ret, ['the first', 'its subtask', 'the last'])
        t.assertEqual(
            task_text.call_args_list,
            [call(sentinel.first, 3), call(sentinel.last, 3)],
        )
