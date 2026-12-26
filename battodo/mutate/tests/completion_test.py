from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    GIVEN_DAY,
    LIST_PATH,
    TODAY,
    ancestry_of,
    child_node,
    done_child_node,
    grandchild_node,
    named_task,
    parent_node,
)
from ..completion import (
    Completion,
    LastSubtaskError,
    RepeatingSubtaskError,
    TaskCompletion,
    TaskNode,
)

SRC = 'battodo.mutate.completion'


class CompletionTests(TestCase):
    """Unit tests for battodo.mutate.Completion."""

    def setUp(t) -> None:
        t.child = child_node()
        t.parent = parent_node()
        t.parent.children = [t.child, done_child_node()]
        t.task = named_task(t.parent, t.child)
        t.co = Completion(t.task)

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.assertEqual(t.co.warnings, ())

        t.co.write(sentinel.author)

        changeset.from_mutation.assert_called_once_with(t.co)
        write = changeset.from_mutation.return_value.write
        write.assert_called_once_with(sentinel.author)
        t.assertIs(t.co.warnings, write.return_value)

    @patch.object(Completion, 'path', new_callable=PropertyMock)
    @patch.object(Completion, '_text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.co.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            text.reset_mock()
            path.reset_mock()
            text.side_effect = ValueError('a refused text')

            with t.assertRaises(ValueError) as caught:
                _ = t.co.lists

            t.assertEqual(str(caught.exception), 'a refused text')
            path.assert_not_called()

    def test_lists_read(t) -> None:
        t.task.doc.text = sentinel.text
        ret = t.co.lists_read
        t.assertEqual(ret, {LIST_PATH: sentinel.text})

    def test_source(t) -> None:
        ret = t.co.source
        t.assertIs(ret, t.task.source.path)

    def test_path(t) -> None:
        ret = t.co.path
        t.assertIs(ret, t.task.path)

    def test_task_id(t) -> None:
        t.co._lines = Mock(spec=['ids'], ids={1: 'pp02cd', 3: 'zz01ab'})
        t.task.node.raw_index = 3
        ret = t.co.task_id
        t.assertEqual(ret, 'zz01ab')

    @patch.object(Completion, '_refuse_last_subtask', autospec=True)
    @patch.object(Completion, '_refuse_repeating_subtask', autospec=True)
    @patch.object(Completion, '_document', new_callable=PropertyMock)
    def test__text(
        t,
        document: PropertyMock,
        refuse_repeating_subtask: MagicMock,
        refuse_last_subtask: MagicMock,
    ) -> None:
        document.return_value = MagicMock(spec=['text'])

        with t.subTest('the text of the document, once nothing refuses it'):
            ret = t.co._text

            refuse_repeating_subtask.assert_called_once_with(t.co)
            t.assertIs(ret, document.return_value.text)

        with t.subTest('a refused completion reads no document'):
            refuse_repeating_subtask.reset_mock()
            document.reset_mock()
            refusal = ValueError('a refused completion')
            refuse_repeating_subtask.side_effect = refusal

            with t.assertRaises(ValueError) as caught:
                _ = t.co._text

            t.assertEqual(str(caught.exception), 'a refused completion')
            document.assert_not_called()

        with t.subTest('a refused last subtask reads no document'):
            refuse_repeating_subtask.reset_mock()
            refuse_repeating_subtask.side_effect = None
            refuse_last_subtask.reset_mock()
            document.reset_mock()
            refusal = ValueError('a refused last subtask')
            refuse_last_subtask.side_effect = refusal

            with t.assertRaises(ValueError) as caught:
                _ = t.co._text

            t.assertEqual(str(caught.exception), 'a refused last subtask')
            refuse_last_subtask.assert_called_once_with(t.co)
            document.assert_not_called()

    @patch.object(Completion, '_subtask_selector', new_callable=PropertyMock)
    @patch.object(Completion, '_subtask_name', new_callable=PropertyMock)
    @patch.object(Completion, '_repeating_subtasks', new_callable=PropertyMock)
    def test__refuse_repeating_subtask(
        t,
        repeating: PropertyMock,
        subtask_name: PropertyMock,
        subtask_selector: PropertyMock,
    ) -> None:
        t.task.node = t.parent
        subtask_name.return_value = 'a name'
        subtask_selector.return_value = 'a-selector'

        with t.subTest('a task with no repeating subtask'):
            # Nothing to refuse: the call returns.
            repeating.return_value = []
            t.co._refuse_repeating_subtask()

        with t.subTest('a repeating subtask: refused, with what clears it'):
            repeating.reset_mock()
            repeating.return_value = [t.child]

            with t.assertRaises(RepeatingSubtaskError) as caught:
                t.co._refuse_repeating_subtask()

            t.assertEqual(
                str(caught.exception),
                "'A task' has a repeating subtask, a name: remove its repeat "
                'first',
            )
            t.assertIsNone(caught.exception.field)
            t.assertEqual(caught.exception.selector, 'a-selector')

        with t.subTest('a scratch, which completes nothing'):
            # Nothing to refuse: the call returns.
            t.co._scratched = True
            t.co._refuse_repeating_subtask()

    @patch.object(Completion, '_root', new_callable=PropertyMock)
    @patch.object(Completion, '_completes_root', new_callable=PropertyMock)
    def test__refuse_last_subtask(
        t, completes_root: PropertyMock, root: PropertyMock
    ) -> None:
        completes_root.return_value = True
        t.child.children = [grandchild_node()]
        root.return_value = t.parent

        with t.subTest('default parameters: the close is written'):
            # Nothing to refuse: the call returns.
            t.co._refuse_last_subtask()

        with t.subTest('a close that completes the top-level task'):
            completes_root.reset_mock()
            root.reset_mock()
            t.co._last_subtask = 'refuse'

            with t.assertRaises(LastSubtaskError) as caught:
                t.co._refuse_last_subtask()

            t.assertEqual(caught.exception.title, 'A task')
            t.assertEqual(caught.exception.task_id, 'ta01ab')
            t.assertIs(caught.exception.repeats, False)
            # An open one, the one below it, and a closed one.
            t.assertEqual(caught.exception.subtask_count, 3)

        with t.subTest('one that reschedules it'):
            completes_root.reset_mock()
            root.reset_mock()
            t.parent.fields = {'REPEAT': '7d'}

            with t.assertRaises(LastSubtaskError) as caught:
                t.co._refuse_last_subtask()

            t.assertIsNone(caught.exception.task_id)
            t.assertIs(caught.exception.repeats, True)

        with t.subTest('one that leaves it open'):
            # Nothing to refuse: the call returns.
            completes_root.reset_mock()
            completes_root.return_value = False
            t.co._refuse_last_subtask()

    def test__completes_root(t) -> None:
        t.co._lines = Mock(spec=['root_done'], root_done=True)

        with t.subTest('a subtask whose close completes it'):
            ret = t.co._completes_root
            t.assertIs(ret, True)

        with t.subTest('a subtask whose close leaves it open'):
            t.co._lines.root_done = False
            ret = t.co._completes_root
            t.assertIs(ret, False)

        with t.subTest('the close of the top-level task itself'):
            t.co._lines.root_done = True
            t.task.node = t.parent

            ret = t.co._completes_root

            t.assertIs(ret, False)

    def test__root(t) -> None:
        ret = t.co._root
        t.assertIs(ret, t.parent)

    def test__repeating_subtasks(t) -> None:
        t.task.node = Mock(spec=TaskNode)
        ret = t.co._repeating_subtasks
        t.assertIs(ret, t.task.node.repeating_subtasks)

    @patch.object(Completion, '_subtask', new_callable=PropertyMock)
    def test__subtask_name(t, subtask: PropertyMock) -> None:
        t.task.node = t.parent
        subtask.return_value = t.child

        with t.subTest('one with an id: its title and its id'):
            t.child.fields = {'REPEAT': '7d', 'ID': 'zz01ab'}
            ret = t.co._subtask_name
            t.assertEqual(ret, "'A subtask of it' [ID:zz01ab]")

        with t.subTest('one with no id: its title alone'):
            t.child.fields = {'REPEAT': '7d'}
            ret = t.co._subtask_name
            t.assertEqual(ret, "'A subtask of it'")

    @patch.object(Completion, '_subtask', new_callable=PropertyMock)
    def test__subtask_selector(t, subtask: PropertyMock) -> None:
        t.task.node = t.parent
        subtask.return_value = t.child

        with t.subTest('one with an id: its id'):
            t.child.fields = {'REPEAT': '7d', 'ID': 'zz01ab'}
            ret = t.co._subtask_selector
            t.assertEqual(ret, 'zz01ab')

        with t.subTest('one with no id: its title, quoted'):
            t.child.fields = {'REPEAT': '7d'}
            ret = t.co._subtask_selector
            t.assertEqual(ret, "'A subtask of it'")

    @patch.object(Completion, '_repeating_subtasks', new_callable=PropertyMock)
    def test__subtask(t, repeating: PropertyMock) -> None:
        # The first of two: the refusal names one subtask at a time.
        repeating.return_value = [t.child, grandchild_node()]
        ret = t.co._subtask
        t.assertIs(ret, t.child)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    def test__document(t, todo_document: MagicMock) -> None:
        t.co._lines = MagicMock(spec=['stamps', 'checked_off', 'dropped'])
        t.co._lines.stamps = {3: {'ID': 'zz01ab'}, 1: {'ID': 'ta01ab'}}
        t.co._lines.checked_off = [3, 1]
        t.co._lines.dropped = {5}
        doc = todo_document.return_value

        ret = t.co._document

        # Stamped, then checked off, then the dropped lines go.
        todo_document.assert_called_once_with(t.task.doc.text)
        t.assertEqual(
            doc.method_calls,
            [
                call.set_fields(3, {'ID': 'zz01ab'}),
                call.set_fields(1, {'ID': 'ta01ab'}),
                call.mark_done(3),
                call.mark_done(1),
                call.drop({5}),
            ],
        )
        t.assertIs(ret, doc)

    @patch(f'{SRC}.CompletionLines', autospec=True)
    def test__lines(t, completion_lines: MagicMock) -> None:
        # Two reads: the lines draw new ids, which the events must name.
        ret = t.co._lines
        again = t.co._lines

        completion_lines.assert_called_once_with(
            t.task.source, t.task.ancestry, TODAY, False
        )
        t.assertIs(ret, completion_lines.return_value)
        t.assertIs(again, ret)

    def test__completed_on(t) -> None:
        ret = t.co._completed_on
        t.assertIs(ret, t.task.today)

    @patch(f'{SRC}.LogEntry', autospec=True)
    @patch.object(Completion, '_closes', new_callable=PropertyMock)
    def test_entries(
        t,
        closes: PropertyMock,
        log_entry: MagicMock,
    ) -> None:
        closes.return_value = [sentinel.below, sentinel.top]
        log_entry.return_value.text = 'a record'

        ret = t.co.entries

        # One record a task finished, deepest first.
        t.assertEqual(
            log_entry.call_args_list,
            [call(sentinel.below), call(sentinel.top)],
        )
        t.assertEqual(ret, ['a record', 'a record'])

    @patch(f'{SRC}.TaskCompletion', autospec=True)
    @patch.object(Completion, '_completed_on', new_callable=PropertyMock)
    def test__completions(
        t,
        completed_on: PropertyMock,
        task_completion: MagicMock,
    ) -> None:
        below, top = ancestry_of(t.parent, t.child), ancestry_of(t.parent)
        lines = MagicMock(spec=['ancestries', 'ids', 'gained'])
        lines.ancestries = [below, top]
        lines.ids = {3: 'zz01ab', 1: 'ta01ab'}
        t.co._lines = lines
        completed_on.return_value = GIVEN_DAY
        t.co._attrs = sentinel.attrs

        with t.subTest('one a task finished, deepest first'):
            lines.gained.side_effect = [sentinel.below, sentinel.top]

            ret = t.co._completions

            # Each takes the fields that its own task gains. Only the task
            # the caller named carries the attributes.
            t.assertEqual(
                lines.gained.call_args_list,
                [call(t.child), call(t.parent)],
            )
            t.assertEqual(
                task_completion.call_args_list,
                [
                    call(
                        below,
                        lines.ids,
                        sentinel.below,
                        GIVEN_DAY,
                        'a-list',
                        sentinel.attrs,
                        False,
                    ),
                    call(
                        top,
                        lines.ids,
                        sentinel.top,
                        GIVEN_DAY,
                        'a-list',
                        None,
                        False,
                    ),
                ],
            )
            t.assertEqual(ret, [task_completion.return_value] * 2)

        with t.subTest('a scratch marks each one scratched'):
            task_completion.reset_mock()
            lines.gained.reset_mock()
            lines.gained.side_effect = [{}]
            lines.ancestries = [below]
            t.co._scratched = True

            _ = t.co._completions

            task_completion.assert_called_once_with(
                below, lines.ids, {}, GIVEN_DAY, 'a-list', sentinel.attrs, True
            )

        with t.subTest('new ancestries on each read: the attributes stay'):
            # The last case, because the new property stays on this mock.
            task_completion.reset_mock()
            lines.gained.reset_mock()
            lines.gained.side_effect = [{}, {}]
            type(lines).ancestries = PropertyMock(
                side_effect=lambda: [
                    ancestry_of(t.parent, t.child),
                    ancestry_of(t.parent),
                ]
            )

            _ = t.co._completions

            attrs = [each.args[5] for each in task_completion.call_args_list]
            t.assertEqual(attrs, [sentinel.attrs, None])

    @patch.object(Completion, '_closes', new_callable=PropertyMock)
    @patch.object(Completion, '_assignments', new_callable=PropertyMock)
    def test_events(
        t,
        assignments: PropertyMock,
        closes: PropertyMock,
    ) -> None:
        assignments.return_value = [sentinel.stamp]
        closes.return_value = [sentinel.close]

        ret = t.co.events

        # Each id stamp, then each close.
        t.assertEqual(ret, [sentinel.stamp, sentinel.close])

    @patch.object(Completion, '_completions', new_callable=PropertyMock)
    def test__closes(t, completions: PropertyMock) -> None:
        below = MagicMock(spec=['event'], event=sentinel.below)
        top = MagicMock(spec=['event'], event=sentinel.top)
        completions.return_value = [below, top]

        ret = t.co._closes

        # The event of each completion, deepest first.
        t.assertEqual(ret, [sentinel.below, sentinel.top])

    def test__assignments(t) -> None:
        below = Mock(spec=['assignment'])
        below.assignment.return_value = sentinel.below
        top = Mock(spec=['assignment'])
        top.assignment.return_value = sentinel.top
        t.co._lines = Mock(spec=['assigned'], assigned=[below, top])

        ret = t.co._assignments

        # One event for each new id, deepest first, which names the list.
        below.assignment.assert_called_once_with('a-list')
        top.assignment.assert_called_once_with('a-list')
        t.assertEqual(ret, [sentinel.below, sentinel.top])


class TaskCompletionTests(TestCase):
    """Unit tests for battodo.mutate.completion.TaskCompletion."""

    def setUp(t) -> None:
        t.node = parent_node()
        t.tc = TaskCompletion(
            ancestry_of(t.node, path='a path'),
            {3: 'zz01ab', 1: '1t01ab'},
            {},
            GIVEN_DAY,
            'a-list',
            # Default: attrs=None,
            # Default: scratched=False,
        )

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(TaskCompletion, '_delta', new_callable=PropertyMock)
    @patch.object(TaskCompletion, '_recorded', new_callable=PropertyMock)
    @patch.object(TaskCompletion, '_own_id', new_callable=PropertyMock)
    @patch.object(TaskCompletion, '_event_type', new_callable=PropertyMock)
    def test_event(
        t,
        event_type: PropertyMock,
        own_id: PropertyMock,
        recorded: PropertyMock,
        delta: PropertyMock,
        task_event: MagicMock,
    ) -> None:
        event_type.return_value = 'an event type'
        own_id.return_value = 'an id'
        recorded.return_value = sentinel.recorded
        delta.return_value = sentinel.delta
        t.tc._attrs = {'a_key': 'a value'}

        ret = t.tc.event

        # The close of a top-level task records its path too.
        task_event.assert_called_once_with(
            'an event type',
            'an id',
            sentinel.recorded,
            'a-list',
            delta=sentinel.delta,
            path='a path',
            attrs={'a_key': 'a value'},
            details={'completed_on': '2026-08-01'},
        )
        t.assertIs(ret, task_event.return_value.event)

    def test__event_type(t) -> None:
        with t.subTest('default parameters: a completion'):
            ret = t.tc._event_type
            t.assertEqual(ret, 'TaskCompleted')

        with t.subTest('a scratch'):
            t.tc._scratched = True
            ret = t.tc._event_type
            t.assertEqual(ret, 'TaskScratched')

    def test__own_id(t) -> None:
        ret = t.tc._own_id
        t.assertEqual(ret, '1t01ab')

    def test__recorded(t) -> None:
        named = Mock(spec=['with_subtask_ids'])
        t.tc._ancestry = ancestry_of(t.node, named)

        ret = t.tc._recorded

        named.with_subtask_ids.assert_called_once_with(
            {3: 'zz01ab', 1: '1t01ab'}
        )
        t.assertIs(ret, named.with_subtask_ids.return_value)

    @patch.object(TaskCompletion, '_gained', new_callable=PropertyMock)
    @patch.object(TaskCompletion, '_change', new_callable=PropertyMock)
    def test__delta(t, change: PropertyMock, gained: PropertyMock) -> None:
        change.return_value = {'a change': [False, True]}
        gained.return_value = {'a field': [None, 'a value']}

        ret = t.tc._delta

        # The journal line keeps the order of the delta.
        t.assertEqual(
            [*ret.items()],
            [('a change', [False, True]), ('a field', [None, 'a value'])],
        )

    def test__change(t) -> None:
        with t.subTest('default parameters: the done'):
            ret = t.tc._change
            t.assertEqual(ret, {'done': [False, True]})

        with t.subTest('a scratch: the removal'):
            t.tc._scratched = True
            ret = t.tc._change
            t.assertEqual(ret, {'removed': [False, True]})

    def test__gained(t) -> None:
        named = Mock(spec=['field_delta'])
        t.tc._ancestry = ancestry_of(t.node, named)
        t.tc._recurrence_fields = {'DUE': '2026-08-15', 'ID': 'pp02cd'}

        ret = t.tc._gained

        named.field_delta.assert_called_once_with(
            {'DUE': '2026-08-15', 'ID': 'pp02cd'}
        )
        t.assertIs(ret, named.field_delta.return_value)
