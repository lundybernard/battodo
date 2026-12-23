from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    OPEN_HEADING,
    SOURCE,
    TODAY,
    a_source,
    ancestry_of,
    bare_node,
    child_node,
    done_child_node,
    grandchild_node,
    parent_node,
)
from ..reopen import (
    OpenedTask,
    RecordedTask,
    Reopen,
    TaskNode,
)

SRC = 'battodo.mutate.reopen'


class ReopenTests(TestCase):
    """Unit tests for battodo.mutate.Reopen."""

    def setUp(t) -> None:
        t.task = Mock(spec=['source', 'selector', 'today'])
        t.task.source = a_source()
        t.task.selector = 'a selector'
        t.task.today = TODAY
        t.ro = Reopen(t.task, sentinel.zone, {'P': '5'}, title='A new title')

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.ro.write()
        changeset.from_mutation.assert_called_once_with(t.ro)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(Reopen, 'path', new_callable=PropertyMock)
    @patch.object(Reopen, 'text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.ro.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            path.reset_mock()
            text.side_effect = ValueError('refused')

            with t.assertRaises(ValueError):
                _ = t.ro.lists

            path.assert_not_called()

    def test_source(t) -> None:
        ret = t.ro.source
        t.assertIs(ret, SOURCE)

    @patch.object(Reopen, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.ro.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Reopen, 'new_description', new_callable=PropertyMock)
    @patch.object(Reopen, 'new_title', new_callable=PropertyMock)
    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    @patch.object(Reopen, 'opened', new_callable=PropertyMock)
    @patch.object(Reopen, 'restored', new_callable=PropertyMock)
    @patch.object(Reopen, 'refuse_nested_changes', autospec=True)
    @patch.object(Reopen, 'checked', new_callable=PropertyMock)
    def test_document(
        t,
        checked: PropertyMock,
        refuse_nested_changes: MagicMock,
        restored: PropertyMock,
        opened: PropertyMock,
        node: PropertyMock,
        new_title: PropertyMock,
        new_description: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        checked.return_value = sentinel.checked
        child = child_node()
        child.note_indices = [4]
        opened.return_value = [parent_node(), child]
        node.return_value = child
        new_title.return_value = 'A checked title'
        new_description.return_value = None
        t.ro._task_ids = {
            1: Mock(spec=['new'], new=False),
            3: Mock(spec=['new', 'value'], new=True, value='zz01ab'),
        }
        restored.return_value = MagicMock(spec=['text'])
        restored.return_value.text = 'the restored list'
        doc = todo_document.return_value

        with t.subTest('each closed task opens, then the named one changes'):
            ret = t.ro.document

            # The refusals of the fields and of a subtask come first, and
            # the edits go to a copy of the restored list.
            refuse_nested_changes.assert_called_once_with(t.ro)
            todo_document.assert_called_once_with('the restored list')
            t.assertEqual(
                doc.method_calls,
                [
                    call.mark_open(1),
                    call.mark_open(3),
                    call.set_field(3, 'ID', 'zz01ab'),
                    call.set_fields(3, sentinel.checked),
                    call.set_title(3, 'A checked title'),
                ],
            )
            t.assertIs(ret, doc)

        with t.subTest('a description replaces the description lines'):
            doc.reset_mock()
            new_title.return_value = None
            new_description.return_value = sentinel.lines

            _ = t.ro.document

            t.assertEqual(
                doc.method_calls[-2:],
                [
                    call.set_fields(3, sentinel.checked),
                    call.set_description(node.return_value, sentinel.lines),
                ],
            )

    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    @patch.object(Reopen, 'edit', new_callable=PropertyMock)
    def test_checked(t, edit: PropertyMock, node: PropertyMock) -> None:
        edit.return_value = MagicMock(spec=['changed', 'changes'])
        edited = edit.return_value
        node.return_value = parent_node()

        with t.subTest('the named fields that change the task'):
            edited.changed = {'P': '5'}

            ret = t.ro.checked

            edited.changes.assert_called_once_with(node.return_value)
            t.assertIs(ret, edited.changes.return_value)

        with t.subTest('none, where no field is named: the task is not read'):
            edited.changes.reset_mock()
            node.reset_mock()
            edited.changed = {}

            ret = t.ro.checked

            edited.changes.assert_not_called()
            node.assert_not_called()
            t.assertEqual(ret, {})

    @patch(f'{SRC}.SuppliedEdit', autospec=True)
    def test_edit(t, supplied_edit: MagicMock) -> None:
        t.ro.list_name = ''

        ret = t.ro.edit

        # The named values, read against the day of the task. An empty list
        # name is a name too.
        supplied_edit.assert_called_once_with(
            {'P': '5'}, 'A new title', None, TODAY, ''
        )
        t.assertIs(ret, supplied_edit.return_value)

    @patch(f'{SRC}.StreamSelection', autospec=True)
    @patch.object(Reopen, 'streams', new_callable=PropertyMock)
    def test_stream(
        t,
        streams: PropertyMock,
        stream_selection: MagicMock,
    ) -> None:
        closed = Mock(spec=['closed'], closed=True)
        still_open = Mock(spec=['closed'], closed=False)
        streams.return_value = [still_open, closed]
        selection = stream_selection.return_value

        with t.subTest('the closed stream the selector names'):
            selection.candidates = [sentinel.candidate]

            ret = t.ro.stream

            stream_selection.assert_called_once_with([closed], 'a selector')
            t.assertIs(ret, selection.stream)

        with t.subTest('none: no task at all'):
            selection.candidates = []

            with t.assertRaises(Exception) as caught:
                _ = t.ro.stream

            t.assertEqual(
                str(caught.exception),
                "no open task matches 'a selector'",
            )

    @patch(f'{SRC}.TaskStream', autospec=True)
    def test_streams(t, task_stream: MagicMock) -> None:
        journal = Mock(spec=['streams'])
        journal.streams = {
            'task/aa': sentinel.aa_events,
            'task/bb': sentinel.bb_events,
        }
        t.task.source = Mock(spec=['journal'], journal=journal)
        task_stream.side_effect = [sentinel.aa, sentinel.bb]

        ret = t.ro.streams

        t.assertEqual(ret, [sentinel.aa, sentinel.bb])
        t.assertEqual(
            task_stream.call_args_list,
            [
                call('task/aa', sentinel.aa_events, sentinel.zone),
                call('task/bb', sentinel.bb_events, sentinel.zone),
            ],
        )

    @patch.object(Reopen, 'edit', new_callable=PropertyMock)
    @patch.object(Reopen, 'stream', new_callable=PropertyMock)
    def test_refuse_nested_changes(
        t,
        stream: PropertyMock,
        edit: PropertyMock,
    ) -> None:
        stream.return_value = Mock(spec=['nested', 'title'])
        stream.return_value.title = 'A subtask'
        edit.return_value = MagicMock(spec=['refuse_root_fields'])
        refuse_root_fields = edit.return_value.refuse_root_fields

        with t.subTest('a top-level task takes any change'):
            stream.return_value.nested = False
            t.ro.list_name = 'another-list'

            t.ro.refuse_nested_changes()

            refuse_root_fields.assert_not_called()

        with t.subTest('a subtask takes no list'):
            stream.return_value.nested = True

            with t.assertRaises(ValueError) as caught:
                t.ro.refuse_nested_changes()

            t.assertEqual(
                str(caught.exception),
                "'A subtask' is a subtask: --list moves a top-level task, "
                'and its subtasks with it',
            )

        with t.subTest('and no field the top-level task owns'):
            t.ro.list_name = None
            t.ro.refuse_nested_changes()
            refuse_root_fields.assert_called_once_with()

    @patch.object(Reopen, '_target', new_callable=PropertyMock)
    def test_path(t, target: PropertyMock) -> None:
        target.return_value = Mock(spec=['path'], path=LIST_PATH)
        ret = t.ro.path
        t.assertIs(ret, LIST_PATH)

    @patch.object(Reopen, 'record', new_callable=PropertyMock)
    @patch.object(Reopen, '_held', new_callable=PropertyMock)
    def test__target(t, held: PropertyMock, record: PropertyMock) -> None:
        record.return_value = Mock(spec=['list_name'], list_name='a-list')

        with t.subTest('the list that holds the line of a subtask'):
            held.return_value = sentinel.held
            ret = t.ro._target
            t.assertIs(ret, sentinel.held)

        held.return_value = None
        cases = {
            'the list the reopen names': ('another-list', 'another-list'),
            'or else the list the record names': (None, 'a-list'),
        }
        for name, (list_name, expected) in cases.items():
            with t.subTest(name):
                t.task.source.reset_mock()
                t.ro.__dict__.pop('_target', None)
                t.ro.list_name = list_name

                # Two reads: the list is looked for once.
                ret = t.ro._target
                again = t.ro._target

                t.task.source.named.assert_called_once_with(expected)
                t.assertIs(ret, t.task.source.named.return_value)
                t.assertIs(again, ret)

    @patch.object(Reopen, 'stream', new_callable=PropertyMock)
    def test__held(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(spec=['nested', 'task_id'])
        stream.return_value.task_id = 'cc03ef'
        done = child_node()
        done.done, done.fields = True, {'LOE': '2', 'ID': 'cc03ef'}
        parent = parent_node()
        parent.children = [done]
        # The lists as the source read them.
        listed, another = (
            Mock(spec=['ancestries'], ancestries=ancestries)
            for ancestries in ([], [[parent], [parent, done]])
        )
        holder = Mock(spec=['document'], document=another)
        t.task.source = Mock(spec=['lists'])
        t.task.source.lists = [
            Mock(spec=['document'], document=listed),
            holder,
        ]

        with t.subTest('the list that holds the closed line, at any depth'):
            stream.return_value.nested = True
            ret = t.ro._held
            t.assertIs(ret, holder)

        with t.subTest('an open line with the id is not a closed one'):
            done.done = False
            ret = t.ro._held
            t.assertIsNone(ret)

        with t.subTest('a top-level task is never looked for'):
            # A source read here would raise: it holds no lists.
            t.task.source = Mock(spec=[])
            stream.return_value.nested = False

            ret = t.ro._held

            t.assertIsNone(ret)

    @patch(f'{SRC}.RecordedTask', autospec=True)
    @patch.object(Reopen, 'parent', new_callable=PropertyMock)
    @patch.object(Reopen, 'streams', new_callable=PropertyMock)
    @patch.object(Reopen, 'stream', new_callable=PropertyMock)
    def test_record(
        t,
        stream: PropertyMock,
        streams: PropertyMock,
        parent: PropertyMock,
        recorded_task: MagicMock,
    ) -> None:
        stream.return_value = Mock(spec=['nested', 'task_id', 'title'])
        stream.return_value.task_id = 'cc03ef'
        stream.return_value.title = 'A subtask'
        holder = a_record(sentinel.holder_snapshot)
        other = a_record(sentinel.other_snapshot)
        nested = a_record(sentinel.nested_snapshot, nested=True)
        still_open = a_record(sentinel.open_snapshot, closed=False)
        streams.return_value = [other, nested, still_open, holder]
        recorded_task.side_effect = lambda snapshot, depth: Mock(
            spec=['ids'],
            ids={'cc03ef'} if snapshot is sentinel.holder_snapshot else set(),
        )
        parent.return_value = '[ID:pf11pf]'

        with t.subTest('a top-level task is its own record'):
            stream.return_value.nested = False
            ret = t.ro.record
            t.assertIs(ret, stream.return_value)

        with t.subTest('a subtask: the closed top-level record that holds it'):
            stream.return_value.nested = True
            ret = t.ro.record
            t.assertIs(ret, holder)

        with t.subTest('no record holds it: refused, the parent named'):
            streams.return_value = [other]

            with t.assertRaises(ValueError) as caught:
                _ = t.ro.record

            t.assertEqual(
                str(caught.exception),
                "'A subtask' is a subtask of [ID:pf11pf], and no list and "
                'no record of a closed task holds its line',
            )

    @patch.object(Reopen, 'stream', new_callable=PropertyMock)
    def test_parent(t, stream: PropertyMock) -> None:
        stream.return_value = Mock(spec=['parent_id', 'own'])
        stream.return_value.own = [
            {
                'payload': {
                    'snapshot': {'title': 'A subtask'},
                    'ancestry': 'A task > A step > A subtask',
                },
            },
        ]

        with t.subTest('the id its add names'):
            stream.return_value.parent_id = 'pf11pf'
            ret = t.ro.parent
            t.assertEqual(ret, '[ID:pf11pf]')

        with t.subTest('or else the path above it'):
            stream.return_value.parent_id = None
            ret = t.ro.parent
            t.assertEqual(ret, "'A task > A step'")

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Reopen, 'recorded', new_callable=PropertyMock)
    @patch.object(Reopen, '_held', new_callable=PropertyMock)
    @patch.object(Reopen, '_target', new_callable=PropertyMock)
    def test_restored(
        t,
        target: PropertyMock,
        held: PropertyMock,
        recorded: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        target.return_value = Mock(spec=['text'], text='the list as read')
        recorded.return_value = MagicMock(spec=['lines'])
        recorded.return_value.lines = ['the task line', 'its child line']
        doc = todo_document.return_value

        with t.subTest('the recorded block, after the last open entry'):
            held.return_value = None

            ret = t.ro.restored

            todo_document.assert_called_once_with('the list as read')
            t.assertEqual(
                doc.method_calls,
                [
                    call.append_open('the task line'),
                    call.append_open('its child line'),
                ],
            )
            t.assertIs(ret, doc)

        with t.subTest('a list that holds the line: the list as read'):
            t.ro.__dict__.pop('restored', None)
            doc.reset_mock()
            held.return_value = target.return_value

            ret = t.ro.restored

            t.assertEqual(doc.method_calls, [])
            t.assertIs(ret, doc)

    @patch(f'{SRC}.RecordedTask', autospec=True)
    @patch.object(Reopen, 'record', new_callable=PropertyMock)
    def test_recorded(
        t, record: PropertyMock, recorded_task: MagicMock
    ) -> None:
        record.return_value = Mock(spec=['snapshot', 'task_id'])
        record.return_value.task_id = 'ab12cd'
        snapshot = {'title': 'A task', 'done': False, 'fields': {'P': '2'}}

        with t.subTest('a record with no id takes the id of its stream'):
            record.return_value.snapshot = snapshot

            ret = t.ro.recorded

            recorded_task.assert_called_once_with(
                {**snapshot, 'fields': {'P': '2', 'ID': 'ab12cd'}},
                0,
            )
            t.assertIs(ret, recorded_task.return_value)

        with t.subTest('a record with an id keeps it'):
            recorded_task.reset_mock()
            kept = {**snapshot, 'fields': {'ID': 'ab12cd', 'P': '2'}}
            record.return_value.snapshot = kept

            _ = t.ro.recorded

            recorded_task.assert_called_once_with(kept, 0)

    @patch.object(Reopen, 'chains', new_callable=PropertyMock)
    @patch.object(Reopen, 'stream', new_callable=PropertyMock)
    def test_ancestry(t, stream: PropertyMock, chains: PropertyMock) -> None:
        parent = parent_node()
        child = child_node()
        child.fields = {'LOE': '2', 'ID': 'cc03ef'}
        chains.return_value = {1: [parent], 3: [parent, child]}
        stream.return_value = Mock(spec=['task_id'])

        cases = {
            'a top-level task alone': ('9o71lx', [parent]),
            'a subtask, below each task above it': ('cc03ef', [parent, child]),
        }
        for name, (task_id, expected) in cases.items():
            with t.subTest(name):
                stream.return_value.task_id = task_id
                ret = t.ro.ancestry
                t.assertEqual(ret, expected)

    @patch.object(Reopen, '_breadth_first', new_callable=PropertyMock)
    def test_chains(t, breadth_first: PropertyMock) -> None:
        parent = parent_node()
        child = child_node()
        bare = bare_node()
        bare.raw_index = 6
        breadth_first.return_value = [[parent], [bare], [parent, child]]

        ret = t.ro.chains

        # Each task by its line, below every task above it, in the order
        # read.
        t.assertEqual(
            list(ret.items()),
            [(1, [parent]), (6, [bare]), (3, [parent, child])],
        )

    @patch.object(Reopen, 'restored', new_callable=PropertyMock)
    def test_breadth_first(t, restored: PropertyMock) -> None:
        parent = parent_node()
        child = child_node()
        grandchild = grandchild_node()
        bare = bare_node()
        bare.raw_index = 6
        # Every task of the list with its ancestry, in file order.
        restored.return_value = Mock(spec=['ancestries'])
        restored.return_value.ancestries = [
            [parent],
            [parent, child],
            [parent, child, grandchild],
            [bare],
        ]

        ret = t.ro._breadth_first

        # Pins the current match; a ruling may change it. Shallowest
        # first: `ancestry` takes the first task with the id.
        t.assertEqual(
            ret,
            [[parent], [bare], [parent, child], [parent, child, grandchild]],
        )

    @patch.object(Reopen, 'subtasks', new_callable=PropertyMock)
    @patch.object(Reopen, 'ancestry', new_callable=PropertyMock)
    def test_opened(t, ancestry: PropertyMock, subtasks: PropertyMock) -> None:
        parent, child, grandchild = (
            parent_node(),
            done_child_node(),
            grandchild_node(),
        )
        grandchild.done = True
        ancestry.return_value = [parent, child, grandchild]
        subtasks.return_value = [sentinel.subtask]

        with t.subTest('the closed tasks alone; an open one stays as it is'):
            ret = t.ro.opened
            t.assertEqual(ret, [child, grandchild])

        with t.subTest('with its subtasks, each closed one below it too'):
            t.ro.with_subtasks = True
            ret = t.ro.opened
            t.assertEqual(ret, [child, grandchild, sentinel.subtask])

    @patch.object(Reopen, 'chains', new_callable=PropertyMock)
    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    def test_subtasks(t, node: PropertyMock, chains: PropertyMock) -> None:
        parent = parent_node()
        parent.done = True
        closed, still_open = done_child_node(), child_node()
        fieldless = fieldless_node()
        fieldless.raw_index, fieldless.done = 6, True
        below = grandchild_node()
        below.done = True
        elsewhere = done_child_node()
        elsewhere.raw_index = 9
        other = bare_node()
        other.raw_index = 8
        # Breadth first, as `chains` builds them: not in file order.
        chains.return_value = {
            1: [parent],
            8: [other],
            5: [parent, closed, below],
            3: [parent, still_open],
            6: [parent, fieldless],
            4: [parent, closed],
            9: [other, elsewhere],
        }
        node.return_value = parent

        ret = t.ro.subtasks

        # Closed, below the task, at any depth, in file order, with or
        # without fields.
        t.assertEqual(ret, [closed, below, fieldless])

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(Reopen, 'opened', new_callable=PropertyMock)
    def test__task_ids(t, opened: PropertyMock, task_id: MagicMock) -> None:
        parent, child = parent_node(), done_child_node()
        opened.return_value = [parent, child]
        task_id.side_effect = [sentinel.top, sentinel.below]

        # Two reads: a new id must name one task.
        ret = t.ro._task_ids
        again = t.ro._task_ids

        t.assertEqual(task_id.call_args_list, [call(parent), call(child)])
        t.assertEqual(ret, {1: sentinel.top, 4: sentinel.below})
        t.assertIs(again, ret)

    @patch.object(Reopen, 'ancestry', new_callable=PropertyMock)
    def test_node(t, ancestry: PropertyMock) -> None:
        ancestry.return_value = [sentinel.parent, sentinel.named]
        ret = t.ro.node
        t.assertIs(ret, sentinel.named)

    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    @patch.object(Reopen, 'edit', new_callable=PropertyMock)
    def test_new_title(t, edit: PropertyMock, node: PropertyMock) -> None:
        edit.return_value = MagicMock(spec=['checked_title', 'new_title'])
        edited = edit.return_value
        node.return_value = parent_node()

        with t.subTest('the title that changes the task'):
            edited.checked_title = 'A new title'

            ret = t.ro.new_title

            edited.new_title.assert_called_once_with(node.return_value)
            t.assertIs(ret, edited.new_title.return_value)

        with t.subTest('none, where none is named: the task is not read'):
            edited.new_title.reset_mock()
            node.reset_mock()
            edited.checked_title = None

            ret = t.ro.new_title

            edited.new_title.assert_not_called()
            node.assert_not_called()
            t.assertIsNone(ret)

    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    @patch.object(Reopen, 'edit', new_callable=PropertyMock)
    def test_new_description(
        t,
        edit: PropertyMock,
        node: PropertyMock,
    ) -> None:
        edit.return_value = MagicMock(
            spec=['checked_description', 'new_description']
        )
        edited = edit.return_value
        node.return_value = parent_node()

        with t.subTest('the description lines that change the task'):
            edited.checked_description = ['A line.']

            ret = t.ro.new_description

            edited.new_description.assert_called_once_with(node.return_value)
            t.assertIs(ret, edited.new_description.return_value)

        with t.subTest('none, where none is named: the task is not read'):
            edited.new_description.reset_mock()
            node.reset_mock()
            edited.checked_description = None

            ret = t.ro.new_description

            edited.new_description.assert_not_called()
            node.assert_not_called()
            t.assertIsNone(ret)

    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    @patch.object(Reopen, 'document', new_callable=PropertyMock)
    def test_entry(t, document: PropertyMock, node: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']
        node.return_value = parent_node()

        ret = t.ro.entry

        t.assertEqual(ret, 'the line as written')

    @patch(f'{SRC}.OpenedTask', autospec=True)
    @patch.object(Reopen, '_paths', new_callable=PropertyMock)
    @patch.object(Reopen, 'delta', new_callable=PropertyMock)
    @patch.object(Reopen, 'list_left', new_callable=PropertyMock)
    @patch.object(Reopen, 'ancestry', new_callable=PropertyMock)
    def test_events(
        t,
        ancestry: PropertyMock,
        list_left: PropertyMock,
        delta: PropertyMock,
        paths: PropertyMock,
        opened_task: MagicMock,
    ) -> None:
        parent, child = parent_node(), done_child_node()
        parent.done = True
        ancestry.return_value = [parent, child]
        list_left.return_value = 'a-list'
        delta.return_value = {'P': ['4', '5']}
        paths.return_value = [sentinel.top, sentinel.below]
        t.ro._task_ids = {1: sentinel.top_id, 4: sentinel.named_id}
        opened_task.side_effect = [
            Mock(spec=['event'], event=sentinel.top_event),
            Mock(spec=['event'], event=sentinel.named_event),
        ]
        t.ro.attrs = {'cost': '45.00'}

        ret = t.ro.events

        # One opening a closed task, outermost first. The named task
        # carries the changes and the attributes.
        t.assertEqual(
            opened_task.call_args_list,
            [
                call(sentinel.top, sentinel.top_id, 'a-list', None, None),
                call(
                    sentinel.below,
                    sentinel.named_id,
                    'a-list',
                    {'P': ['4', '5']},
                    {'cost': '45.00'},
                ),
            ],
        )
        t.assertEqual(ret, [sentinel.top_event, sentinel.named_event])

    @patch(f'{SRC}.Ancestry', autospec=True)
    @patch.object(Reopen, 'chains', new_callable=PropertyMock)
    @patch.object(Reopen, 'opened', new_callable=PropertyMock)
    def test_paths(
        t,
        opened: PropertyMock,
        chains: PropertyMock,
        ancestry_class: MagicMock,
    ) -> None:
        parent, child = parent_node(), done_child_node()
        opened.return_value = [parent, child]
        chains.return_value = {1: [parent], 4: [parent, child]}
        ancestry_class.side_effect = [sentinel.top, sentinel.below]

        ret = t.ro._paths

        # The ancestry of each task the reopen opens, outermost first.
        t.assertEqual(
            ancestry_class.call_args_list,
            [call([parent]), call([parent, child])],
        )
        t.assertEqual(ret, [sentinel.top, sentinel.below])

    @patch.object(Reopen, 'path', new_callable=PropertyMock)
    @patch.object(Reopen, 'list_left', new_callable=PropertyMock)
    @patch.object(Reopen, 'edit', new_callable=PropertyMock)
    @patch.object(Reopen, 'checked', new_callable=PropertyMock)
    @patch.object(Reopen, 'node', new_callable=PropertyMock)
    def test_delta(
        t,
        node: PropertyMock,
        checked: PropertyMock,
        edit: PropertyMock,
        list_left: PropertyMock,
        path: PropertyMock,
    ) -> None:
        node.return_value = sentinel.node
        checked.return_value = sentinel.checked
        edit.return_value = MagicMock(spec=['delta'])
        edit_delta = edit.return_value.delta
        list_left.return_value = 'a-list'
        path.return_value = LIST_PATH

        with t.subTest('the values written, the title and the description'):
            edit_delta.return_value = {'P': ['4', '5']}

            ret = t.ro.delta

            edit_delta.assert_called_once_with(sentinel.node, sentinel.checked)
            t.assertEqual(ret, {'P': ['4', '5']})

        with t.subTest('another list, against the list it left'):
            edit_delta.return_value = {}
            path.return_value = ANOTHER_PATH
            ret = t.ro.delta
            t.assertEqual(ret, {'list': ['a-list', 'another-list']})

    @patch.object(Reopen, 'record', new_callable=PropertyMock)
    @patch.object(Reopen, '_held', new_callable=PropertyMock)
    def test_list_left(t, held: PropertyMock, record: PropertyMock) -> None:
        record.return_value = Mock(spec=['list_name'], list_name='a-list')

        with t.subTest('the list that holds the line of a subtask'):
            # `name` as a keyword would name the mock itself.
            held.return_value = Mock(spec=['name'])
            held.return_value.name = 'another-list'

            ret = t.ro.list_left

            t.assertEqual(ret, 'another-list')

        with t.subTest('or else the list the record names'):
            held.return_value = None
            ret = t.ro.list_left
            t.assertEqual(ret, 'a-list')


def a_record(
    snapshot: object, closed: bool = True, nested: bool = False
) -> Mock:
    """A stand-in for a stream whose last snapshot is `snapshot`."""
    record = Mock(spec=['closed', 'nested', 'snapshot'])
    record.closed, record.nested, record.snapshot = closed, nested, snapshot
    return record


class RecordedTaskTests(TestCase):
    """Unit tests for battodo.mutate.reopen.RecordedTask."""

    def setUp(t) -> None:
        t.snapshot: dict[str, Any] = {
            'title': 'A task',
            'done': False,
            'fields': {'P': '4', 'ID': '9o71lx'},
        }
        t.rt = RecordedTask(t.snapshot, 1)

    @patch.object(RecordedTask, 'children', new_callable=PropertyMock)
    @patch.object(RecordedTask, 'description_lines', new_callable=PropertyMock)
    @patch.object(RecordedTask, 'line', new_callable=PropertyMock)
    def test_lines(
        t,
        line: PropertyMock,
        description_lines: PropertyMock,
        children: PropertyMock,
    ) -> None:
        line.return_value = 'the task line'
        description_lines.return_value = ['a description line']
        children.return_value = [
            Mock(spec=['lines'], lines=['a child line', 'its child line']),
        ]

        ret = t.rt.lines

        t.assertEqual(
            ret,
            [
                'the task line',
                'a description line',
                'a child line',
                'its child line',
            ],
        )

    def test_line(t) -> None:
        ret = t.rt.line
        # Checked off, whatever the record says: the task is closed.
        t.assertEqual(ret, '  - [x] A task [P:4] [ID:9o71lx]')

    def test_indent(t) -> None:
        ret = t.rt.indent
        t.assertEqual(ret, '  ')

    def test_description_lines(t) -> None:
        with t.subTest('none without a description'):
            ret = t.rt.description_lines
            t.assertEqual(ret, [])

        with t.subTest('each line under the title'):
            t.snapshot['description'] = 'A line.\nAnother line.'
            ret = t.rt.description_lines
            t.assertEqual(
                ret,
                ['        A line.', '        Another line.'],
            )

    @patch(f'{SRC}.RecordedTask', autospec=True)
    def test_children(t, recorded_task: MagicMock) -> None:
        with t.subTest('none recorded'):
            ret = t.rt.children
            t.assertEqual(ret, [])

        with t.subTest('each one level deeper'):
            t.snapshot['children'] = [sentinel.child]
            ret = t.rt.children
            recorded_task.assert_called_once_with(sentinel.child, 2)
            t.assertEqual(ret, [recorded_task.return_value])

    @patch.object(RecordedTask, 'children', new_callable=PropertyMock)
    def test_ids(t, children: PropertyMock) -> None:
        children.return_value = [
            Mock(spec=['ids'], ids={'cc03ef', 'gc04gh'}),
            Mock(spec=['ids'], ids=set()),
        ]

        with t.subTest('its own id and each below it'):
            ret = t.rt.ids
            t.assertEqual(ret, {'9o71lx', 'cc03ef', 'gc04gh'})

        with t.subTest('a task with no id adds none'):
            t.snapshot['fields'] = {'P': '4'}
            ret = t.rt.ids
            t.assertEqual(ret, {'cc03ef', 'gc04gh'})


class OpenedTaskTests(TestCase):
    """Unit tests for battodo.mutate.reopen.OpenedTask."""

    def setUp(t) -> None:
        t.node = parent_node()
        t.node.done = True
        t.task_id = Mock(spec=['new', 'value'], new=False, value='pp02cd')
        t.ot = OpenedTask(
            ancestry_of(t.node, path='a path'), t.task_id, 'a-list'
        )

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(OpenedTask, '_opening', new_callable=PropertyMock)
    def test_event(t, opening: PropertyMock, task_event: MagicMock) -> None:
        opening.return_value = sentinel.opening
        t.ot._ancestry = ancestry_of(parent_node(), t.node, path='a path')
        t.ot._attrs = {'cost': '45.00'}

        ret = t.ot.event

        task_event.assert_called_once_with(
            'TaskUpdated',
            'pp02cd',
            t.node,
            'a-list',
            delta=sentinel.opening,
            path='a path',
            attrs={'cost': '45.00'},
        )
        t.assertIs(ret, task_event.return_value.event)

    def test__opening(t) -> None:
        with t.subTest('default parameters: the opening alone'):
            ret = t.ot._opening
            t.assertEqual(ret, {'done': [True, False]})

        with t.subTest('the changes to the named task go first'):
            t.ot._raw_delta = {'P': ['4', '5']}

            ret = t.ot._opening

            t.assertEqual(
                list(ret.items()),
                [('P', ['4', '5']), ('done', [True, False])],
            )

        with t.subTest('a task with no id takes one before the opening'):
            t.task_id.new = True

            ret = t.ot._opening

            t.assertEqual(
                list(ret.items()),
                [
                    ('P', ['4', '5']),
                    ('ID', [None, 'pp02cd']),
                    ('done', [True, False]),
                ],
            )
            # The changes that the reopen gives stay as they were.
            t.assertEqual(t.ot._raw_delta, {'P': ['4', '5']})


def fieldless_node() -> TaskNode:
    """A child that carries no field."""
    return TaskNode(
        raw_index=3,
        indent=2,
        done=False,
        title='A fieldless subtask',
        fields={},
    )
