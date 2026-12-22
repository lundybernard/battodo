from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    SOURCE,
    TODAY,
    bare_node,
    child_node,
    named_task,
    parent_node,
)
from ..addition import (
    OPEN_HEADING,
    AddedLine,
    Addition,
    Event,
    SubtaskAddition,
)

SRC = 'battodo.mutate.addition'
# A document as an add writes it: the new line at index 1, one
# description line under it, then the line that follows the block.
BLOCK_LINES = [
    OPEN_HEADING,
    'the line as written',
    '      A line.',
    'the next line',
]


class AdditionTests(TestCase):
    """Unit tests for battodo.mutate.Addition."""

    def setUp(t) -> None:
        t.ad = Addition(
            SOURCE,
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

    @patch(f'{SRC}.NamedList', autospec=True)
    def test_path(t, named_list: MagicMock) -> None:
        # Two reads: discovery reads every list in the source.
        ret = t.ad.path
        named_list.assert_called_once_with(SOURCE, 'a-list')
        t.assertIs(ret, named_list.return_value.path)

        again = t.ad.path
        t.assertIs(again, ret)
        named_list.assert_called_once_with(SOURCE, 'a-list')

    @patch.object(Addition, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.ad.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.SuppliedTitle', autospec=True)
    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Addition, 'description_lines', new_callable=PropertyMock)
    @patch.object(Addition, 'index', new_callable=PropertyMock)
    @patch.object(Addition, 'written', new_callable=PropertyMock)
    def test_document(
        t,
        written: PropertyMock,
        index: PropertyMock,
        description_lines: PropertyMock,
        todo_document: MagicMock,
        supplied_title: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        index.return_value = 4
        description_lines.return_value = sentinel.description_lines
        supplied_title.return_value.checked = 'A checked title'
        doc = todo_document.return_value
        t.ad.parsed = MagicMock(spec=['text'])

        ret = t.ad.document

        # The bare line goes in last in Open, then its fields go on,
        # then its description lines go under it.
        supplied_title.assert_called_once_with('A new task')
        todo_document.assert_called_once_with(t.ad.parsed.text)
        t.assertEqual(
            doc.method_calls,
            [
                call.insert(4, '- [ ] A checked title'),
                call.set_fields(4, sentinel.written),
                call.insert_description(4, sentinel.description_lines),
            ],
        )
        t.assertIs(ret, doc)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    def test_parsed(t, todo_document: MagicMock) -> None:
        # Two reads: one read of the file answers every property.
        t.ad.path = MagicMock(spec=Path)

        ret = t.ad.parsed
        todo_document.assert_called_once_with(t.ad.path.read_text.return_value)
        t.assertIs(ret, todo_document.return_value)

        again = t.ad.parsed
        t.assertIs(again, ret)
        t.ad.path.read_text.assert_called_once_with()

    def test_index(t) -> None:
        t.ad.parsed = MagicMock(spec=['open_end'])
        t.ad.parsed.open_end = 9

        ret = t.ad.index

        t.assertEqual(ret, 9)

    @patch.object(Addition, 'index', new_callable=PropertyMock)
    @patch.object(Addition, 'document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock, index: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']
        index.return_value = 1

        ret = t.ad.entry

        t.assertEqual(ret, 'the line as written')

    @patch.object(Addition, 'description_lines', new_callable=PropertyMock)
    @patch.object(Addition, 'index', new_callable=PropertyMock)
    @patch.object(Addition, 'document', new_callable=PropertyMock)
    def test_block(
        t,
        document: PropertyMock,
        index: PropertyMock,
        description_lines: PropertyMock,
    ) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = BLOCK_LINES
        index.return_value = 1
        description_lines.return_value = ['A line.']

        ret = t.ad.block

        t.assertEqual(ret, 'the line as written\n      A line.')

    @patch(f'{SRC}.SuppliedDescription', autospec=True)
    def test_description_lines(t, supplied_description: MagicMock) -> None:
        with t.subTest('none, where no description is given'):
            ret = t.ad.description_lines
            supplied_description.assert_not_called()
            t.assertEqual(ret, [])

        with t.subTest('the lines of the description given, read'):
            t.ad.description = 'A description'

            ret = t.ad.description_lines

            supplied_description.assert_called_once_with('A description')
            t.assertIs(ret, supplied_description.return_value.lines)

    def test_entries(t) -> None:
        ret = t.ad.entries
        # An add logs no completed-log record.
        t.assertEqual(ret, [])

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

    @patch(f'{SRC}.AddedLine', autospec=True)
    @patch.object(Addition, 'written', new_callable=PropertyMock)
    @patch.object(Addition, 'block', new_callable=PropertyMock)
    @patch.object(Addition, 'entry', new_callable=PropertyMock)
    def test_events(
        t,
        entry: PropertyMock,
        block: PropertyMock,
        written: PropertyMock,
        added_line: MagicMock,
    ) -> None:
        entry.return_value = 'the line as written'
        block.return_value = 'the block as written'
        written.return_value = sentinel.written
        t.ad.task_id = 'zz01ab'
        t.ad.attrs = sentinel.attrs
        t.ad.path = LIST_PATH

        ret = t.ad.events

        # One TaskAdded, on the stream of the new task, which carries
        # the attributes and names the list.
        added_line.assert_called_once_with(
            'the block as written',
            sentinel.written,
            'a-list',
            sentinel.attrs,
        )
        t.assertEqual(
            ret,
            [
                Event(
                    'TaskAdded',
                    'task/zz01ab',
                    added_line.return_value.payload,
                ),
            ],
        )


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
        t.assertIs(ret, t.task.source)

    @patch(f'{SRC}.NamedList', autospec=True)
    def test_path(t, named_list: MagicMock) -> None:
        # Two reads: discovery reads every list in the source.
        ret = t.sa.path
        named_list.assert_called_once_with(SOURCE, 'a-list')
        t.assertIs(ret, named_list.return_value.path)

        again = t.sa.path
        t.assertIs(again, ret)
        named_list.assert_called_once_with(SOURCE, 'a-list')

    @patch.object(SubtaskAddition, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.sa.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.SuppliedTitle', autospec=True)
    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(
        SubtaskAddition,
        'description_lines',
        new_callable=PropertyMock,
    )
    @patch.object(SubtaskAddition, 'indent', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'index', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'stamped', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'written', new_callable=PropertyMock)
    def test_document(
        t,
        written: PropertyMock,
        stamped: PropertyMock,
        node: PropertyMock,
        index: PropertyMock,
        indent: PropertyMock,
        description_lines: PropertyMock,
        todo_document: MagicMock,
        supplied_title: MagicMock,
    ) -> None:
        written.return_value = sentinel.written
        stamped.return_value = False
        node.return_value = t.parent
        index.return_value = 4
        indent.return_value = '  '
        description_lines.return_value = sentinel.description_lines
        supplied_title.return_value.checked = 'A checked title'
        doc = todo_document.return_value
        t.sa.path = LIST_PATH
        t.sa.parent_id = 'pp02cd'

        with t.subTest('the subtask goes in at its index, its fields on it'):
            ret = t.sa.document

            supplied_title.assert_called_once_with('A new subtask')
            todo_document.assert_called_once_with(t.task.doc.text)
            t.assertEqual(
                doc.method_calls,
                [
                    call.insert(4, '  - [ ] A checked title'),
                    call.set_fields(4, sentinel.written),
                    call.insert_description(4, sentinel.description_lines),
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
            t.sa.path = ANOTHER_PATH

            with t.assertRaises(ValueError) as caught:
                _ = t.sa.document

            t.assertEqual(
                str(caught.exception),
                "'a selector' names a task in a-list.md, not another-list.md",
            )

        with t.subTest('the fields are checked before the parent'):
            node.reset_mock()
            written.side_effect = ValueError('a field')

            with t.assertRaisesRegex(ValueError, 'a field'):
                _ = t.sa.document

            node.assert_not_called()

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

    @patch.object(SubtaskAddition, 'index', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock, index: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']
        index.return_value = 1

        ret = t.sa.entry

        t.assertEqual(ret, 'the line as written')

    @patch.object(
        SubtaskAddition,
        'description_lines',
        new_callable=PropertyMock,
    )
    @patch.object(SubtaskAddition, 'index', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'document', new_callable=PropertyMock)
    def test_block(
        t,
        document: PropertyMock,
        index: PropertyMock,
        description_lines: PropertyMock,
    ) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = BLOCK_LINES
        index.return_value = 1
        description_lines.return_value = ['A line.']

        ret = t.sa.block

        t.assertEqual(ret, 'the line as written\n      A line.')

    @patch(f'{SRC}.SuppliedDescription', autospec=True)
    def test_description_lines(t, supplied_description: MagicMock) -> None:
        with t.subTest('none, where no description is given'):
            ret = t.sa.description_lines
            supplied_description.assert_not_called()
            t.assertEqual(ret, [])

        with t.subTest('the lines of the description given, read'):
            t.sa.description = 'A description'

            ret = t.sa.description_lines

            supplied_description.assert_called_once_with('A description')
            t.assertIs(ret, supplied_description.return_value.lines)

    def test_entries(t) -> None:
        ret = t.sa.entries
        # An add logs no completed-log record.
        t.assertEqual(ret, [])

    @patch(f'{SRC}.AddedLine', autospec=True)
    @patch.object(SubtaskAddition, 'stamp', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'stamped', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'written', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'block', new_callable=PropertyMock)
    @patch.object(SubtaskAddition, 'entry', new_callable=PropertyMock)
    def test_events(
        t,
        entry: PropertyMock,
        block: PropertyMock,
        written: PropertyMock,
        stamped: PropertyMock,
        stamp: PropertyMock,
        added_line: MagicMock,
    ) -> None:
        entry.return_value = 'the line as written'
        block.return_value = 'the block as written'
        written.return_value = sentinel.written
        stamped.return_value = False
        stamp.return_value = sentinel.stamp
        added_line.return_value.payload = {'delta': sentinel.delta}
        t.sa.task_id = 'cc03ef'
        t.sa.parent_id = '9o71lx'
        t.sa.attrs = sentinel.attrs
        t.sa.path = LIST_PATH

        with t.subTest('one TaskAdded, which names the parent'):
            ret = t.sa.events

            # The TaskAdded carries the attributes and names the list.
            added_line.assert_called_once_with(
                'the block as written',
                sentinel.written,
                'a-list',
                sentinel.attrs,
            )
            t.assertEqual(
                ret,
                [
                    Event(
                        'TaskAdded',
                        'task/cc03ef',
                        {'delta': sentinel.delta, 'parent': '9o71lx'},
                    ),
                ],
            )

        with t.subTest('the stamp of a parent with no id goes first'):
            stamped.return_value = True

            ret = t.sa.events

            t.assertEqual(len(ret), 2)
            t.assertIs(ret[0], sentinel.stamp)

    @patch(f'{SRC}.IdAssignment', autospec=True)
    @patch.object(SubtaskAddition, 'node', new_callable=PropertyMock)
    def test_stamp(t, node: PropertyMock, id_assignment: MagicMock) -> None:
        node.return_value = bare_node()
        t.sa.parent_id = 'pp02cd'
        t.sa.path = LIST_PATH

        ret = t.sa.stamp

        id_assignment.assert_called_once_with(
            node.return_value, 'pp02cd', 'a-list'
        )
        t.assertIs(ret, id_assignment.return_value.event)


class AddedLineTests(TestCase):
    """Unit tests for battodo.mutate.addition.AddedLine."""

    def setUp(t) -> None:
        t.al = AddedLine(
            'the line as written',
            {'P': '3', 'ID': 'zz01ab'},
            'a-list',
        )

    @patch.object(AddedLine, 'node', new_callable=PropertyMock)
    def test_payload(t, node: PropertyMock) -> None:
        node.return_value = MagicMock(spec=['listed_snapshot'])
        listed_snapshot = node.return_value.listed_snapshot
        listed_snapshot.return_value = sentinel.snapshot

        with t.subTest('each field against nothing, the line and its list'):
            ret = t.al.payload

            listed_snapshot.assert_called_once_with('a-list')
            t.assertEqual(
                ret,
                {
                    'delta': {'P': [None, '3'], 'ID': [None, 'zz01ab']},
                    'snapshot': sentinel.snapshot,
                },
            )

        with t.subTest('the attributes, where any are given'):
            t.al.attrs = {'cost': '45.00'}
            ret = t.al.payload
            t.assertEqual(ret['attrs'], {'cost': '45.00'})

    @patch(f'{SRC}.TodoDocument', autospec=True)
    def test_node(t, todo_document: MagicMock) -> None:
        todo_document.return_value.tasks = [sentinel.node]

        ret = t.al.node

        # The line alone in an open section, as the parser reads it.
        todo_document.assert_called_once_with(
            f'{OPEN_HEADING}\nthe line as written'
        )
        t.assertIs(ret, sentinel.node)
