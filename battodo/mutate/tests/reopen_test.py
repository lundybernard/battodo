from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    LIST_PATH,
    OPEN_HEADING,
    SOURCE,
    TODAY,
    a_source,
    ancestry_of,
    done_child_node,
    parent_node,
)
from ..reopen import (
    OpenedTask,
    Reopen,
)

SRC = 'battodo.mutate.reopen'


class ReopenTests(TestCase):
    """Unit tests for battodo.mutate.Reopen."""

    def setUp(t) -> None:
        # The task has no attribute yet, so a read in the constructor raises.
        t.task = Mock(spec=[])
        t.ro = Reopen(t.task, sentinel.zone, {'P': '5'}, title='A new title')
        t.task.source = a_source()
        t.task.today = TODAY

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.ro.write()
        changeset.from_mutation.assert_called_once_with(t.ro)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(Reopen, 'path', new_callable=PropertyMock)
    @patch.object(Reopen, '_text', new_callable=PropertyMock)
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

    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test_path(t, restoration: PropertyMock) -> None:
        restoration.return_value = Mock(spec=['path'], path=LIST_PATH)
        ret = t.ro.path
        t.assertIs(ret, LIST_PATH)

    @patch(f'{SRC}.Restoration', autospec=True)
    def test__restoration(t, restoration: MagicMock) -> None:
        t.ro._list_name = 'a-named-list'

        # Two reads: a second restoration would search the journal again.
        ret = t.ro._restoration
        again = t.ro._restoration

        restoration.assert_called_once_with(
            t.task, sentinel.zone, 'a-named-list'
        )
        t.assertIs(ret, restoration.return_value)
        t.assertIs(again, ret)

    @patch.object(Reopen, '_document', new_callable=PropertyMock)
    def test__text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.ro._text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    @patch.object(Reopen, '_refuse_nested_changes', autospec=True)
    @patch.object(Reopen, '_edit', new_callable=PropertyMock)
    def test__document(
        t,
        edit: PropertyMock,
        refuse_nested_changes: MagicMock,
        restoration: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        edit.return_value = Mock(
            spec=['fields', 'apply'], fields=sentinel.fields
        )
        parent_id, child_id = Mock(spec=['stamp']), Mock(spec=['stamp'])
        t.ro._task_ids = {1: parent_id, 3: child_id}
        restoration.return_value = Mock(spec=['text'])
        text = PropertyMock(return_value='the restored list')
        type(restoration.return_value).text = text
        doc = todo_document.return_value
        steps = Mock(spec=['doc', 'parent_id', 'child_id', 'edit'])
        steps.attach_mock(doc, 'doc')
        steps.attach_mock(parent_id, 'parent_id')
        steps.attach_mock(child_id, 'child_id')
        steps.attach_mock(edit.return_value, 'edit')

        with t.subTest('each closed task opens, then the named one changes'):
            ret = t.ro._document

            # The edits go to a copy of the restored list.
            todo_document.assert_called_once_with('the restored list')
            t.assertEqual(
                steps.mock_calls,
                [
                    call.doc.mark_open(1),
                    call.parent_id.stamp(doc),
                    call.doc.mark_open(3),
                    call.child_id.stamp(doc),
                    call.edit.apply(doc, sentinel.fields),
                ],
            )
            t.assertIs(ret, doc)

        # Every step refuses, and each case lets the first of them pass. The
        # edit refuses a value when its fields are read, not before.
        fields = PropertyMock(return_value=sentinel.fields)
        type(edit.return_value).fields = fields
        refusals = [
            ('a value', fields),
            ('a change of a subtask', refuse_nested_changes),
            ('a list', text),
        ]
        for name, step in refusals:
            step.side_effect = ValueError(f'{name} is refused')
        for name, step in refusals:
            with t.subTest(f'{name} that is refused raises, in order'):
                with t.assertRaises(ValueError) as caught:
                    _ = t.ro._document

                t.assertEqual(str(caught.exception), f'{name} is refused')
            step.side_effect = None

    @patch(f'{SRC}.TaskEdit', autospec=True)
    @patch.object(Reopen, '_restoration', sentinel.restoration)
    @patch.object(Reopen, '_supplied', sentinel.supplied)
    def test__edit(t, task_edit: MagicMock) -> None:
        ret = t.ro._edit

        # The edit looks the task up when it reads a value, not before.
        task_edit.assert_called_once_with(
            sentinel.supplied, sentinel.restoration
        )
        t.assertIs(ret, task_edit.return_value)

    @patch(f'{SRC}.SuppliedEdit', autospec=True)
    def test__supplied(t, supplied_edit: MagicMock) -> None:
        t.ro._list_name = ''

        ret = t.ro._supplied

        # The named values, read against the day of the task. An empty list
        # name is a name too.
        supplied_edit.assert_called_once_with(
            {'P': '5'}, 'A new title', None, TODAY, ''
        )
        t.assertIs(ret, supplied_edit.return_value)

    @patch.object(Reopen, '_supplied', new_callable=PropertyMock)
    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test__refuse_nested_changes(
        t,
        restoration: PropertyMock,
        supplied: PropertyMock,
    ) -> None:
        stream = Mock(spec=['nested', 'title'], title='A subtask')
        restoration.return_value = Mock(spec=['stream'], stream=stream)
        supplied.return_value = MagicMock(spec=['refuse_nested'])
        refuse_nested = supplied.return_value.refuse_nested

        with t.subTest('a top-level task takes any change'):
            stream.nested = False
            t.ro._refuse_nested_changes()
            refuse_nested.assert_not_called()

        with t.subTest('the changes of a subtask are checked'):
            refuse_nested.reset_mock()
            stream.nested = True

            t.ro._refuse_nested_changes()

            refuse_nested.assert_called_once_with('A subtask')

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(Reopen, '_opened', new_callable=PropertyMock)
    def test__task_ids(t, opened: PropertyMock, task_id: MagicMock) -> None:
        parent, child = parent_node(), done_child_node()
        opened.return_value = [ancestry_of(parent), ancestry_of(parent, child)]
        task_id.side_effect = [sentinel.top, sentinel.below]

        # Two reads: a new id must name one task.
        ret = t.ro._task_ids
        again = t.ro._task_ids

        t.assertEqual(task_id.call_args_list, [call(parent), call(child)])
        t.assertEqual(ret, {1: sentinel.top, 4: sentinel.below})
        t.assertIs(again, ret)

    @patch.object(Reopen, '_subtasks', [sentinel.subtask])
    @patch.object(Reopen, '_closed_chain', [sentinel.top, sentinel.named])
    def test__opened(t) -> None:
        with t.subTest('default parameters: the task and those above it'):
            ret = t.ro._opened
            t.assertEqual(ret, [sentinel.top, sentinel.named])

        with t.subTest('with its subtasks, each closed one below it too'):
            t.ro._with_subtasks = True

            ret = t.ro._opened

            t.assertEqual(
                ret, [sentinel.top, sentinel.named, sentinel.subtask]
            )

    @patch(f'{SRC}.Ancestry', autospec=True)
    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test__closed_chain(
        t, restoration: PropertyMock, ancestry: MagicMock
    ) -> None:
        top, still_open, named = a_step(), a_step(done=False), a_step()
        restoration.return_value = Mock(
            spec=['ancestry'], ancestry=[top, still_open, named]
        )
        # An ancestry stands here as the tuple of its tasks.
        ancestry.side_effect = tuple

        ret = t.ro._closed_chain

        # The closed tasks alone; an open one stays as it is.
        t.assertEqual(ret, [(top,), (top, still_open, named)])

    @patch(f'{SRC}.Ancestry', autospec=True)
    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test__subtasks(
        t, restoration: PropertyMock, ancestry: MagicMock
    ) -> None:
        closed, below, another, under = (a_step() for _ in range(4))
        still_open = a_step(done=False)
        # Each child of the named task gives itself, then the steps below it.
        first, last = (
            Mock(spec=['ancestries'], ancestries=ancestries)
            for ancestries in (
                [[closed], [closed, below]],
                [
                    [another],
                    [another, still_open],
                    [another, still_open, under],
                ],
            )
        )
        restoration.return_value = Mock(
            spec=['ancestry', 'node'],
            ancestry=[sentinel.top, sentinel.named],
            node=Mock(spec=['children'], children=[first, last]),
        )
        # An ancestry stands here as the tuple of its tasks.
        ancestry.side_effect = tuple

        ret = t.ro._subtasks

        # The closed ones alone, at any depth, in file order.
        t.assertEqual(
            ret,
            [
                (sentinel.top, sentinel.named, closed),
                (sentinel.top, sentinel.named, closed, below),
                (sentinel.top, sentinel.named, another),
                (sentinel.top, sentinel.named, another, still_open, under),
            ],
        )

    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    @patch.object(Reopen, '_document', new_callable=PropertyMock)
    def test_entry(
        t, document: PropertyMock, restoration: PropertyMock
    ) -> None:
        document.return_value = MagicMock(spec=['lines'])
        document.return_value.lines = [OPEN_HEADING, 'the line as written']
        restoration.return_value = Mock(spec=['node'], node=parent_node())

        ret = t.ro.entry

        t.assertEqual(ret, 'the line as written')

    @patch(f'{SRC}.OpenedTask', autospec=True)
    @patch.object(Reopen, '_is_named', autospec=True)
    @patch.object(Reopen, '_opened', new_callable=PropertyMock)
    @patch.object(Reopen, '_delta', new_callable=PropertyMock)
    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test_events(
        t,
        restoration: PropertyMock,
        delta: PropertyMock,
        opened: PropertyMock,
        is_named: MagicMock,
        opened_task: MagicMock,
    ) -> None:
        top = ancestry_of(parent_node())
        below = ancestry_of(parent_node(), done_child_node())
        restoration.return_value = Mock(
            spec=['list_left'], list_left='the-list-left'
        )
        delta.return_value = {'P': ['4', '5']}
        opened.return_value = [top, below]
        is_named.side_effect = lambda _, ancestry: ancestry is below
        t.ro._task_ids = {1: sentinel.top_id, 4: sentinel.named_id}
        opened_task.side_effect = [
            Mock(spec=['event'], event=sentinel.top_event),
            Mock(spec=['event'], event=sentinel.named_event),
        ]
        t.ro._attrs = {'cost': '45.00'}

        ret = t.ro.events

        # One opening a closed task, outermost first. The named task
        # carries the changes and the attributes.
        t.assertEqual(
            opened_task.call_args_list,
            [
                call(top, sentinel.top_id, 'the-list-left', None, None),
                call(
                    below,
                    sentinel.named_id,
                    'the-list-left',
                    {'P': ['4', '5']},
                    {'cost': '45.00'},
                ),
            ],
        )
        t.assertEqual(ret, [sentinel.top_event, sentinel.named_event])

    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test__is_named(t, restoration: PropertyMock) -> None:
        restoration.return_value = Mock(spec=['node'], node=done_child_node())
        same_title = parent_node()
        same_title.title = done_child_node().title
        cases = {
            'the task on the line of the named one': (done_child_node(), True),
            'a task above it is another one': (parent_node(), False),
            'one above it with its title is too': (same_title, False),
        }
        for name, (task, expected) in cases.items():
            with t.subTest(name):
                ancestry = ancestry_of(task)
                ret = t.ro._is_named(ancestry)
                t.assertIs(ret, expected)

    @patch.object(Reopen, '_list_change', sentinel.list_change)
    @patch.object(Reopen, '_edit', new_callable=PropertyMock)
    def test__delta(t, edit: PropertyMock) -> None:
        edit.return_value = Mock(
            spec=['fields', 'delta'], fields=sentinel.fields
        )

        ret = t.ro._delta

        edit.return_value.delta.assert_called_once_with(
            sentinel.fields, sentinel.list_change
        )
        t.assertIs(ret, edit.return_value.delta.return_value)

    @patch.object(Reopen, 'path', new_callable=PropertyMock)
    @patch.object(Reopen, '_restoration', new_callable=PropertyMock)
    def test__list_change(
        t, restoration: PropertyMock, path: PropertyMock
    ) -> None:
        restoration.return_value = Mock(spec=['list_left'], list_left='a-list')

        with t.subTest('the list it left: None'):
            path.return_value = LIST_PATH
            ret = t.ro._list_change
            t.assertIsNone(ret)

        for joined in ('another-list', 'A-list'):
            with t.subTest('the list it left, the one joined', to=joined):
                path.reset_mock()
                restoration.reset_mock()
                path.return_value = LIST_PATH.with_name(f'{joined}.md')

                ret = t.ro._list_change

                t.assertEqual(ret, ('a-list', joined))

        with t.subTest('another file of the name it left: None'):
            path.reset_mock()
            restoration.reset_mock()
            # The file of the list it left is `.md.md`.
            restoration.return_value.list_left = '.md'
            path.return_value = LIST_PATH.with_name('.md')

            ret = t.ro._list_change

            t.assertIsNone(ret)


class OpenedTaskTests(TestCase):
    """Unit tests for battodo.mutate.reopen.OpenedTask."""

    def setUp(t) -> None:
        t.node = parent_node()
        t.node.done = True
        t.task_id = Mock(spec=['delta', 'value'], delta={}, value='pp02cd')
        t.ot = OpenedTask(
            ancestry_of(t.node, path='a path'), t.task_id, 'a-list'
        )

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(OpenedTask, '_delta', new_callable=PropertyMock)
    def test_event(t, delta: PropertyMock, task_event: MagicMock) -> None:
        delta.return_value = sentinel.delta
        t.ot._ancestry = ancestry_of(parent_node(), t.node, path='a path')
        t.ot._attrs = {'cost': '45.00'}

        ret = t.ot.event

        task_event.assert_called_once_with(
            'TaskUpdated',
            'pp02cd',
            t.node,
            'a-list',
            delta=sentinel.delta,
            path='a path',
            attrs={'cost': '45.00'},
        )
        t.assertIs(ret, task_event.return_value.event)

    def test__delta(t) -> None:
        with t.subTest('default parameters: the opening alone'):
            ret = t.ot._delta
            t.assertEqual(ret, {'done': [True, False]})

        with t.subTest('the changes to the named task go first'):
            t.ot._raw_delta = {'P': ['4', '5']}

            ret = t.ot._delta

            t.assertEqual(
                list(ret.items()),
                [('P', ['4', '5']), ('done', [True, False])],
            )

        with t.subTest('a task with no id takes one before the opening'):
            t.task_id.delta = {'ID': [None, 'pp02cd']}

            ret = t.ot._delta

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


def a_step(done: bool = True) -> Mock:
    """A stand-in for a task of an ancestry."""
    return Mock(spec=['done'], done=done)
