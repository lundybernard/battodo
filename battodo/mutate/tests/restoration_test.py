from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import LIST_PATH, bare_node, child_node, parent_node
from ..restoration import Restoration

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
            t.rs.__dict__.pop('_document', None)
            holder.return_value = target.return_value

            ret = t.rs._document

            todo_document.assert_called_once_with('the list as read')
            t.assertEqual(doc.method_calls, [])
            t.assertIs(ret, doc)

        with t.subTest('a refused list raises before the record is read'):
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
            t.rs.__dict__.pop('stream', None)
            selection.return_value.candidates = []

            with t.assertRaises(Exception) as caught:
                _ = t.rs.stream

            t.assertEqual(type(caught.exception).__name__, 'SelectionError')
            t.assertEqual(
                str(caught.exception), "no open task matches 'a selector'"
            )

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
                snapshot.return_value = {'fields': recorded}
                as_recorded = dict(recorded)

                ret = t.rs._fields

                t.assertEqual([*ret.items()], expected)
                # The event of the journal stays as it is.
                t.assertEqual(recorded, as_recorded)

    @patch.object(Restoration, '_parent', '[ID:pf11pf]')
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

            with t.assertRaises(ValueError) as caught:
                _ = t.rs._record

            t.assertEqual(
                str(caught.exception),
                "'A subtask' is a subtask of [ID:pf11pf], and no list and "
                'no record of a closed task holds its line',
            )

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

    @patch.object(Restoration, '_parent_path', 'A task > A step')
    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__parent(t, stream: PropertyMock) -> None:
        cases = {
            'the id its add names': ('pf11pf', '[ID:pf11pf]'),
            'or else its path': (None, "'A task > A step'"),
        }
        for name, (parent_id, expected) in cases.items():
            with t.subTest(name):
                stream.return_value = Mock(
                    spec=['parent_id'], parent_id=parent_id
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

    @patch.object(Restoration, '_last_payload', new_callable=PropertyMock)
    def test__parent_path(t, last_payload: PropertyMock) -> None:
        cases = {
            'the path without the title of the subtask': (
                'A task > A step > A subtask',
                'A task > A step',
            ),
            'a parent with the same title stays in it': (
                'A task > A subtask > A subtask',
                'A task > A subtask',
            ),
        }
        for name, (ancestry, expected) in cases.items():
            with t.subTest(name):
                last_payload.return_value = {
                    'snapshot': {'title': 'A subtask'},
                    'ancestry': ancestry,
                }

                ret = t.rs._parent_path

                t.assertEqual(ret, expected)

    @patch.object(Restoration, '_refuse_unreadable_lines', autospec=True)
    @patch(f'{SRC}.TaskStream', autospec=True)
    def test__streams(
        t, task_stream: MagicMock, refuse_unreadable_lines: MagicMock
    ) -> None:
        t.task.source.journal = Mock(
            spec=['streams'],
            streams={
                'task/aa': sentinel.aa_events,
                'task/bb': sentinel.bb_events,
            },
        )
        task_stream.side_effect = [sentinel.aa, sentinel.bb]

        with t.subTest('every stream of the journal'):
            ret = t.rs._streams

            t.assertEqual(ret, [sentinel.aa, sentinel.bb])
            t.assertEqual(
                task_stream.call_args_list,
                [
                    call('task/aa', sentinel.aa_events, sentinel.zone),
                    call('task/bb', sentinel.bb_events, sentinel.zone),
                ],
            )

        with t.subTest('a refused journal raises before a stream is read'):
            refuse_unreadable_lines.reset_mock()
            t.task.source.journal = Mock(spec=[])
            refuse_unreadable_lines.side_effect = ValueError('refused')

            with t.assertRaises(ValueError) as caught:
                _ = t.rs._streams

            t.assertEqual(str(caught.exception), 'refused')

    def test__refuse_unreadable_lines(t) -> None:
        t.task.source.journal = Mock(
            spec=['path', 'unreadable'], path='a-journal'
        )

        with t.subTest('a whole journal passes'):
            t.task.source.journal.unreadable = ''
            t.rs._refuse_unreadable_lines()

        with t.subTest('refused, with the journal and the lines named'):
            t.task.source.journal.unreadable = '2, 5'

            with t.assertRaises(ValueError) as caught:
                t.rs._refuse_unreadable_lines()

            t.assertEqual(
                str(caught.exception),
                "no open task matches 'a selector'; a reopen reads the "
                'journal, and these lines of a-journal are unreadable: 2, 5',
            )

    @patch.object(Restoration, 'stream', new_callable=PropertyMock)
    def test__last_payload(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(
            spec=['own'],
            own=[{'payload': sentinel.first}, {'payload': sentinel.last}],
        )

        ret = t.rs._last_payload

        t.assertIs(ret, sentinel.last)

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
                document.return_value = Mock(
                    spec=['ancestries'], ancestries=ancestries
                )

                ret = t.rs.ancestry

                t.assertEqual(ret, expected)


def a_list(*ancestries: list[Any]) -> Mock:
    """A stand-in for a list that holds these tasks, in file order."""
    document = Mock(spec=['ancestries'], ancestries=list(ancestries))
    return Mock(spec=['document'], document=document)


def a_record(snapshot: set[str] | None, nested: bool = False) -> Mock:
    """A stand-in for a closed stream whose last snapshot is `snapshot`."""
    return Mock(spec=['nested', 'snapshot'], nested=nested, snapshot=snapshot)
