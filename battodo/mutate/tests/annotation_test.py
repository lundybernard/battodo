from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, patch, sentinel

from ...tests.samples import (
    LIST_PATH,
    OPEN_HEADING,
    child_node,
    named_task,
    parent_node,
)
from ..annotation import Annotation, RefusalError

SRC = 'battodo.mutate.annotation'


class AnnotationTests(TestCase):
    """Unit tests for battodo.mutate.Annotation."""

    def setUp(t) -> None:
        t.parent = parent_node()
        t.task = named_task(t.parent)
        t.an = Annotation(t.task, {'note': 'a note'})

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.assertEqual(t.an.warnings, ())

        t.an.write(sentinel.author)

        changeset.from_mutation.assert_called_once_with(t.an)
        write = changeset.from_mutation.return_value.write
        write.assert_called_once_with(sentinel.author)
        t.assertIs(t.an.warnings, write.return_value)

    @patch.object(Annotation, 'path', new_callable=PropertyMock)
    @patch.object(Annotation, '_text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.an.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            text.reset_mock()
            path.reset_mock()
            text.side_effect = ValueError('a refused text')

            with t.assertRaises(ValueError) as caught:
                _ = t.an.lists

            t.assertEqual(str(caught.exception), 'a refused text')
            path.assert_not_called()

    def test_lists_read(t) -> None:
        t.task.doc.text = sentinel.text
        ret = t.an.lists_read
        t.assertEqual(ret, {LIST_PATH: sentinel.text})

    def test_source(t) -> None:
        ret = t.an.source
        t.assertIs(ret, t.task.source.path)

    def test_path(t) -> None:
        ret = t.an.path
        t.assertIs(ret, t.task.path)

    @patch.object(Annotation, '_document', new_callable=PropertyMock)
    def test__text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.an._text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Annotation, '_task_id', new_callable=PropertyMock)
    @patch.object(Annotation, '_refuse_empty', autospec=True)
    def test__document(
        t,
        refuse_empty: MagicMock,
        task_id: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        task_id.return_value = Mock(spec=['stamp'])
        doc = todo_document.return_value

        with t.subTest('the list as read, stamped with the id of the task'):
            ret = t.an._document

            refuse_empty.assert_called_once_with(t.an)
            todo_document.assert_called_once_with(t.task.doc.text)
            task_id.return_value.stamp.assert_called_once_with(doc)
            t.assertIs(ret, doc)

        with t.subTest('an empty note is refused before the task is read'):
            refuse_empty.reset_mock()
            todo_document.reset_mock()
            task_id.reset_mock()
            refuse_empty.side_effect = ValueError('a refused note')

            with t.assertRaises(ValueError) as caught:
                _ = t.an._document

            t.assertEqual(str(caught.exception), 'a refused note')
            task_id.assert_not_called()
            todo_document.assert_not_called()

    def test__refuse_empty(t) -> None:
        with t.subTest('a note that carries an attribute'):
            # Nothing to refuse: the call returns.
            t.an._refuse_empty()

        with t.subTest('a note that carries nothing'):
            t.an._attrs = {}
            t.an._day = sentinel.day

            with t.assertRaises(RefusalError) as caught:
                t.an._refuse_empty()

            t.assertEqual(
                str(caught.exception),
                'nothing to note: give a note or an attribute',
            )
            t.assertIsNone(caught.exception.field)

    def test__node(t) -> None:
        ret = t.an._node
        t.assertIs(ret, t.parent)

    def test_task_id(t) -> None:
        t.an._task_id = Mock(spec=['value'], value='zz01ab')
        ret = t.an.task_id
        t.assertEqual(ret, 'zz01ab')

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(Annotation, '_node', new_callable=PropertyMock)
    def test__task_id(t, node: PropertyMock, task_id: MagicMock) -> None:
        node.return_value = sentinel.node

        # Two reads: a new id must name one task.
        ret = t.an._task_id
        again = t.an._task_id

        task_id.assert_called_once_with(t.task.source, sentinel.node)
        t.assertIs(ret, task_id.return_value)
        t.assertIs(again, ret)

    @patch.object(Annotation, '_document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']

        ret = t.an.entry

        t.assertEqual(ret, 'the line as written')

    @patch.object(Annotation, '_note', new_callable=PropertyMock)
    @patch.object(Annotation, '_stamp', new_callable=PropertyMock)
    def test_events(t, stamp: PropertyMock, note: PropertyMock) -> None:
        stamp.return_value = sentinel.stamp
        note.return_value = sentinel.note

        with t.subTest('the note alone, for a task with an id'):
            t.an._task_id = Mock(spec=['new'], new=False)
            ret = t.an.events
            t.assertEqual(ret, [sentinel.note])

        with t.subTest('the stamp of a task with no id goes first'):
            stamp.reset_mock()
            note.reset_mock()
            t.an._task_id = Mock(spec=['new'], new=True)

            ret = t.an.events

            t.assertEqual(ret, [sentinel.stamp, sentinel.note])

    def test__stamp(t) -> None:
        t.an._task_id = Mock(spec=['assignment'])

        ret = t.an._stamp

        t.an._task_id.assignment.assert_called_once_with('a-list')
        t.assertIs(ret, t.an._task_id.assignment.return_value)

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(Annotation, '_ancestry', new_callable=PropertyMock)
    def test__note(t, ancestry: PropertyMock, task_event: MagicMock) -> None:
        ancestry.return_value = MagicMock(spec=['nested_path'])
        ancestry.return_value.nested_path = 'a path'
        t.an._task_id = Mock(spec=['value'], value='pp02cd')
        t.an._day = sentinel.day

        ret = t.an._note

        # The state of the task, the attributes and the day, and no delta.
        task_event.assert_called_once_with(
            'TaskAnnotated',
            'pp02cd',
            t.parent,
            'a-list',
            path='a path',
            attrs={'note': 'a note'},
            day=sentinel.day,
        )
        t.assertIs(ret, task_event.return_value.event)

    @patch(f'{SRC}.Ancestry', autospec=True)
    def test__ancestry(t, ancestry: MagicMock) -> None:
        # Two tasks, so the named task alone is not the whole ancestry.
        child = child_node()
        t.an._task = named_task(t.parent, child)

        ret = t.an._ancestry

        ancestry.assert_called_once_with([t.parent, child])
        t.assertIs(ret, ancestry.return_value)
