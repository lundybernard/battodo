from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    LIST_PATH,
    OPEN_HEADING,
    bare_node,
    named_task,
    parent_node,
)
from ..annotation import Annotation

SRC = 'battodo.mutate.annotation'


class AnnotationTests(TestCase):
    """Unit tests for battodo.mutate.Annotation."""

    def setUp(t) -> None:
        t.parent = parent_node()
        t.task = named_task(t.parent)
        t.an = Annotation(t.task, {'note': 'a note'})

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.an.write()
        changeset.from_mutation.assert_called_once_with(t.an)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(Annotation, 'path', new_callable=PropertyMock)
    @patch.object(Annotation, 'text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.an.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            path.reset_mock()
            text.side_effect = ValueError('refused')

            with t.assertRaises(ValueError):
                _ = t.an.lists

            path.assert_not_called()

    def test_source(t) -> None:
        ret = t.an.source
        t.assertIs(ret, t.task.source)

    def test_path(t) -> None:
        ret = t.an.path
        t.assertIs(ret, t.task.path)

    @patch.object(Annotation, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.an.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Annotation, 'stamped', new_callable=PropertyMock)
    @patch.object(Annotation, 'refuse_empty', autospec=True)
    def test_document(
        t,
        refuse_empty: MagicMock,
        stamped: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        stamped.return_value = False
        doc = todo_document.return_value

        with t.subTest('a task with an id: the list as read'):
            ret = t.an.document

            refuse_empty.assert_called_once_with(t.an)
            todo_document.assert_called_once_with(t.task.doc.text)
            t.assertEqual(doc.method_calls, [])
            t.assertIs(ret, doc)

        with t.subTest('a task with no id is stamped'):
            stamped.return_value = True
            t.an.task_id = 'pp02cd'

            _ = t.an.document

            t.assertEqual(
                doc.method_calls, [call.set_field(1, 'ID', 'pp02cd')]
            )

        with t.subTest('an empty note is refused before the task is read'):
            todo_document.reset_mock()
            stamped.reset_mock()
            refuse_empty.side_effect = ValueError('nothing to note')

            with t.assertRaisesRegex(ValueError, 'nothing to note'):
                _ = t.an.document

            stamped.assert_not_called()
            todo_document.assert_not_called()

    def test_refuse_empty(t) -> None:
        with t.subTest('a note that carries an attribute'):
            # Nothing to refuse: the call returns.
            t.an.refuse_empty()

        with t.subTest('a note that carries nothing'):
            t.an.attrs = {}

            with t.assertRaises(ValueError) as caught:
                t.an.refuse_empty()

            t.assertEqual(
                str(caught.exception),
                'nothing to note: give a note or an attribute',
            )

    @patch.object(Annotation, 'node', new_callable=PropertyMock)
    def test_stamped(t, node: PropertyMock) -> None:
        with t.subTest('a task with an id is not stamped'):
            node.return_value = t.parent
            ret = t.an.stamped
            t.assertFalse(ret)

        with t.subTest('a task with no id is'):
            node.return_value = bare_node()
            ret = t.an.stamped
            t.assertTrue(ret)

        with t.subTest('a task whose id is empty is too'):
            node.return_value.fields = {'P': '2', 'ID': ''}
            ret = t.an.stamped
            t.assertTrue(ret)

    def test_node(t) -> None:
        ret = t.an.node
        t.assertIs(ret, t.parent)

    @patch(f'{SRC}.new_task_id', autospec=True)
    @patch.object(Annotation, 'node', new_callable=PropertyMock)
    def test_task_id(t, node: PropertyMock, new_task_id: MagicMock) -> None:
        with t.subTest('the id the task carries'):
            node.return_value = t.parent
            ret = t.an.task_id
            t.assertEqual(ret, '9o71lx')

        with t.subTest('a new one, drawn once, where it carries none'):
            # Two reads: an id drawn at random must name one task.
            t.an = Annotation(t.task, {'note': 'a note'})
            node.return_value = bare_node()

            ret = t.an.task_id
            t.assertIs(ret, new_task_id.return_value)

            again = t.an.task_id
            t.assertIs(again, ret)
            new_task_id.assert_called_once_with()

    @patch.object(Annotation, 'document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']

        ret = t.an.entry

        t.assertEqual(ret, 'the line as written')

    def test_entries(t) -> None:
        ret = t.an.entries
        # A note logs no completed-log record.
        t.assertEqual(ret, [])

    @patch.object(Annotation, '_note', new_callable=PropertyMock)
    @patch.object(Annotation, 'stamp', new_callable=PropertyMock)
    @patch.object(Annotation, 'stamped', new_callable=PropertyMock)
    def test_events(
        t,
        stamped: PropertyMock,
        stamp: PropertyMock,
        note: PropertyMock,
    ) -> None:
        stamped.return_value = False
        stamp.return_value = sentinel.stamp
        note.return_value = sentinel.note

        with t.subTest('the note alone, for a task with an id'):
            ret = t.an.events
            t.assertEqual(ret, [sentinel.note])

        with t.subTest('the stamp of a task with no id goes first'):
            stamped.return_value = True
            ret = t.an.events
            t.assertEqual(ret, [sentinel.stamp, sentinel.note])

    @patch(f'{SRC}.IdAssignment', autospec=True)
    def test_stamp(t, id_assignment: MagicMock) -> None:
        t.an.task_id = 'pp02cd'

        ret = t.an.stamp

        id_assignment.assert_called_once_with(t.parent, 'pp02cd', 'a-list')
        t.assertIs(ret, id_assignment.return_value.event)

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(Annotation, 'ancestry', new_callable=PropertyMock)
    def test__note(t, ancestry: PropertyMock, task_event: MagicMock) -> None:
        ancestry.return_value = MagicMock(spec=['nested_path'])
        ancestry.return_value.nested_path = 'a path'
        t.an.task_id = '9o71lx'

        ret = t.an._note

        # The state of the task and the attributes, and no delta.
        task_event.assert_called_once_with(
            'TaskAnnotated',
            '9o71lx',
            t.parent,
            'a-list',
            path='a path',
            attrs={'note': 'a note'},
        )
        t.assertIs(ret, task_event.return_value.event)

    @patch(f'{SRC}.Ancestry', autospec=True)
    def test_ancestry(t, ancestry: MagicMock) -> None:
        ret = t.an.ancestry
        ancestry.assert_called_once_with(t.task.ancestry)
        t.assertIs(ret, ancestry.return_value)
