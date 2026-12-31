from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    OPEN_HEADING,
    SOURCE,
    child_node,
    named_task,
    parent_node,
)
from ..update import OpenTaskError, RefusalError, Update

SRC = 'battodo.mutate.update'


class UpdateTests(TestCase):
    """Unit tests for battodo.mutate.Update."""

    def setUp(t) -> None:
        t.parent = parent_node()
        t.task = named_task(t.parent)
        t.supplied = Mock(spec=['list_name', 'refuse_nested'], list_name=None)
        t.up = Update(t.task, t.supplied)

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.assertEqual(t.up.warnings, ())

        t.up.write(sentinel.author)

        changeset.from_mutation.assert_called_once_with(t.up)
        write = changeset.from_mutation.return_value.write
        write.assert_called_once_with(sentinel.author)
        t.assertIs(t.up.warnings, write.return_value)

    @patch.object(Update, '_joined', new_callable=PropertyMock)
    @patch.object(Update, '_moved', new_callable=PropertyMock)
    @patch.object(Update, '_text', new_callable=PropertyMock)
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

        with t.subTest('a move: the list it leaves and the one it joins'):
            moved.return_value = True

            ret = t.up.lists

            t.assertEqual(
                ret,
                {LIST_PATH: sentinel.text, ANOTHER_PATH: sentinel.joined},
            )

        with t.subTest('a refused text: the move is not read'):
            text.reset_mock()
            moved.reset_mock()
            text.side_effect = ValueError('a refused text')

            with t.assertRaises(ValueError) as caught:
                _ = t.up.lists

            t.assertEqual(str(caught.exception), 'a refused text')
            moved.assert_not_called()

    @patch.object(Update, '_target', new_callable=PropertyMock)
    def test_lists_read(t, target: PropertyMock) -> None:
        target.return_value = Mock(
            spec=['path', 'text'], path=ANOTHER_PATH, text='the list it joins'
        )

        with t.subTest('a move: the list it leaves, the list it joins'):
            ret = t.up.lists_read
            t.assertEqual(
                ret,
                {
                    LIST_PATH: 'the list as read',
                    ANOTHER_PATH: 'the list it joins',
                },
            )

        with t.subTest('no move: the one list'):
            target.reset_mock()
            target.return_value.path = LIST_PATH
            target.return_value.text = 'the list as read'

            ret = t.up.lists_read

            t.assertEqual(ret, {LIST_PATH: 'the list as read'})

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
                t.supplied.list_name = name
                ret = t.up._target_name
                t.assertEqual(ret, name)

    @patch.object(Update, 'path', new_callable=PropertyMock)
    def test__moved(t, path: PropertyMock) -> None:
        with t.subTest('the list the task is in: not moved'):
            t.supplied.list_name = 'a-list'
            path.return_value = LIST_PATH

            ret = t.up._moved

            t.assertIs(ret, False)

        # An empty name is a name too, and the path refuses it.
        for name in ('another-list', ''):
            with t.subTest('another list: moved', name=name):
                t.supplied.list_name = name
                path.return_value = ANOTHER_PATH

                ret = t.up._moved

                t.assertIs(ret, True)

        with t.subTest('a name in another case: moved'):
            path.reset_mock()
            t.supplied.list_name = 'the-list-named'
            path.return_value = LIST_PATH.with_name('A-list.md')

            ret = t.up._moved

            t.assertIs(ret, True)

        with t.subTest('an unknown list is refused'):
            path.reset_mock()
            t.supplied.list_name = 'an-unknown-list'
            path.side_effect = ValueError('an unknown list')

            with t.assertRaises(ValueError) as caught:
                _ = t.up._moved

            t.assertEqual(str(caught.exception), 'an unknown list')

        with t.subTest('no list named: not moved, and the task is not read'):
            t.supplied.list_name = None
            del t.task.path

            ret = t.up._moved

            t.assertIs(ret, False)

    @patch.object(Update, '_rewritten', new_callable=PropertyMock)
    @patch.object(Update, '_moved', new_callable=PropertyMock)
    @patch.object(Update, '_document', new_callable=PropertyMock)
    def test__text(
        t,
        document: PropertyMock,
        moved: PropertyMock,
        rewritten: PropertyMock,
    ) -> None:
        document.return_value = MagicMock(spec=['text', 'drop'])
        # Not the block of the task as it was, which `node` holds.
        rewritten.return_value = MagicMock(spec=['block'], block={4, 5, 6})

        with t.subTest('the list with the task rewritten'):
            moved.return_value = False

            ret = t.up._text

            document.return_value.drop.assert_not_called()
            t.assertIs(ret, document.return_value.text)

        with t.subTest('a move: the list without the rewritten block'):
            moved.return_value = True

            ret = t.up._text

            document.return_value.drop.assert_called_once_with({4, 5, 6})
            t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, '_edit', new_callable=PropertyMock)
    @patch.object(Update, '_written', new_callable=PropertyMock)
    def test__document(
        t,
        written: PropertyMock,
        edit: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        edit.return_value = Mock(spec=['apply'])
        doc = todo_document.return_value

        with t.subTest('the edit, applied to a copy of the list of the task'):
            ret = t.up._document

            todo_document.assert_called_once_with(t.task.doc.text)
            edit.return_value.apply.assert_called_once_with(
                doc, sentinel.written
            )
            t.assertIs(ret, doc)

        with t.subTest('a refused value raises before the task is read'):
            written.side_effect = ValueError('a refused value')
            del t.task.doc

            with t.assertRaises(ValueError) as caught:
                _ = t.up._document

            t.assertEqual(str(caught.exception), 'a refused value')

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, '_document', new_callable=PropertyMock)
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

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, '_target', new_callable=PropertyMock)
    @patch.object(Update, '_block', new_callable=PropertyMock)
    def test__joined(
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

        ret = t.up._joined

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

    @patch.object(Update, '_rewritten', new_callable=PropertyMock)
    @patch.object(Update, '_document', new_callable=PropertyMock)
    def test__block(
        t, document: PropertyMock, rewritten: PropertyMock
    ) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [
            OPEN_HEADING,
            'the task line',
            'its description line',
            'a line of another task',
            'its child line',
        ]
        rewritten.return_value = MagicMock(spec=['block'], block={4, 1, 2})

        ret = t.up._block

        t.assertEqual(
            ret,
            ['the task line', 'its description line', 'its child line'],
        )

    @patch.object(Update, '_id_field', new_callable=PropertyMock)
    @patch.object(Update, '_checked', new_callable=PropertyMock)
    def test__written(
        t, checked: PropertyMock, id_field: PropertyMock
    ) -> None:
        checked.return_value = {'P': '5'}
        id_field.return_value = {'ID': 'zz01ab'}

        with t.subTest('the named fields, then the new id'):
            ret = t.up._written

            # The line takes the fields in this order.
            in_order = [('P', '5'), ('ID', 'zz01ab')]
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('a refused field raises before the id is read'):
            checked.reset_mock()
            id_field.reset_mock()
            checked.side_effect = ValueError('a refused field')
            id_field.side_effect = ValueError('the id is read')

            with t.assertRaises(ValueError) as caught:
                _ = t.up._written

            t.assertEqual(str(caught.exception), 'a refused field')

    @patch(f'{SRC}.TaskEdit', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    def test__edit(t, node: PropertyMock, task_edit: MagicMock) -> None:
        # The edit looks the task up when it reads a value, not before.
        node.side_effect = ValueError('the task is read')

        ret = t.up._edit

        task_edit.assert_called_once_with(t.supplied, t.up)
        t.assertIs(ret, task_edit.return_value)

    @patch.object(Update, '_ancestry', new_callable=PropertyMock)
    def test_node(t, ancestry: PropertyMock) -> None:
        refuse_nested = t.supplied.refuse_nested
        child = child_node()
        ancestry.return_value = Mock(spec=['nested', 'node'])

        with t.subTest('the task the selector names'):
            ancestry.return_value.nested = False
            ancestry.return_value.node = t.parent

            ret = t.up.node

            refuse_nested.assert_not_called()
            t.assertIs(ret, t.parent)

        with t.subTest('a subtask, once its changes are checked'):
            refuse_nested.reset_mock()
            ancestry.return_value.nested = True
            ancestry.return_value.node = child

            ret = t.up.node

            refuse_nested.assert_called_once_with('A subtask of it')
            t.assertIs(ret, child)

        with t.subTest('a refused change of a subtask raises'):
            refuse_nested.reset_mock()
            refuse_nested.side_effect = ValueError('a refused change')

            with t.assertRaises(ValueError) as caught:
                _ = t.up.node

            t.assertEqual(str(caught.exception), 'a refused change')

    @patch.object(Update, '_no_change', 'the refusal of no change')
    @patch.object(Update, '_edit', new_callable=PropertyMock)
    @patch.object(Update, '_moved', new_callable=PropertyMock)
    def test__checked(t, moved: PropertyMock, edit: PropertyMock) -> None:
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

                ret = t.up._checked

                t.assertIs(ret, sentinel.fields)

        with t.subTest('attributes alone: the same'):
            edit.reset_mock()
            moved.reset_mock()
            edit.return_value.empty = True
            moved.return_value = False
            t.up._attrs = {'a_key': 'a value'}

            ret = t.up._checked

            t.assertIs(ret, sentinel.fields)

        with t.subTest('no edit and no move: refused'):
            edit.return_value.empty = True
            moved.return_value = False
            t.up._attrs = {}
            t.up._day = sentinel.day

            with t.assertRaises(RefusalError) as unchanged:
                _ = t.up._checked

            t.assertEqual(str(unchanged.exception), 'the refusal of no change')
            t.assertIsNone(unchanged.exception.field)

        # The list is refused beside an edit that changes the task, and each
        # refusal hides the ones above it.
        edit.return_value.empty = False
        with t.subTest('an unknown list is refused'):
            moved.side_effect = ValueError('an unknown list')

            with t.assertRaises(ValueError) as caught:
                _ = t.up._checked

            t.assertEqual(str(caught.exception), 'an unknown list')

        with t.subTest('a value is refused before the list'):
            # The edit refuses a value when `empty` is read, not before.
            type(edit.return_value).empty = PropertyMock(
                side_effect=ValueError('a refused value')
            )

            with t.assertRaises(ValueError) as caught:
                _ = t.up._checked

            t.assertEqual(str(caught.exception), 'a refused value')

        with t.subTest('--with-subtasks is refused before a value'):
            t.up._with_subtasks = True

            with t.assertRaises(OpenTaskError) as still_open:
                _ = t.up._checked

            t.assertEqual(
                str(still_open.exception),
                "'a selector' names an open task: only a closed task reopens "
                'with its subtasks',
            )
            t.assertEqual(still_open.exception.field, 'with_subtasks')

    def test__id_field(t) -> None:
        with t.subTest('no field, on a task that has an id'):
            t.up._task_id = Mock(spec=['new'], new=False)
            ret = t.up._id_field
            t.assertEqual(ret, {})

        with t.subTest('the new id, on a task that has none'):
            t.up._task_id = Mock(
                spec=['new', 'value'], new=True, value='zz01ab'
            )

            ret = t.up._id_field

            t.assertEqual(ret, {'ID': 'zz01ab'})

    @patch(f'{SRC}.Ancestry', autospec=True)
    def test__ancestry(t, ancestry: MagicMock) -> None:
        child = child_node()
        t.task.ancestry = [t.parent, child]

        ret = t.up._ancestry

        ancestry.assert_called_once_with([t.parent, child])
        t.assertIs(ret, ancestry.return_value)

    @patch.object(Update, '_names_nothing', new_callable=PropertyMock)
    def test__no_change(t, names_nothing: PropertyMock) -> None:
        with t.subTest('no value named: what an update can name'):
            names_nothing.return_value = True

            ret = t.up._no_change

            t.assertEqual(
                ret,
                'nothing to update: name a field, a title, a description, '
                'a list or an attribute',
            )

        with t.subTest('a value named: the task holds it'):
            names_nothing.reset_mock()
            names_nothing.return_value = False

            ret = t.up._no_change

            t.assertEqual(
                ret,
                'nothing to update: the task already holds each given value',
            )

    def test_task_id(t) -> None:
        t.up._task_id = Mock(spec=['value'], value='zz01ab')
        ret = t.up.task_id
        t.assertEqual(ret, 'zz01ab')

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    def test__task_id(t, node: PropertyMock, task_id: MagicMock) -> None:
        node.return_value = sentinel.node

        # Two reads: a new id must name one task.
        ret = t.up._task_id
        again = t.up._task_id

        task_id.assert_called_once_with(t.task.source, sentinel.node)
        t.assertIs(ret, task_id.return_value)
        t.assertIs(again, ret)

    def test__names_nothing(t) -> None:
        nothing: dict[str, Any] = {
            'changed': {},
            'checked_title': None,
            'checked_description': None,
            'list_name': None,
        }

        with t.subTest('no value: names nothing'):
            t.up._supplied = Mock(spec=[*nothing], **nothing)
            ret = t.up._names_nothing
            t.assertIs(ret, True)

        # A clear, no description line and an empty list name are values too.
        cases: dict[str, dict[str, Any]] = {
            'a field': {'changed': {'DUE': None}},
            'a title': {'checked_title': 'A task'},
            'a description': {'checked_description': []},
            'a list': {'list_name': ''},
        }
        for name, value in cases.items():
            with t.subTest(f'{name} alone: names something'):
                supplied = {**nothing, **value}
                t.up._supplied = Mock(spec=[*nothing], **supplied)

                ret = t.up._names_nothing

                t.assertIs(ret, False)

    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, '_document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock, node: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']
        node.return_value = t.parent

        ret = t.up.entry

        t.assertEqual(ret, 'the line as written')

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(Update, '_ancestry', new_callable=PropertyMock)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, '_delta', new_callable=PropertyMock)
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
        t.up._attrs = {'a_key': 'a value'}
        t.up._day = sentinel.day

        ret = t.up.events

        # The event names the list the task leaves, not the one it joins.
        task_event.assert_called_once_with(
            'TaskUpdated',
            'pp02cd',
            t.parent,
            'a-list',
            delta=sentinel.delta,
            path='a path',
            attrs={'a_key': 'a value'},
            day=sentinel.day,
        )
        t.assertEqual(ret, [task_event.return_value.event])

    @patch.object(Update, '_list_change', new_callable=PropertyMock)
    @patch.object(Update, '_written', new_callable=PropertyMock)
    @patch.object(Update, '_edit', new_callable=PropertyMock)
    def test__delta(
        t, edit: PropertyMock, written: PropertyMock, list_change: PropertyMock
    ) -> None:
        edit.return_value = Mock(spec=['delta'])
        written.return_value = sentinel.written
        list_change.return_value = sentinel.list_change

        with t.subTest('the fields written and the change of the list'):
            ret = t.up._delta

            edit.return_value.delta.assert_called_once_with(
                sentinel.written, sentinel.list_change
            )
            t.assertIs(ret, edit.return_value.delta.return_value)

        with t.subTest('a refused field raises before the list is read'):
            for mock in (edit, written, list_change):
                mock.reset_mock()
            written.side_effect = ValueError('a refused field')
            list_change.side_effect = ValueError('an unknown list')

            with t.assertRaises(ValueError) as caught:
                _ = t.up._delta

            t.assertEqual(str(caught.exception), 'a refused field')

    @patch.object(Update, 'path', new_callable=PropertyMock)
    @patch.object(Update, '_moved', new_callable=PropertyMock)
    def test__list_change(t, moved: PropertyMock, path: PropertyMock) -> None:
        with t.subTest('no move: None'):
            moved.return_value = False
            ret = t.up._list_change
            t.assertIsNone(ret)

        with t.subTest('a move: the list left, the one joined'):
            moved.reset_mock()
            path.reset_mock()
            moved.return_value = True
            path.return_value = ANOTHER_PATH

            ret = t.up._list_change

            t.assertEqual(ret, ('a-list', 'another-list'))
