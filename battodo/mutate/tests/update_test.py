from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    OPEN_HEADING,
    SOURCE,
    TODAY,
    bare_node,
    child_node,
    grandchild_node,
    named_task,
    parent_node,
)
from ..update import Event, TaskNode, Update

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
    def test_lists(
        t,
        text: PropertyMock,
        moved: PropertyMock,
        joined: PropertyMock,
    ) -> None:
        text.return_value = sentinel.text
        joined.return_value = MagicMock(spec=['text'], text=sentinel.joined)
        t.up.path = ANOTHER_PATH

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
        t.assertIs(ret, t.task.source)

    @patch(f'{SRC}.NamedList', autospec=True)
    def test_path(t, named_list: MagicMock) -> None:
        with t.subTest('the list that holds the task'):
            ret = t.up.path
            named_list.assert_not_called()
            t.assertIs(ret, t.task.path)

        with t.subTest('the list the update names'):
            t.up = Update(t.task, {}, list_name='another-list')

            ret = t.up.path

            named_list.assert_called_once_with(SOURCE, 'another-list')
            t.assertIs(ret, named_list.return_value.path)

    def test_moved(t) -> None:
        with t.subTest('a task that stays in its list'):
            t.up.path = LIST_PATH
            ret = t.up.moved
            t.assertFalse(ret)

        with t.subTest('a task bound for another list'):
            t.up.path = ANOTHER_PATH
            ret = t.up.moved
            t.assertTrue(ret)

    @patch.object(Update, 'rewritten', new_callable=PropertyMock)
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
    @patch.object(Update, 'new_description', new_callable=PropertyMock)
    @patch.object(Update, 'new_title', new_callable=PropertyMock)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'written', new_callable=PropertyMock)
    def test_document(
        t,
        written: PropertyMock,
        node: PropertyMock,
        new_title: PropertyMock,
        new_description: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        node.return_value = t.parent
        new_title.return_value = 'A checked title'
        new_description.return_value = None
        doc = todo_document.return_value

        with t.subTest('the fields, then the new title, on the task line'):
            ret = t.up.document

            todo_document.assert_called_once_with(t.task.doc.text)
            t.assertEqual(
                doc.method_calls,
                [
                    call.set_fields(1, sentinel.written),
                    call.set_title(1, 'A checked title'),
                ],
            )
            t.assertIs(ret, doc)

        with t.subTest('a title left off is not written'):
            doc.reset_mock()
            new_title.return_value = None

            _ = t.up.document

            t.assertEqual(
                doc.method_calls,
                [call.set_fields(1, sentinel.written)],
            )

        with t.subTest('a description replaces the description lines'):
            doc.reset_mock()
            new_description.return_value = sentinel.lines

            _ = t.up.document

            t.assertEqual(
                doc.method_calls,
                [
                    call.set_fields(1, sentinel.written),
                    call.set_description(t.parent, sentinel.lines),
                ],
            )

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'document', new_callable=PropertyMock)
    def test_rewritten(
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

        ret = t.up.rewritten

        # The task that keeps the line of the task the update names.
        todo_document.assert_called_once_with(sentinel.text)
        t.assertIs(ret, rewritten)

    @patch.object(Update, 'rewritten', new_callable=PropertyMock)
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
    @patch.object(Update, 'block', new_callable=PropertyMock)
    def test_joined(t, block: PropertyMock, todo_document: MagicMock) -> None:
        block.return_value = ['the task line', 'its child line']
        path = MagicMock(spec=Path)
        path.read_text.return_value = 'the other list as read'
        t.up.path = path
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

    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'checked', new_callable=PropertyMock)
    def test_written(t, checked: PropertyMock, node: PropertyMock) -> None:
        checked.return_value = {'P': '5'}
        t.up.task_id = 'zz01ab'

        with t.subTest('the named fields, on a task that has an id'):
            node.return_value = t.parent
            ret = t.up.written
            t.assertEqual(ret, {'P': '5'})

        with t.subTest('and an id, on a task that has none'):
            node.return_value = bare_node()
            ret = t.up.written
            t.assertEqual(ret, {'P': '5', 'ID': 'zz01ab'})

    @patch.object(Update, 'edit', new_callable=PropertyMock)
    def test_node(t, edit: PropertyMock) -> None:
        edit.return_value = MagicMock(spec=['refuse_root_fields'])
        refuse_root_fields = edit.return_value.refuse_root_fields

        with t.subTest('the task the selector names'):
            ret = t.up.node

            refuse_root_fields.assert_not_called()
            t.assertIs(ret, t.parent)

        with t.subTest('a subtask takes no field the top-level task owns'):
            t.task.ancestry = [t.parent, child_node()]
            t.task.node = t.task.ancestry[-1]

            ret = t.up.node

            refuse_root_fields.assert_called_once_with()
            t.assertIs(ret, t.task.node)

        with t.subTest('a subtask moves with its top-level task alone'):
            t.up.list_name = 'another-list'

            with t.assertRaises(ValueError) as caught:
                _ = t.up.node

            t.assertEqual(
                str(caught.exception),
                "'A subtask of it' is a subtask: --list moves a top-level "
                'task, and its subtasks with it',
            )

    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'edit', new_callable=PropertyMock)
    def test_new_title(t, edit: PropertyMock, node: PropertyMock) -> None:
        edit.return_value = MagicMock(spec=['checked_title', 'new_title'])
        edited = edit.return_value
        node.return_value = t.parent

        with t.subTest('the title that changes the task'):
            edited.checked_title = 'A new title'

            ret = t.up.new_title

            edited.new_title.assert_called_once_with(node.return_value)
            t.assertIs(ret, edited.new_title.return_value)

        with t.subTest('none, where none is named: the task is not read'):
            edited.new_title.reset_mock()
            node.reset_mock()
            edited.checked_title = None

            ret = t.up.new_title

            edited.new_title.assert_not_called()
            node.assert_not_called()
            t.assertIsNone(ret)

    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'edit', new_callable=PropertyMock)
    def test_new_description(
        t,
        edit: PropertyMock,
        node: PropertyMock,
    ) -> None:
        edit.return_value = MagicMock(
            spec=['checked_description', 'new_description']
        )
        edited = edit.return_value
        node.return_value = t.parent

        with t.subTest('the description lines that change the task'):
            edited.checked_description = ['A line.']

            ret = t.up.new_description

            edited.new_description.assert_called_once_with(node.return_value)
            t.assertIs(ret, edited.new_description.return_value)

        with t.subTest('none, where none is named: the task is not read'):
            edited.new_description.reset_mock()
            node.reset_mock()
            edited.checked_description = None

            ret = t.up.new_description

            edited.new_description.assert_not_called()
            node.assert_not_called()
            t.assertIsNone(ret)

    @patch.object(Update, 'new_description', new_callable=PropertyMock)
    @patch.object(Update, 'new_title', new_callable=PropertyMock)
    @patch.object(Update, 'changes', new_callable=PropertyMock)
    @patch.object(Update, 'moved', new_callable=PropertyMock)
    def test_checked(
        t,
        moved: PropertyMock,
        changes: PropertyMock,
        new_title: PropertyMock,
        new_description: PropertyMock,
    ) -> None:
        # Each case: the changes, the new title, the new description, a
        # list named, and whether it moves the task.
        cases = {
            'the named fields that change the task': (
                {'P': '5'},
                None,
                None,
                None,
                False,
            ),
            'a title alone names no field': ({}, 'A title', None, None, False),
            'nor does a description alone': (
                {},
                None,
                ['A line.'],
                None,
                False,
            ),
            'nor does a move alone': ({}, None, None, 'another-list', True),
        }
        for name, (fields, title, lines, list_name, moves) in cases.items():
            with t.subTest(name):
                changes.return_value = fields
                new_title.return_value = title
                new_description.return_value = lines
                t.up = Update(t.task, {}, list_name=list_name)
                moved.return_value = moves

                ret = t.up.checked

                t.assertEqual(ret, fields)

        refused = {
            'no change, and no list': None,
            'the list the task is in, and no change': 'a-list',
        }
        for name, list_name in refused.items():
            with t.subTest(name):
                changes.return_value = {}
                new_title.return_value = None
                new_description.return_value = None
                t.up = Update(t.task, {}, list_name=list_name)
                moved.return_value = False

                with t.assertRaises(ValueError) as caught:
                    _ = t.up.checked

                t.assertEqual(
                    str(caught.exception),
                    'nothing to update: name a field, a title, a description '
                    'or a list',
                )

        with t.subTest('an open task takes no --with-subtasks, first'):
            changes.reset_mock()
            t.up = Update(t.task, {'P': '5'}, with_subtasks=True)

            with t.assertRaises(ValueError) as caught:
                _ = t.up.checked

            t.assertEqual(
                str(caught.exception),
                "'a selector' names an open task: --with-subtasks reopens "
                'a closed task and its subtasks',
            )
            changes.assert_not_called()

    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'edit', new_callable=PropertyMock)
    def test_changes(t, edit: PropertyMock, node: PropertyMock) -> None:
        edit.return_value = MagicMock(spec=['changed', 'changes'])
        edited = edit.return_value
        node.return_value = t.parent

        with t.subTest('the named fields that change the task'):
            edited.changed = {'P': '5'}

            ret = t.up.changes

            edited.changes.assert_called_once_with(node.return_value)
            t.assertIs(ret, edited.changes.return_value)

        with t.subTest('none, where no field is named: the task is not read'):
            edited.changes.reset_mock()
            node.reset_mock()
            edited.changed = {}

            ret = t.up.changes

            edited.changes.assert_not_called()
            node.assert_not_called()
            t.assertEqual(ret, {})

    @patch(f'{SRC}.SuppliedEdit', autospec=True)
    def test_edit(t, supplied_edit: MagicMock) -> None:
        ret = t.up.edit
        # The named values, read against the day of the task.
        supplied_edit.assert_called_once_with(
            {'P': '5'}, 'A new title', None, TODAY
        )
        t.assertIs(ret, supplied_edit.return_value)

    @patch(f'{SRC}.new_task_id', autospec=True)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    def test_task_id(t, node: PropertyMock, new_task_id: MagicMock) -> None:
        with t.subTest('the id the task carries'):
            node.return_value = t.parent
            ret = t.up.task_id
            t.assertEqual(ret, '9o71lx')

        with t.subTest('a new one, drawn once, where it carries none'):
            # Two reads: an id drawn at random must name one task.
            t.up = Update(t.task, {'P': '5'})
            node.return_value = bare_node()

            ret = t.up.task_id
            t.assertIs(ret, new_task_id.return_value)

            again = t.up.task_id
            t.assertIs(again, ret)
            new_task_id.assert_called_once_with()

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

    def test_entries(t) -> None:
        ret = t.up.entries
        # An update logs no completed-log record.
        t.assertEqual(ret, [])

    @patch.object(Update, 'payload', new_callable=PropertyMock)
    def test_events(t, payload: PropertyMock) -> None:
        payload.return_value = sentinel.payload
        t.up.task_id = '9o71lx'

        ret = t.up.events

        t.assertEqual(
            ret,
            [Event('TaskUpdated', 'task/9o71lx', sentinel.payload)],
        )

    @patch.object(TaskNode, 'listed_snapshot', autospec=True)
    @patch.object(Update, 'ancestry', new_callable=PropertyMock)
    @patch.object(Update, 'nested', new_callable=PropertyMock)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'delta', new_callable=PropertyMock)
    def test_payload(
        t,
        delta: PropertyMock,
        node: PropertyMock,
        nested: PropertyMock,
        ancestry: PropertyMock,
        snapshot: MagicMock,
    ) -> None:
        delta.return_value = sentinel.delta
        node.return_value = t.parent
        nested.return_value = False
        ancestry.return_value = MagicMock(spec=['path'])
        ancestry.return_value.path = 'a path'
        snapshot.return_value = sentinel.snapshot

        with t.subTest('the delta, and the state it changed from'):
            ret = t.up.payload

            snapshot.assert_called_once_with(t.parent, 'a-list')
            t.assertEqual(
                ret,
                {'delta': sentinel.delta, 'snapshot': sentinel.snapshot},
            )

        with t.subTest('a subtask records where it sits'):
            nested.return_value = True
            ret = t.up.payload
            t.assertEqual(ret['ancestry'], 'a path')

        with t.subTest('the attributes, where any are given'):
            nested.return_value = False
            t.up.attrs = {'cost': '45.00'}

            ret = t.up.payload

            t.assertEqual(
                ret,
                {
                    'delta': sentinel.delta,
                    'snapshot': sentinel.snapshot,
                    'attrs': {'cost': '45.00'},
                },
            )

    @patch.object(Update, 'moved', new_callable=PropertyMock)
    @patch.object(Update, 'edit', new_callable=PropertyMock)
    @patch.object(Update, 'node', new_callable=PropertyMock)
    @patch.object(Update, 'written', new_callable=PropertyMock)
    def test_delta(
        t,
        written: PropertyMock,
        node: PropertyMock,
        edit: PropertyMock,
        moved: PropertyMock,
    ) -> None:
        written.return_value = sentinel.written
        node.return_value = t.parent
        edit.return_value = MagicMock(spec=['delta'])
        edit_delta = edit.return_value.delta
        moved.return_value = False

        with t.subTest('the fields written, the title and the description'):
            edit_delta.return_value = {'P': ['4', '5']}

            ret = t.up.delta

            edit_delta.assert_called_once_with(t.parent, sentinel.written)
            t.assertEqual(ret, {'P': ['4', '5']})

        with t.subTest('a move, from the list it leaves to the one it joins'):
            edit_delta.return_value = {}
            moved.return_value = True
            t.up.path = ANOTHER_PATH

            ret = t.up.delta

            t.assertEqual(ret, {'list': ['a-list', 'another-list']})

    @patch(f'{SRC}.Ancestry', autospec=True)
    def test_ancestry(t, ancestry: MagicMock) -> None:
        ret = t.up.ancestry
        ancestry.assert_called_once_with(t.task.ancestry)
        t.assertIs(ret, ancestry.return_value)
