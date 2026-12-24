from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    SOURCE,
    TODAY,
    a_source,
    bare_node,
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
    @patch.object(Addition, 'text', new_callable=PropertyMock)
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

    @patch.object(Addition, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.ad.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Addition, '_block', new_callable=PropertyMock)
    @patch.object(Addition, '_target', new_callable=PropertyMock)
    def test_document(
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

        ret = t.ad.document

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
    @patch.object(Addition, 'written', new_callable=PropertyMock)
    def test__block(t, written: PropertyMock, task_block: MagicMock) -> None:
        written.return_value = sentinel.written
        t.ad.description = 'A description'

        ret = t.ad._block

        task_block.assert_called_once_with(
            'A new task',
            sentinel.written,
            'A description',
        )
        t.assertIs(ret, task_block.return_value)

    @patch.object(Addition, 'document', new_callable=PropertyMock)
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

    @patch.object(Addition, 'supplied', new_callable=PropertyMock)
    def test_written(t, supplied: PropertyMock) -> None:
        supplied.return_value = MagicMock(spec=['ordered'])
        supplied.return_value.ordered = {'LOE': '5', 'TAGS': 'a-tag'}
        t.ad.task_id = 'zz01ab'

        ret = t.ad.written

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
    def test_supplied(t, supplied_fields: MagicMock) -> None:
        ret = t.ad.supplied

        # The fields, read against the add date.
        supplied_fields.assert_called_once_with(
            {'TAGS': 'a-tag', 'P': '3'},
            TODAY,
        )
        t.assertIs(ret, supplied_fields.return_value)

    @patch(f'{SRC}.new_task_id', autospec=True)
    def test_task_id(t, new_task_id: MagicMock) -> None:
        # Two reads: an id drawn at random must name one task.
        ret = t.ad.task_id
        t.assertIs(ret, new_task_id.return_value)

        again = t.ad.task_id
        t.assertIs(again, ret)
        new_task_id.assert_called_once_with()

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(Addition, '_block', new_callable=PropertyMock)
    @patch.object(Addition, 'path', LIST_PATH)
    def test_events(t, block: PropertyMock, task_event: MagicMock) -> None:
        block.return_value = Mock(
            spec=['node', 'delta'],
            node=sentinel.node,
            delta=sentinel.delta,
        )
        t.ad.task_id = 'zz01ab'
        t.ad.attrs = sentinel.attrs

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
    @patch.object(SubtaskAddition, 'text', new_callable=PropertyMock)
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

    def test_source(t) -> None:
        ret = t.sa.source
        t.assertIs(ret, SOURCE)

    def test_path(t) -> None:
        ret = t.sa.path
        t.task.source.named.assert_called_once_with('a-list')
        t.assertIs(ret, ANOTHER_PATH)

    @patch.object(SubtaskAddition, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.sa.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(SubtaskAddition, 'index', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'stamped', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, '_block', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'path', new_callable=PropertyMock)
    def test_document(
        t,
        path: PropertyMock,
        block: PropertyMock,
        stamped: PropertyMock,
        node: PropertyMock,
        index: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        block.return_value = Mock(
            spec=['lines'],
            lines=['the subtask line', 'a description line'],
        )
        stamped.return_value = False
        node.return_value = t.parent
        index.return_value = 4
        doc = todo_document.return_value
        path.return_value = LIST_PATH
        t.sa.parent_id = 'pp02cd'

        with t.subTest('the lines of the block go in from its index'):
            ret = t.sa.document

            todo_document.assert_called_once_with(t.task.doc.text)
            t.assertEqual(
                doc.method_calls,
                [
                    call.insert(4, 'the subtask line'),
                    call.insert(5, 'a description line'),
                ],
            )
            t.assertIs(ret, doc)

        with t.subTest('a parent with no id is stamped first'):
            doc.reset_mock()
            stamped.return_value = True

            _ = t.sa.document

            t.assertEqual(
                doc.method_calls[0],
                call.set_field(1, 'ID', 'pp02cd'),
            )

        with t.subTest('a parent in another list is refused'):
            path.return_value = ANOTHER_PATH

            with t.assertRaises(ValueError) as caught:
                _ = t.sa.document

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
                _ = t.sa.document

    @patch(f'{SRC}.TaskBlock', autospec=True)
    @patch.object(SubtaskAddition, 'indent', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'written', new_callable=PropertyMock)
    def test__block(
        t,
        written: PropertyMock,
        indent: PropertyMock,
        task_block: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        indent.return_value = '  '
        t.sa.description = 'A description'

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

    @patch.object(SubtaskAddition, 'supplied', new_callable=PropertyMock)
    def test_written(t, supplied: PropertyMock) -> None:
        fields = MagicMock(spec=['refuse_root_fields', 'ordered'])
        fields.ordered = {'LOE': '5', 'TAGS': 'a-tag'}
        supplied.return_value = fields
        t.sa.task_id = 'cc03ef'

        with t.subTest('the supplied fields as read, then the id'):
            ret = t.sa.written

            fields.refuse_root_fields.assert_called_once_with()
            t.assertEqual(ret, {'LOE': '5', 'TAGS': 'a-tag', 'ID': 'cc03ef'})

        with t.subTest('a field the top-level task owns is refused first'):
            refused = MagicMock(spec=['refuse_root_fields', 'ordered'])
            refused.refuse_root_fields.side_effect = ValueError('a P field')
            ordered = PropertyMock(side_effect=ValueError('a value'))
            type(refused).ordered = ordered
            supplied.return_value = refused

            with t.assertRaisesRegex(ValueError, 'a P field'):
                _ = t.sa.written

            ordered.assert_not_called()

    @patch(f'{SRC}.SuppliedFields', autospec=True)
    def test_supplied(t, supplied_fields: MagicMock) -> None:
        ret = t.sa.supplied
        # The fields, read against the day of the parent.
        supplied_fields.assert_called_once_with({'LOE': '2'}, TODAY)
        t.assertIs(ret, supplied_fields.return_value)

    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    def test_stamped(t, node: PropertyMock) -> None:
        with t.subTest('a parent with an id is not stamped'):
            node.return_value = t.parent
            ret = t.sa.stamped
            t.assertFalse(ret)

        with t.subTest('a parent with no id is'):
            node.return_value = bare_node()
            ret = t.sa.stamped
            t.assertTrue(ret)

        with t.subTest('a parent whose id is empty is too'):
            node.return_value.fields = {'P': '2', 'ID': ''}
            ret = t.sa.stamped
            t.assertTrue(ret)

    def test_node(t) -> None:
        ret = t.sa.node
        t.assertIs(ret, t.parent)

    @patch(f'{SRC}.new_task_id', autospec=True)
    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    def test_parent_id(
        t,
        node: PropertyMock,
        new_task_id: MagicMock,
    ) -> None:
        with t.subTest('the id the parent carries'):
            node.return_value = t.parent
            ret = t.sa.parent_id
            t.assertEqual(ret, '9o71lx')

        with t.subTest('a new one, drawn once, where it carries none'):
            # Two reads: an id drawn at random must name one task.
            t.sa = SubtaskAddition(t.task, 'a-list', 'X', {})
            node.return_value = bare_node()

            ret = t.sa.parent_id
            t.assertIs(ret, new_task_id.return_value)

            again = t.sa.parent_id
            t.assertIs(again, ret)
            new_task_id.assert_called_once_with()

    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    def test_index(t, node: PropertyMock) -> None:
        node.return_value = t.parent
        ret = t.sa.index
        # After the parent, its note and its child.
        t.assertEqual(ret, 4)

    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    def test_indent(t, node: PropertyMock) -> None:
        with t.subTest('one level under a top-level task'):
            node.return_value = t.parent
            ret = t.sa.indent
            t.assertEqual(ret, '  ')

        with t.subTest('one level under a subtask'):
            node.return_value = child_node()
            ret = t.sa.indent
            t.assertEqual(ret, '    ')

    @patch(f'{SRC}.new_task_id', autospec=True)
    def test_task_id(t, new_task_id: MagicMock) -> None:
        # Two reads: an id drawn at random must name one task.
        ret = t.sa.task_id
        t.assertIs(ret, new_task_id.return_value)

        again = t.sa.task_id
        t.assertIs(again, ret)
        new_task_id.assert_called_once_with()

    @patch.object(SubtaskAddition, 'document', new_callable=PropertyMock)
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
    @patch.object(SubtaskAddition, 'stamp', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'stamped', new_callable=PropertyMock)
    def test_events(
        t,
        stamped: PropertyMock,
        stamp: PropertyMock,
        added: PropertyMock,
    ) -> None:
        stamp.return_value = sentinel.stamp
        added.return_value = sentinel.added

        with t.subTest('a parent with an id: the TaskAdded alone'):
            stamped.return_value = False
            ret = t.sa.events
            t.assertEqual(ret, [sentinel.added])

        with t.subTest('the stamp of a parent with no id goes first'):
            stamped.reset_mock()
            stamp.reset_mock()
            added.reset_mock()
            stamped.return_value = True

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
        t.sa.task_id = 'cc03ef'
        t.sa.parent_id = '9o71lx'
        t.sa.attrs = sentinel.attrs

        ret = t.sa._added

        # It names the list and the parent, and carries the attributes.
        task_event.assert_called_once_with(
            'TaskAdded',
            'cc03ef',
            sentinel.node,
            'a-list',
            delta=sentinel.delta,
            attrs=sentinel.attrs,
            details={'parent': '9o71lx'},
        )
        t.assertIs(ret, task_event.return_value.event)

    @patch(f'{SRC}.IdAssignment', autospec=True)
    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'path', LIST_PATH)
    def test_stamp(t, node: PropertyMock, id_assignment: MagicMock) -> None:
        node.return_value = bare_node()
        t.sa.parent_id = 'pp02cd'

        ret = t.sa.stamp

        id_assignment.assert_called_once_with(
            node.return_value, 'pp02cd', 'a-list'
        )
        t.assertIs(ret, id_assignment.return_value.event)
