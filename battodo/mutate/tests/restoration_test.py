from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    bare_node,
    child_node,
    parent_node,
)
from ..restoration import RefusalError, Restoration

SRC = 'battodo.mutate.restoration'


class RestorationTests(TestCase):
    """Unit tests for battodo.mutate.restoration.Restoration."""

    def setUp(t) -> None:
        # The task has no attribute yet, so a read in the constructor raises.
        t.task = Mock(spec=[])
        t.rs = Restoration(t.task, None)
        t.task.selector = 'a selector'
        t.task.zone = sentinel.zone
        t.task.source = Mock(spec=['lists', 'journal', 'named'])

    @patch.object(Restoration, '_repeated_id', new_callable=PropertyMock)
    @patch.object(Restoration, '_closed_streams', new_callable=PropertyMock)
    def test_require_id(
        t, closed_streams: PropertyMock, repeated_id: PropertyMock
    ) -> None:
        closed_streams.return_value = [
            Mock(spec=['task_id'], task_id=task_id)
            for task_id in ('st02ab', 'st01ab')
        ]

        with t.subTest('the id of one closed line passes'):
            t.task.selector = 'st01ab'
            repeated_id.return_value = None
            t.rs.require_id()

        with t.subTest('a repeated id is named, also of a task above'):
            t.task.selector = 'st01ab'
            repeated_id.return_value = 'gr01ab'

            with t.assertRaises(RefusalError) as caught:
                t.rs.require_id()

            t.assertEqual(type(caught.exception).__name__, 'SelectionError')
            t.assertEqual(
                str(caught.exception),
                "more than one closed line holds the id 'gr01ab': give one of "
                'them another id',
            )
            t.assertEqual(caught.exception.field, 'selector')

        for selector in ('st03ab', 'st01'):
            with t.subTest('the whole id of no closed task', id=selector):
                t.task.selector = selector

                with t.assertRaises(RefusalError) as caught:
                    t.rs.require_id()

                t.assertEqual(
                    type(caught.exception).__name__, 'SelectionError'
                )
                t.assertEqual(
                    str(caught.exception),
                    f'no closed task in the journal has the id {selector!r}',
                )
                t.assertEqual(caught.exception.field, 'selector')

    @patch.object(Restoration, '_closed_ids', new_callable=PropertyMock)
    @patch.object(Restoration, 'ancestry', new_callable=PropertyMock)
    def test__repeated_id(
        t, ancestry: PropertyMock, closed_ids: PropertyMock
    ) -> None:
        still_open, group, no_id, step = (child_node() for _ in range(4))
        still_open.fields = {'ID': 'ta01ab'}
        group.done, group.fields = True, {'ID': 'gr01ab'}
        no_id.done = True
        step.done, step.fields = True, {'ID': 'st01ab'}
        ancestry.return_value = [still_open, group, no_id, step]
        # Neither the open task above nor another subtask opens.
        others = ['ta01ab', 'ta01ab', 'st02ab', 'st02ab']
        for label, closed, expected in (
            ('none, with one line each', ['gr01ab', 'st01ab'], None),
            ('the subtask', ['gr01ab', 'st01ab', 'st01ab'], 'st01ab'),
            ('a task above', ['gr01ab', 'gr01ab', 'st01ab'], 'gr01ab'),
            (
                'both: the subtask',
                ['gr01ab', 'st01ab', 'gr01ab', 'st01ab'],
                'st01ab',
            ),
        ):
            with t.subTest(label):
                closed_ids.return_value = [*others, *closed]
                ret = t.rs._repeated_id
                t.assertEqual(ret, expected)

    @patch.object(Restoration, '_recorded_ids', ['st02ab', 'st02ab'])
    @patch.object(Restoration, '_listed_ids', ['ta01ab', 'st01ab'])
    def test__closed_ids(t) -> None:
        ret = t.rs._closed_ids
        t.assertEqual(ret, ['ta01ab', 'st01ab', 'st02ab', 'st02ab'])

    @patch.object(Restoration, 'path', new_callable=PropertyMock)
    @patch.object(Restoration, '_document', new_callable=PropertyMock)
    def test__listed_ids(
        t, document: PropertyMock, path: PropertyMock
    ) -> None:
        path.return_value = LIST_PATH
        top, no_id, below, elsewhere, still_open = (
            child_node() for _ in range(5)
        )
        for task, task_id in (
            (top, 'ta01ab'),
            (below, 'st01ab'),
            (elsewhere, 'st02ab'),
        ):
            task.done, task.fields = True, {'ID': task_id}
        no_id.done = True
        still_open.fields = {'ID': 'op01ab'}
        # The restored list stands for the one that was read.
        as_read = a_list([top], [top, below])
        as_read.path = LIST_PATH
        another = a_list([still_open], [still_open, elsewhere], [below])
        another.path = ANOTHER_PATH
        document.return_value = a_list([top], [top, no_id, below]).document
        t.task.source.lists = [as_read, another]

        ret = t.rs._listed_ids

        t.assertEqual(ret, ['ta01ab', 'st01ab', 'st02ab', 'st01ab'])

    @patch.object(Restoration, '_records', new_callable=PropertyMock)
    @patch.object(Restoration, 'ancestry', new_callable=PropertyMock)
    @patch.object(Restoration, '_holder', new_callable=PropertyMock)
    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__recorded_ids(
        t,
        stream: PropertyMock,
        holder: PropertyMock,
        ancestry: PropertyMock,
        records: PropertyMock,
    ) -> None:
        stream.return_value = Mock(spec=['task_id'], task_id='st01ab')
        top = parent_node()
        ancestry.return_value = [top, child_node()]
        records.return_value = [
            Mock(spec=['task_id'], task_id=task_id)
            for task_id in ('ta02ab', 'ta01ab', 'ta03ab')
        ]

        another_two, all_three = ['st01ab'] * 2, ['st01ab'] * 3
        for label, listed, done, expected in (
            ('back from the record of its parent', None, True, another_two),
            ('below its parent, open', sentinel.holder, False, another_two),
            ('below a ticked copy', sentinel.holder, True, all_three),
        ):
            with t.subTest(label):
                holder.return_value, top.done = listed, done

                ret = t.rs._recorded_ids

                t.assertEqual(ret, expected)

        with t.subTest('a top-level task: not in its own record'):
            holder.return_value = None
            top.done, top.fields = True, {'ID': 'st01ab'}
            ancestry.return_value = [top]
            records.return_value = [
                Mock(spec=['task_id'], task_id=task_id)
                for task_id in ('ta01ab', 'st01ab')
            ]

            ret = t.rs._recorded_ids

            t.assertEqual(ret, ['st01ab'])

    @patch.object(Restoration, '_document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = Mock(spec=['text'], text='the restored list')
        ret = t.rs.text
        t.assertEqual(ret, 'the restored list')

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Restoration, '_recorded_task', new_callable=PropertyMock)
    @patch.object(Restoration, '_holder', new_callable=PropertyMock)
    @patch.object(Restoration, '_target', new_callable=PropertyMock)
    def test__document(
        t,
        target: PropertyMock,
        holder: PropertyMock,
        recorded_task: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        target.return_value = Mock(spec=['text'], text='the list as read')
        recorded_task.return_value = Mock(
            spec=['lines'], lines=['the task line', 'its child line']
        )
        doc = todo_document.return_value

        with t.subTest('the recorded block, after the last open entry'):
            holder.return_value = None

            # Two reads: the list is built once.
            ret = t.rs._document
            again = t.rs._document

            todo_document.assert_called_once_with('the list as read')
            t.assertEqual(
                doc.method_calls,
                [
                    call.append_open('the task line'),
                    call.append_open('its child line'),
                ],
            )
            t.assertIs(ret, doc)
            t.assertIs(again, doc)

        # No case below reads the record.
        recorded_task.side_effect = ValueError('no record holds the task')

        with t.subTest('a list that holds the line: the list as read'):
            todo_document.reset_mock()
            holder.reset_mock()
            t.rs.__dict__.pop('_document', None)
            holder.return_value = target.return_value

            ret = t.rs._document

            todo_document.assert_called_once_with('the list as read')
            t.assertEqual(doc.method_calls, [])
            t.assertIs(ret, doc)

        with t.subTest('a refused list raises before the record is read'):
            holder.reset_mock()
            target.reset_mock()
            t.rs.__dict__.pop('_document', None)
            holder.return_value = None
            target.side_effect = ValueError('the list is refused')

            with t.assertRaises(ValueError) as caught:
                _ = t.rs._document

            t.assertEqual(str(caught.exception), 'the list is refused')

    @patch.object(Restoration, 'list_left', new_callable=PropertyMock)
    @patch.object(Restoration, '_holder', new_callable=PropertyMock)
    def test__target(t, holder: PropertyMock, list_left: PropertyMock) -> None:
        named = t.task.source.named

        with t.subTest('the list that holds the line, whatever is named'):
            t.rs._list_name = 'a-named-list'
            holder.return_value = sentinel.holder

            ret = t.rs._target

            t.assertIs(ret, sentinel.holder)

        holder.return_value = None
        list_left.return_value = 'a-list'
        cases = {
            'the list named': ('a-named-list', 'a-named-list'),
            'none named: the list the task left': (None, 'a-list'),
            'an empty name is no name': ('', 'a-list'),
        }
        for name, (list_name, expected) in cases.items():
            with t.subTest(name):
                named.reset_mock()
                t.rs._list_name = list_name

                ret = t.rs._target

                named.assert_called_once_with(expected)
                t.assertIs(ret, named.return_value)

        with t.subTest('a list named: the one the task left is not read'):
            named.reset_mock()
            list_left.reset_mock()
            t.rs._list_name = 'a-named-list'
            list_left.side_effect = ValueError('no record holds the task')

            ret = t.rs._target

            t.assertIs(ret, named.return_value)

    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__holder(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(
            spec=['nested', 'task_id'], nested=True, task_id='cc03ef'
        )
        parent = parent_node()
        closed, another_closed, still_open = (child_node() for _ in range(3))
        closed.done, closed.fields = True, {'ID': 'cc03ef'}
        another_closed.done, another_closed.fields = True, {'ID': 'gc04gh'}
        still_open.fields = {'ID': 'cc03ef'}
        none_closed = a_list([parent], [parent, still_open])
        another_step = a_list([parent], [parent, another_closed])
        first = a_list([parent], [parent, another_closed], [parent, closed])
        last = a_list([parent], [parent, closed])
        two_down = a_list([parent], [parent, still_open, closed])

        with t.subTest('the first list with the closed line'):
            t.task.source.lists = [none_closed, another_step, first, last]
            ret = t.rs._holder
            t.assertIs(ret, first)

        with t.subTest('a closed line two levels down'):
            stream.reset_mock()
            t.task.source.lists = [another_step, two_down]

            ret = t.rs._holder

            t.assertIs(ret, two_down)

        with t.subTest('none, where no list holds the closed line'):
            stream.reset_mock()
            t.task.source.lists = [none_closed, another_step]

            ret = t.rs._holder

            t.assertIsNone(ret)

        with t.subTest('none for a top-level task: no list is read'):
            stream.reset_mock()
            stream.return_value.nested = False
            t.task.source = Mock(spec=[])

            ret = t.rs._holder

            t.assertIsNone(ret)

    @patch(f'{SRC}.RecordedTask', autospec=True)
    @patch.object(Restoration, '_fields', new_callable=PropertyMock)
    @patch.object(Restoration, '_snapshot', new_callable=PropertyMock)
    def test__recorded_task(
        t,
        snapshot: PropertyMock,
        fields: PropertyMock,
        recorded_task: MagicMock,
    ) -> None:
        snapshot.return_value = {
            'title': 'A task',
            'fields': sentinel.recorded_fields,
            'children': sentinel.children,
        }
        fields.return_value = sentinel.fields

        ret = t.rs._recorded_task

        # The snapshot, but for its fields, as a top-level task.
        recorded_task.assert_called_once_with(
            {
                'title': 'A task',
                'fields': sentinel.fields,
                'children': sentinel.children,
            },
            0,
        )
        t.assertIs(ret, recorded_task.return_value)

    @patch.object(Restoration, '_record', new_callable=PropertyMock)
    @patch.object(Restoration, '_holder', new_callable=PropertyMock)
    def test_list_left(t, holder: PropertyMock, record: PropertyMock) -> None:
        with t.subTest('the list the record names, not the list named'):
            t.rs._list_name = 'a-named-list'
            holder.return_value = None
            record.return_value = Mock(spec=['list_name'], list_name='a-list')

            ret = t.rs.list_left

            t.assertEqual(ret, 'a-list')

        with t.subTest('the list that holds the line: no record is read'):
            holder.reset_mock()
            record.reset_mock()
            # `name` as a keyword would name the mock itself.
            holder.return_value = Mock(spec=['name'])
            holder.return_value.name = 'another-list'
            record.side_effect = ValueError('no record holds the task')

            ret = t.rs.list_left

            t.assertEqual(ret, 'another-list')

    @patch.object(Restoration, '_selection', new_callable=PropertyMock)
    def test_stream(t, selection: PropertyMock) -> None:
        selection.return_value = Mock(spec=['candidates', 'stream'])
        found = PropertyMock(side_effect=[sentinel.stream, sentinel.later])
        type(selection.return_value).stream = found

        with t.subTest('the closed stream the selector names'):
            selection.return_value.candidates = [sentinel.candidate]

            # Two reads: the stream is looked for once.
            ret = t.rs.stream
            again = t.rs.stream

            t.assertIs(ret, sentinel.stream)
            t.assertIs(again, sentinel.stream)

        with t.subTest('no closed task either: refused as no open task'):
            selection.reset_mock()
            t.rs.__dict__.pop('stream', None)
            selection.return_value.candidates = []

            with t.assertRaises(RefusalError) as caught:
                _ = t.rs.stream

            t.assertEqual(type(caught.exception).__name__, 'SelectionError')
            t.assertEqual(
                str(caught.exception), "no open task matches 'a selector'"
            )
            t.assertEqual(caught.exception.field, 'selector')

    @patch.object(Restoration, '_record', new_callable=PropertyMock)
    def test__snapshot(t, record: PropertyMock) -> None:
        cases: dict[str, tuple[dict[str, Any] | None, dict[str, Any]]] = {
            'the snapshot of the record': (
                {'title': 'A task'},
                {'title': 'A task'},
            ),
            'a record with no snapshot holds nothing': (None, {}),
        }
        for name, (snapshot, expected) in cases.items():
            with t.subTest(name):
                record.reset_mock()
                record.return_value = Mock(
                    spec=['snapshot'], snapshot=snapshot
                )

                ret = t.rs._snapshot

                t.assertEqual(ret, expected)

    @patch.object(Restoration, '_record', new_callable=PropertyMock)
    @patch.object(Restoration, '_snapshot', new_callable=PropertyMock)
    def test__fields(t, snapshot: PropertyMock, record: PropertyMock) -> None:
        record.return_value = Mock(spec=['task_id'], task_id='ab12cd')
        # Each case: the fields recorded, and the fields in their order.
        cases = {
            'an id recorded stays': (
                {'ID': 'ft01ab', 'P': '2'},
                [('ID', 'ft01ab'), ('P', '2')],
            ),
            'with no id: the id of the stream, last': (
                {'P': '2'},
                [('P', '2'), ('ID', 'ab12cd')],
            ),
            'an empty id: the id of the stream, in its place': (
                {'ID': '', 'P': '2'},
                [('ID', 'ab12cd'), ('P', '2')],
            ),
        }
        for name, (recorded, expected) in cases.items():
            with t.subTest(name):
                snapshot.reset_mock()
                snapshot.return_value = {'fields': recorded}
                as_recorded = dict(recorded)

                ret = t.rs._fields

                t.assertEqual([*ret.items()], expected)
                # The event of the journal stays as it is.
                t.assertEqual(recorded, as_recorded)

    @patch.object(Restoration, '_parent', '[ID:pt01ab]')
    @patch.object(Restoration, '_records', new_callable=PropertyMock)
    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__record(t, stream: PropertyMock, records: PropertyMock) -> None:
        stream.return_value = Mock(spec=['nested', 'title'], title='A subtask')

        with t.subTest('a subtask: the last record that holds it'):
            stream.return_value.nested = True
            records.return_value = [sentinel.first, sentinel.last]

            ret = t.rs._record

            t.assertIs(ret, sentinel.last)

        with t.subTest('no record holds it: refused, the parent named'):
            records.reset_mock()
            records.return_value = []

            with t.assertRaises(RefusalError) as caught:
                _ = t.rs._record

            t.assertEqual(
                str(caught.exception),
                "'A subtask' is a subtask of [ID:pt01ab], and no list and "
                'no record of a closed task holds its line',
            )
            t.assertIsNone(caught.exception.field)

        with t.subTest('a top-level task is its own record'):
            stream.reset_mock()
            stream.return_value.nested = False

            ret = t.rs._record

            t.assertIs(ret, stream.return_value)

    @patch(f'{SRC}.StreamSelection', autospec=True)
    @patch.object(Restoration, '_closed_streams', sentinel.closed_streams)
    def test__selection(t, stream_selection: MagicMock) -> None:
        ret = t.rs._selection

        stream_selection.assert_called_once_with(
            sentinel.closed_streams, 'a selector'
        )
        t.assertIs(ret, stream_selection.return_value)

    @patch(f'{SRC}.RecordedTask', autospec=True)
    @patch.object(Restoration, '_closed_streams', new_callable=PropertyMock)
    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__records(
        t,
        stream: PropertyMock,
        closed_streams: PropertyMock,
        recorded_task: MagicMock,
    ) -> None:
        stream.return_value = Mock(spec=['task_id'], task_id='cc03ef')
        first = a_record({'cc03ef', 'fc01ab'})
        other = a_record({'gc04gh'})
        nested = a_record({'cc03ef'}, nested=True)
        bare = a_record(None)
        last = a_record({'cc03ef'})
        closed_streams.return_value = [first, other, nested, bare, last]
        # A snapshot stands here as the ids of the task and its steps.
        recorded_task.side_effect = lambda snapshot, depth: Mock(
            spec=['ids'], ids=snapshot
        )

        # Two reads: the journal is searched once.
        ret = t.rs._records
        again = t.rs._records

        t.assertEqual(ret, [first, last])
        t.assertIs(again, ret)
        t.assertEqual(
            recorded_task.call_args_list,
            [
                call({'cc03ef', 'fc01ab'}, 0),
                call({'gc04gh'}, 0),
                call({'cc03ef'}, 0),
            ],
        )

    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__parent(t, stream: PropertyMock) -> None:
        cases = {
            'the id its add names': ('pt01ab', '[ID:pt01ab]'),
            'or else its path': (None, "'A task > A step'"),
        }
        for name, (parent_id, expected) in cases.items():
            with t.subTest(name):
                stream.reset_mock()
                stream.return_value = Mock(
                    spec=['parent_id', 'parent_path'],
                    parent_id=parent_id,
                    parent_path='A task > A step',
                )

                ret = t.rs._parent

                t.assertEqual(ret, expected)

    @patch.object(Restoration, '_streams', new_callable=PropertyMock)
    def test__closed_streams(t, streams: PropertyMock) -> None:
        still_open, first, last = (
            Mock(spec=['closed'], closed=closed)
            for closed in (False, True, True)
        )
        streams.return_value = [first, still_open, last]

        ret = t.rs._closed_streams

        t.assertEqual(ret, [first, last])

    @patch.object(Restoration, '_refuse_unreadable_lines', autospec=True)
    @patch(f'{SRC}.TaskStream', autospec=True)
    def test__streams(
        t, task_stream: MagicMock, refuse_unreadable_lines: MagicMock
    ) -> None:
        t.task.source.journal = sentinel.journal
        from_journal = task_stream.from_journal

        with t.subTest('every stream of the journal'):
            ret = t.rs._streams

            from_journal.assert_called_once_with(
                sentinel.journal, sentinel.zone
            )
            t.assertIs(ret, from_journal.return_value)

        with t.subTest('a refused journal raises before a stream is read'):
            from_journal.reset_mock()
            refuse_unreadable_lines.reset_mock()
            refuse_unreadable_lines.side_effect = ValueError(
                'a refused journal'
            )

            with t.assertRaises(ValueError) as caught:
                _ = t.rs._streams

            t.assertEqual(str(caught.exception), 'a refused journal')
            from_journal.assert_not_called()

    def test__refuse_unreadable_lines(t) -> None:
        t.task.source.journal = Mock(
            spec=['path', 'unreadable'], path='a-journal'
        )

        with t.subTest('a whole journal passes'):
            t.task.source.journal.unreadable = ''
            t.rs._refuse_unreadable_lines()

        with t.subTest('refused, with the journal and the lines named'):
            t.task.source.journal.unreadable = '2, 5'

            with t.assertRaises(RefusalError) as caught:
                t.rs._refuse_unreadable_lines()

            t.assertEqual(
                str(caught.exception),
                "no open task matches 'a selector'; a reopen reads the "
                'journal, and these lines of a-journal are unreadable: 2, 5',
            )
            t.assertIsNone(caught.exception.field)

    @patch.object(Restoration, '_target', new_callable=PropertyMock)
    def test_path(t, target: PropertyMock) -> None:
        target.return_value = Mock(spec=['path'], path=LIST_PATH)
        ret = t.rs.path
        t.assertIs(ret, LIST_PATH)

    @patch.object(Restoration, 'ancestry', new_callable=PropertyMock)
    def test_node(t, ancestry: PropertyMock) -> None:
        ancestry.return_value = [sentinel.parent, sentinel.named]
        ret = t.rs.node
        t.assertIs(ret, sentinel.named)

    @patch.object(Restoration, '_document', new_callable=PropertyMock)
    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test_ancestry(t, stream: PropertyMock, document: PropertyMock) -> None:
        stream.return_value = Mock(spec=['task_id'], task_id='cc03ef')
        parent = parent_node()
        step, shallow, later = child_node(), bare_node(), bare_node()
        shallow.raw_index, later.raw_index = 6, 7
        closed, open_twin = child_node(), bare_node()
        closed.done = True
        for task in (step, shallow, later, closed, open_twin):
            task.fields = {'ID': 'cc03ef'}
        # Each case: the tasks of the list in file order, and the ancestry.
        cases = {
            'an open task with the id above the closed step: the open one': (
                [[open_twin], [parent], [parent, closed]],
                [open_twin],
            ),
            'a subtask, below each task above it': (
                [[parent], [parent, step]],
                [parent, step],
            ),
            'two tasks with the id: the shallowest': (
                [[parent], [parent, step], [shallow]],
                [shallow],
            ),
            'two at one depth: the first in the file': (
                [[parent], [shallow], [later]],
                [shallow],
            ),
        }
        for name, (ancestries, expected) in cases.items():
            with t.subTest(name):
                document.reset_mock()
                document.return_value = Mock(
                    spec=['ancestries'], ancestries=ancestries
                )

                ret = t.rs.ancestry

                t.assertEqual(ret, expected)


def a_list(*ancestries: list[Any]) -> Mock:
    """A stand-in for a list that holds these tasks, in file order."""
    document = Mock(spec=['ancestries'], ancestries=list(ancestries))
    return Mock(spec=['document', 'path'], document=document)


def a_record(snapshot: set[str] | None, nested: bool = False) -> Mock:
    """A stand-in for a closed stream whose last snapshot is `snapshot`."""
    return Mock(spec=['nested', 'snapshot'], nested=nested, snapshot=snapshot)
