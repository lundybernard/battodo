from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    OPEN_HEADING,
    SOURCE,
    TODAY,
    child_node,
    grandchild_node,
    named_task,
    parent_node,
)
from ..update import Update

SRC = 'battodo.mutate.update'


class UpdateTests(TestCase):
    """Unit tests for battodo.mutate.Update."""

    def setUp(t) -> None:
        t.parent = parent_node()
        t.task = named_task(t.parent)
        t.up = Update(t.task, {'P': '5'}, title='A new title')

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.up.write()
        changeset.from_mutation.assert_called_once_with(t.up)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(Update, 'joined', new_callable=PropertyMock)
    @patch.object(Update, 'moved', new_callable=PropertyMock)
    @patch.object(Update, 'text', new_callable=PropertyMock)
    @patch.object(Update, 'path', ANOTHER_PATH)
    def test_lists(
        t,
        text: PropertyMock,
        moved: PropertyMock,
        joined: PropertyMock,
    ) -> None:
        text.return_value = sentinel.text
        joined.return_value = MagicMock(spec=['text'], text=sentinel.joined)

        with t.subTest('the list that holds the task'):
            moved.return_value = False
            ret = t.up.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a move: the list it leaves, then the one it joins'):
            moved.return_value = True

            ret = t.up.lists

            t.assertEqual(
                ret,
                {LIST_PATH: sentinel.text, ANOTHER_PATH: sentinel.joined},
            )

    def test_source(t) -> None:
        ret = t.up.source
        t.assertIs(ret, SOURCE)

    @patch.object(Update, '_target', new_callable=PropertyMock)
    def test_path(t, target: PropertyMock) -> None:
        target.return_value = Mock(spec=['path'], path=ANOTHER_PATH)
        ret = t.up.path
        t.assertIs(ret, ANOTHER_PATH)

    @patch.object(Update, '_target_name', new_callable=PropertyMock)
    def test__target(t, target_name: PropertyMock) -> None:
        target_name.return_value = 'another-list'

        ret = t.up._target

        t.task.source.named.assert_called_once_with('another-list')
        t.assertIs(ret, t.task.source.named.return_value)

    def test__target_name(t) -> None:
        with t.subTest('the list that holds the task'):
            ret = t.up._target_name
            t.assertEqual(ret, 'a-list')

        # An empty name is a name too, and the source refuses it.
        for name in ('another-list', ''):
            with t.subTest('the list the update names', name=name):
                t.up.list_name = name
                ret = t.up._target_name
                t.assertEqual(ret, name)

    @patch.object(Update, 'path', new_callable=PropertyMock)
    def test_moved(t, path: PropertyMock) -> None:
        with t.subTest('the list the task is in: not moved'):
            t.up.list_name = 'a-list'
            path.return_value = LIST_PATH

            ret = t.up.moved

            t.assertIs(ret, False)

        # An empty name is a name too, and the path refuses it.
        for name in ('another-list', ''):
            with t.subTest('another list: moved', name=name):
                t.up.list_name = name
                path.return_value = ANOTHER_PATH

                ret = t.up.moved

                t.assertIs(ret, True)

        with t.subTest('no list named: not moved, and the task is not read'):
            t.up.list_name = None
            del t.task.path

            ret = t.up.moved

            t.assertIs(ret, False)

    @patch.object(Update, '_rewritten', new_callable=PropertyMock)
    @patch.object(Update, 'moved', new_callable=PropertyMock)
    @patch.object(Update, 'document', new_callable=PropertyMock)
    def test_text(
        t,
        document: PropertyMock,
        moved: PropertyMock,
        rewritten: PropertyMock,
    ) -> None:
        document.return_value = MagicMock(spec=['text', 'drop'])
        rewritten.return_value = MagicMock(spec=['block'], block={1, 2, 3})

        with t.subTest('the list with the task rewritten'):
            moved.return_value = False

            ret = t.up.text

            document.return_value.drop.assert_not_called()
            t.assertIs(ret, document.return_value.text)

        with t.subTest('a move: the list without the rewritten block'):
            moved.return_value = True

            ret = t.up.text

            document.return_value.drop.assert_called_once_with({1, 2, 3})
            t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, '_edit', new_callable=PropertyMock)
    @patch.object(Update, 'written', new_callable=PropertyMock)
    def test_document(
        t,
        written: PropertyMock,
        edit: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        edit.return_value = Mock(spec=['apply'])
        doc = todo_document.return_value

        with t.subTest('the edit, applied to a copy of the list of the task'):
            ret = t.up.document

            todo_document.assert_called_once_with(t.task.doc.text)
            edit.return_value.apply.assert_called_once_with(
                doc, sentinel.written
            )
            t.assertIs(ret, doc)

        with t.subTest('a refused value raises before the task is read'):
            written.side_effect = ValueError('a refused value')
            del t.task.doc

            with t.assertRaises(ValueError) as caught:
                _ = t.up.document

            t.assertEqual(str(caught.exception), 'a refused value')

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'document', new_callable=PropertyMock)
    def test__rewritten(
        t,
        document: PropertyMock,
        node: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        document.return_value = MagicMock(spec=['text'], text=sentinel.text)
        node.return_value = t.parent
        other = MagicMock(spec=['raw_index'], raw_index=8)
        rewritten = MagicMock(spec=['raw_index'], raw_index=1)
        todo_document.return_value.tasks = [other, rewritten]

        with t.subTest('the task that keeps the line of the named task'):
            ret = t.up._rewritten
            todo_document.assert_called_once_with(sentinel.text)
            t.assertIs(ret, rewritten)

        with t.subTest('each read parses the list again: the same task'):
            todo_document.reset_mock()

            ret = t.up._rewritten
            again = t.up._rewritten

            t.assertEqual(
                todo_document.call_args_list,
                [call(sentinel.text), call(sentinel.text)],
            )
            t.assertIs(ret, rewritten)
            t.assertIs(again, ret)

    @patch.object(Update, '_rewritten', new_callable=PropertyMock)
    @patch.object(Update, 'document', new_callable=PropertyMock)
    def test_block(t, document: PropertyMock, rewritten: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [
            OPEN_HEADING,
            'the task line',
            'its description line',
            'a line of another task',
            'its child line',
        ]
        rewritten.return_value = MagicMock(spec=['block'], block={4, 1, 2})

        ret = t.up.block

        t.assertEqual(
            ret,
            ['the task line', 'its description line', 'its child line'],
        )

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, '_target', new_callable=PropertyMock)
    @patch.object(Update, 'block', new_callable=PropertyMock)
    def test_joined(
        t,
        block: PropertyMock,
        target: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        block.return_value = ['the task line', 'its child line']
        target.return_value = Mock(
            spec=['text'], text='the other list as read'
        )
        doc = todo_document.return_value

        ret = t.up.joined

        # The block goes in whole, after the last open entry.
        todo_document.assert_called_once_with('the other list as read')
        t.assertEqual(
            doc.method_calls,
            [
                call.append_open('the task line'),
                call.append_open('its child line'),
            ],
        )
        t.assertIs(ret, doc)

    @patch.object(Update, 'checked', new_callable=PropertyMock)
    def test_written(t, checked: PropertyMock) -> None:
        checked.return_value = {'P': '5'}

        with t.subTest('the named fields, on a task that has an id'):
            t.up._task_id = Mock(spec=['new'], new=False)
            ret = t.up.written
            t.assertEqual(ret, {'P': '5'})

        with t.subTest('then an id, on a task that has none'):
            checked.reset_mock()
            t.up._task_id = Mock(
                spec=['new', 'value'],
                new=True,
                value='zz01ab',
            )

            ret = t.up.written

            # The line takes the fields in this order.
            in_order = [('P', '5'), ('ID', 'zz01ab')]
            t.assertEqual([*ret.items()], in_order)

    @patch(f'{SRC}.TaskEdit', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, '_supplied', sentinel.supplied)
    def test__edit(t, node: PropertyMock, task_edit: MagicMock) -> None:
        # The edit looks the task up when it reads a value, not before.
        node.side_effect = ValueError('the task is read')

        ret = t.up._edit

        task_edit.assert_called_once_with(sentinel.supplied, t.up)
        t.assertIs(ret, task_edit.return_value)

    @patch.object(Update, '_supplied', new_callable=PropertyMock)
    def test_node(t, supplied: PropertyMock) -> None:
        supplied.return_value = MagicMock(spec=['refuse_nested'])
        refuse_nested = supplied.return_value.refuse_nested

        with t.subTest('the task the selector names'):
            ret = t.up.node

            refuse_nested.assert_not_called()
            t.assertIs(ret, t.parent)

        with t.subTest('a subtask, once its changes are checked'):
            refuse_nested.reset_mock()
            t.task.ancestry = [t.parent, child_node()]
            t.task.node = t.task.ancestry[-1]

            ret = t.up.node

            refuse_nested.assert_called_once_with('A subtask of it')
            t.assertIs(ret, t.task.node)

        with t.subTest('a refused change of a subtask raises'):
            refuse_nested.reset_mock()
            refuse_nested.side_effect = ValueError('a refused change')

            with t.assertRaises(ValueError) as caught:
                _ = t.up.node

            t.assertEqual(str(caught.exception), 'a refused change')

    @patch.object(Update, '_edit', new_callable=PropertyMock)
    @patch.object(Update, 'moved', new_callable=PropertyMock)
    def test_checked(t, moved: PropertyMock, edit: PropertyMock) -> None:
        edit.return_value = Mock(
            spec=['empty', 'fields'], fields=sentinel.fields
        )

        # Each case: whether the edit is empty, whether the task moves.
        cases = {
            'an edit alone: the fields that change the task': (False, False),
            'a move alone: the same': (True, True),
            'an edit and a move: the same': (False, True),
        }
        for name, (empty, moves) in cases.items():
            with t.subTest(name):
                edit.return_value.empty = empty
                moved.return_value = moves

                ret = t.up.checked

                t.assertIs(ret, sentinel.fields)

        with t.subTest('no edit and no move: refused'):
            edit.return_value.empty = True
            moved.return_value = False

            with t.assertRaises(ValueError) as caught:
                _ = t.up.checked

            t.assertEqual(
                str(caught.exception),
                'nothing to update: name a field, a title, a description '
                'or a list',
            )

        # The list is refused beside an edit that changes the task, and each
        # refusal hides the ones above it.
        edit.return_value.empty = False
        with t.subTest('an unknown list is refused'):
            moved.side_effect = ValueError('an unknown list')

            with t.assertRaises(ValueError) as caught:
                _ = t.up.checked

            t.assertEqual(str(caught.exception), 'an unknown list')

        with t.subTest('a value is refused before the list'):
            # The edit refuses a value when `empty` is read, not before.
            type(edit.return_value).empty = PropertyMock(
                side_effect=ValueError('a refused value')
            )

            with t.assertRaises(ValueError) as caught:
                _ = t.up.checked

            t.assertEqual(str(caught.exception), 'a refused value')

        with t.subTest('--with-subtasks is refused before a value'):
            t.up.with_subtasks = True

            with t.assertRaises(ValueError) as caught:
                _ = t.up.checked

            t.assertEqual(
                str(caught.exception),
                "'a selector' names an open task: --with-subtasks reopens "
                'a closed task and its subtasks',
            )

    @patch(f'{SRC}.SuppliedEdit', autospec=True)
    def test__supplied(t, supplied_edit: MagicMock) -> None:
        t.up.list_name = ''

        ret = t.up._supplied

        # The named values, read against the day of the task. An empty list
        # name is a name too.
        supplied_edit.assert_called_once_with(
            {'P': '5'}, 'A new title', None, TODAY, ''
        )
        t.assertIs(ret, supplied_edit.return_value)

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    def test__task_id(t, node: PropertyMock, task_id: MagicMock) -> None:
        node.return_value = sentinel.node

        # Two reads: a new id must name one task.
        ret = t.up._task_id
        again = t.up._task_id

        task_id.assert_called_once_with(sentinel.node)
        t.assertIs(ret, task_id.return_value)
        t.assertIs(again, ret)

    def test_nested(t) -> None:
        with t.subTest('a top-level task is not nested'):
            ret = t.up.nested
            t.assertFalse(ret)

        with t.subTest('a subtask is, at any depth'):
            t.task.ancestry = [t.parent, child_node(), grandchild_node()]
            ret = t.up.nested
            t.assertTrue(ret)

    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock, node: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']
        node.return_value = t.parent

        ret = t.up.entry

        t.assertEqual(ret, 'the line as written')

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(Update, 'ancestry', new_callable=PropertyMock)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'delta', new_callable=PropertyMock)
    @patch.object(Update, 'path', ANOTHER_PATH)
    def test_events(
        t,
        delta: PropertyMock,
        node: PropertyMock,
        ancestry: PropertyMock,
        task_event: MagicMock,
    ) -> None:
        delta.return_value = sentinel.delta
        node.return_value = t.parent
        ancestry.return_value = MagicMock(spec=['nested_path'])
        ancestry.return_value.nested_path = 'a path'
        t.up._task_id = Mock(spec=['value'], value='pp02cd')
        t.up.attrs = {'cost': '45.00'}

        ret = t.up.events

        # The event names the list the task leaves, not the one it joins.
        task_event.assert_called_once_with(
            'TaskUpdated',
            'pp02cd',
            t.parent,
            'a-list',
            delta=sentinel.delta,
            path='a path',
            attrs={'cost': '45.00'},
        )
        t.assertEqual(ret, [task_event.return_value.event])

    @patch.object(Update, 'moved', new_callable=PropertyMock)
    @patch.object(Update, '_edit', new_callable=PropertyMock)
    @patch.object(Update, 'written', new_callable=PropertyMock)
    @patch.object(Update, 'path', ANOTHER_PATH)
    def test_delta(
        t,
        written: PropertyMock,
        edit: PropertyMock,
        moved: PropertyMock,
    ) -> None:
        written.return_value = sentinel.written
        edit.return_value = Mock(spec=['delta'])
        edit_delta = edit.return_value.delta
        moved.return_value = False

        with t.subTest('the fields written, the title and the description'):
            edit_delta.return_value = {'P': ['4', '5']}

            ret = t.up.delta

            edit_delta.assert_called_once_with(sentinel.written)
            t.assertEqual(ret, {'P': ['4', '5']})

        with t.subTest('a move, from the list it leaves to the one it joins'):
            edit_delta.return_value = {}
            moved.return_value = True

            ret = t.up.delta

            t.assertEqual(ret, {'list': ['a-list', 'another-list']})

    @patch(f'{SRC}.Ancestry', autospec=True)
    def test_ancestry(t, ancestry: MagicMock) -> None:
        ret = t.up.ancestry
        ancestry.assert_called_once_with(t.task.ancestry)
        t.assertIs(ret, ancestry.return_value)
