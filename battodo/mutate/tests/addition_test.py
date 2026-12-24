from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    SOURCE,
    TODAY,
    a_source,
    child_node,
    named_task,
    parent_node,
)
from ..addition import Addition, SubtaskAddition

SRC = 'battodo.mutate.addition'


class AdditionTests(TestCase):
    """Unit tests for battodo.mutate.Addition."""

    def setUp(t) -> None:
        t.source = a_source()
        t.ad = Addition(
            t.source,
            'a-list',
            'A new task',
            {'TAGS': 'a-tag', 'P': '3'},
            TODAY,
        )

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.ad.write()
        changeset.from_mutation.assert_called_once_with(t.ad)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(Addition, 'path', new_callable=PropertyMock)
    @patch.object(Addition, '_text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.ad.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            path.reset_mock()
            text.side_effect = ValueError('refused')

            with t.assertRaises(ValueError):
                _ = t.ad.lists

            path.assert_not_called()

    @patch.object(Addition, '_target', new_callable=PropertyMock)
    def test_lists_read(t, target: PropertyMock) -> None:
        target.return_value = Mock(
            spec=['path', 'text'], path=LIST_PATH, text='the list as read'
        )

        ret = t.ad.lists_read

        t.assertEqual(ret, {LIST_PATH: 'the list as read'})

    def test_source(t) -> None:
        ret = t.ad.source
        t.assertIs(ret, SOURCE)

    @patch.object(Addition, '_target', new_callable=PropertyMock)
    def test_path(t, target: PropertyMock) -> None:
        target.return_value = Mock(spec=['path'], path=LIST_PATH)
        ret = t.ad.path
        t.assertIs(ret, LIST_PATH)

    def test__target(t) -> None:
        ret = t.ad._target
        t.source.named.assert_called_once_with('a-list')
        t.assertIs(ret, t.source.named.return_value)

    @patch.object(Addition, '_document', new_callable=PropertyMock)
    def test__text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.ad._text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Addition, '_block', new_callable=PropertyMock)
    @patch.object(Addition, '_target', new_callable=PropertyMock)
    def test__document(
        t,
        target: PropertyMock,
        block: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        target.return_value = Mock(spec=['text'], text='the list as read')
        block.return_value = Mock(
            spec=['lines'],
            lines=['the task line', 'a description line'],
        )
        doc = todo_document.return_value

        ret = t.ad._document

        # Each line of the block goes in last in Open, in order.
        todo_document.assert_called_once_with('the list as read')
        t.assertEqual(
            doc.method_calls,
            [
                call.append_open('the task line'),
                call.append_open('a description line'),
            ],
        )
        t.assertIs(ret, doc)

    @patch(f'{SRC}.TaskBlock', autospec=True)
    @patch.object(Addition, '_written', new_callable=PropertyMock)
    def test__block(t, written: PropertyMock, task_block: MagicMock) -> None:
        written.return_value = sentinel.written
        t.ad._description = 'A description'

        ret = t.ad._block

        task_block.assert_called_once_with(
            'A new task',
            sentinel.written,
            'A description',
        )
        t.assertIs(ret, task_block.return_value)

    @patch.object(Addition, '_document', new_callable=PropertyMock)
    @patch.object(Addition, '_block', new_callable=PropertyMock)
    def test_entry(t, block: PropertyMock, document: PropertyMock) -> None:
        block.return_value = Mock(spec=['entry'], entry='the task line')

        with t.subTest('the task line of the block'):
            ret = t.ad.entry
            t.assertEqual(ret, 'the task line')

        with t.subTest('a refused document: it is not read'):
            document.reset_mock()
            document.side_effect = ValueError('refused')

            ret = t.ad.entry

            t.assertEqual(ret, 'the task line')

    @patch.object(Addition, '_supplied', new_callable=PropertyMock)
    def test__written(t, supplied: PropertyMock) -> None:
        supplied.return_value = MagicMock(spec=['ordered'])
        supplied.return_value.ordered = {'LOE': '5', 'TAGS': 'a-tag'}
        t.ad._new_id = 'zz01ab'

        ret = t.ad._written

        # The supplied fields as read, then the add date and the id.
        t.assertEqual(
            ret,
            {
                'LOE': '5',
                'TAGS': 'a-tag',
                'ADDED': '2026-08-08',
                'ID': 'zz01ab',
            },
        )

    @patch(f'{SRC}.SuppliedFields', autospec=True)
    def test__supplied(t, supplied_fields: MagicMock) -> None:
        ret = t.ad._supplied

        # The fields, read against the add date.
        supplied_fields.assert_called_once_with(
            {'TAGS': 'a-tag', 'P': '3'},
            TODAY,
        )
        t.assertIs(ret, supplied_fields.return_value)

    def test__new_id(t) -> None:
        # Two reads: an id drawn at random must name one task.
        ret = t.ad._new_id
        t.assertIs(ret, t.source.draw_task_id.return_value)

        again = t.ad._new_id
        t.assertIs(again, ret)
        t.source.draw_task_id.assert_called_once_with()

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(Addition, '_block', new_callable=PropertyMock)
    @patch.object(Addition, 'path', LIST_PATH)
    def test_events(t, block: PropertyMock, task_event: MagicMock) -> None:
        block.return_value = Mock(
            spec=['node', 'delta'],
            node=sentinel.node,
            delta=sentinel.delta,
        )
        t.ad._new_id = 'zz01ab'
        t.ad._attrs = sentinel.attrs

        ret = t.ad.events

        # One TaskAdded, on the stream of the new task, which carries
        # the attributes and names the list.
        task_event.assert_called_once_with(
            'TaskAdded',
            'zz01ab',
            sentinel.node,
            'a-list',
            delta=sentinel.delta,
            attrs=sentinel.attrs,
        )
        t.assertEqual(ret, [task_event.return_value.event])


class SubtaskAdditionTests(TestCase):
    """Unit tests for battodo.mutate.SubtaskAddition."""

    def setUp(t) -> None:
        t.parent = parent_node()
        t.task = named_task(t.parent)
        t.sa = SubtaskAddition(t.task, 'a-list', 'A new subtask', {'LOE': '2'})

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.sa.write()
        changeset.from_mutation.assert_called_once_with(t.sa)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(SubtaskAddition, 'path', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.sa.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            path.reset_mock()
            text.side_effect = ValueError('refused')

            with t.assertRaises(ValueError):
                _ = t.sa.lists

            path.assert_not_called()

    def test_lists_read(t) -> None:
        ret = t.sa.lists_read
        t.assertEqual(ret, {ANOTHER_PATH: 'the list as read'})

    def test_source(t) -> None:
        ret = t.sa.source
        t.assertIs(ret, SOURCE)

    def test_path(t) -> None:
        ret = t.sa.path
        t.task.source.named.assert_called_once_with('a-list')
        t.assertIs(ret, ANOTHER_PATH)

    @patch.object(SubtaskAddition, '_document', new_callable=PropertyMock)
    def test__text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.sa._text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(SubtaskAddition, '_index', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_parent_node', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_block', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'path', new_callable=PropertyMock)
    def test__document(
        t,
        path: PropertyMock,
        block: PropertyMock,
        parent_node: PropertyMock,
        index: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        block.return_value = Mock(
            spec=['lines'],
            lines=['the subtask line', 'a description line'],
        )
        parent_node.return_value = t.parent
        index.return_value = 4
        doc = todo_document.return_value
        path.return_value = LIST_PATH
        t.sa._parent_id = Mock(spec=['stamp'])
        steps = Mock(spec=['doc', 'parent_id'])
        steps.attach_mock(doc, 'doc')
        steps.attach_mock(t.sa._parent_id, 'parent_id')

        with t.subTest('the stamp of the parent, then the block at its index'):
            ret = t.sa._document

            todo_document.assert_called_once_with(t.task.doc.text)
            t.assertEqual(
                steps.mock_calls,
                [
                    call.parent_id.stamp(doc),
                    call.doc.insert(4, 'the subtask line'),
                    call.doc.insert(5, 'a description line'),
                ],
            )
            t.assertIs(ret, doc)

        with t.subTest('a parent in another list is refused'):
            path.return_value = ANOTHER_PATH

            with t.assertRaises(ValueError) as caught:
                _ = t.sa._document

            t.assertEqual(
                str(caught.exception),
                "'a selector' names a task in a-list.md, not another-list.md",
            )

        with t.subTest('the block is read before the list of the parent'):
            block.reset_mock()
            path.return_value = ANOTHER_PATH
            block.side_effect = ValueError('a field')

            # The parent is in another list, and its refusal waits.
            with t.assertRaisesRegex(ValueError, 'a field'):
                _ = t.sa._document

    @patch(f'{SRC}.TaskBlock', autospec=True)
    @patch.object(SubtaskAddition, '_indent', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_written', new_callable=PropertyMock)
    def test__block(
        t,
        written: PropertyMock,
        indent: PropertyMock,
        task_block: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        indent.return_value = '  '
        t.sa._description = 'A description'

        with t.subTest('the subtask, at its indent'):
            ret = t.sa._block

            task_block.assert_called_once_with(
                'A new subtask',
                sentinel.written,
                'A description',
                '  ',
            )
            t.assertIs(ret, task_block.return_value)

        with t.subTest('the fields are read before the parent'):
            indent.reset_mock()
            written.side_effect = ValueError('a field')

            with t.assertRaisesRegex(ValueError, 'a field'):
                _ = t.sa._block

            indent.assert_not_called()

    @patch.object(SubtaskAddition, '_supplied', new_callable=PropertyMock)
    def test__written(t, supplied: PropertyMock) -> None:
        fields = MagicMock(spec=['refuse_root_fields', 'ordered'])
        fields.ordered = {'LOE': '5', 'TAGS': 'a-tag'}
        supplied.return_value = fields
        t.sa._new_id = 'cc03ef'

        with t.subTest('the supplied fields as read, then the id'):
            ret = t.sa._written

            fields.refuse_root_fields.assert_called_once_with()
            t.assertEqual(ret, {'LOE': '5', 'TAGS': 'a-tag', 'ID': 'cc03ef'})

        with t.subTest('a field the top-level task owns is refused first'):
            refused = MagicMock(spec=['refuse_root_fields', 'ordered'])
            refused.refuse_root_fields.side_effect = ValueError('a P field')
            ordered = PropertyMock(side_effect=ValueError('a value'))
            type(refused).ordered = ordered
            supplied.return_value = refused

            with t.assertRaisesRegex(ValueError, 'a P field'):
                _ = t.sa._written

            ordered.assert_not_called()

    @patch(f'{SRC}.SuppliedFields', autospec=True)
    def test__supplied(t, supplied_fields: MagicMock) -> None:
        ret = t.sa._supplied
        # The fields, read against the day of the parent.
        supplied_fields.assert_called_once_with({'LOE': '2'}, TODAY)
        t.assertIs(ret, supplied_fields.return_value)

    def test__parent_node(t) -> None:
        ret = t.sa._parent_node
        t.assertIs(ret, t.parent)

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(SubtaskAddition, '_parent_node', new_callable=PropertyMock)
    def test__parent_id(
        t,
        parent_node: PropertyMock,
        task_id: MagicMock,
    ) -> None:
        parent_node.return_value = sentinel.node

        # Two reads: a new id must name one task.
        ret = t.sa._parent_id
        again = t.sa._parent_id

        task_id.assert_called_once_with(t.task.source, sentinel.node)
        t.assertIs(ret, task_id.return_value)
        t.assertIs(again, ret)

    @patch.object(SubtaskAddition, '_parent_node', new_callable=PropertyMock)
    def test__index(t, parent_node: PropertyMock) -> None:
        parent_node.return_value = t.parent
        ret = t.sa._index
        # After the parent, its note and its child.
        t.assertEqual(ret, 4)

    @patch.object(SubtaskAddition, '_parent_node', new_callable=PropertyMock)
    def test__indent(t, parent_node: PropertyMock) -> None:
        with t.subTest('one level under a top-level task'):
            parent_node.return_value = t.parent
            ret = t.sa._indent
            t.assertEqual(ret, '  ')

        with t.subTest('one level under a subtask'):
            parent_node.return_value = child_node()
            ret = t.sa._indent
            t.assertEqual(ret, '    ')

    def test__new_id(t) -> None:
        # Two reads: an id drawn at random must name one task.
        ret = t.sa._new_id
        t.assertIs(ret, t.task.source.draw_task_id.return_value)

        again = t.sa._new_id
        t.assertIs(again, ret)
        t.task.source.draw_task_id.assert_called_once_with()

    @patch.object(SubtaskAddition, '_document', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_block', new_callable=PropertyMock)
    def test_entry(t, block: PropertyMock, document: PropertyMock) -> None:
        block.return_value = Mock(spec=['entry'], entry='the subtask line')

        with t.subTest('the subtask line of the block'):
            ret = t.sa.entry
            t.assertEqual(ret, 'the subtask line')

        with t.subTest('a refused document: it is not read'):
            document.reset_mock()
            document.side_effect = ValueError('refused')

            ret = t.sa.entry

            t.assertEqual(ret, 'the subtask line')

    @patch.object(SubtaskAddition, '_added', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_stamp', new_callable=PropertyMock)
    def test_events(t, stamp: PropertyMock, added: PropertyMock) -> None:
        stamp.return_value = sentinel.stamp
        added.return_value = sentinel.added

        with t.subTest('a parent with an id: the TaskAdded alone'):
            t.sa._parent_id = Mock(spec=['new'], new=False)
            ret = t.sa.events
            t.assertEqual(ret, [sentinel.added])

        with t.subTest('the stamp of a parent with no id goes first'):
            stamp.reset_mock()
            added.reset_mock()
            t.sa._parent_id = Mock(spec=['new'], new=True)

            ret = t.sa.events

            t.assertEqual(ret, [sentinel.stamp, sentinel.added])

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(SubtaskAddition, '_block', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'path', LIST_PATH)
    def test__added(t, block: PropertyMock, task_event: MagicMock) -> None:
        block.return_value = Mock(
            spec=['node', 'delta'],
            node=sentinel.node,
            delta=sentinel.delta,
        )
        t.sa._new_id = 'cc03ef'
        t.sa._parent_id = Mock(spec=['value'], value='pp02cd')
        t.sa._attrs = sentinel.attrs

        ret = t.sa._added

        # It names the list and the parent, and carries the attributes.
        task_event.assert_called_once_with(
            'TaskAdded',
            'cc03ef',
            sentinel.node,
            'a-list',
            delta=sentinel.delta,
            attrs=sentinel.attrs,
            details={'parent': 'pp02cd'},
        )
        t.assertIs(ret, task_event.return_value.event)

    @patch.object(SubtaskAddition, 'path', LIST_PATH)
    def test__stamp(t) -> None:
        t.sa._parent_id = Mock(spec=['assignment'])

        ret = t.sa._stamp

        t.sa._parent_id.assignment.assert_called_once_with('a-list')
        t.assertIs(ret, t.sa._parent_id.assignment.return_value)
