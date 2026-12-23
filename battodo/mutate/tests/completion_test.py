from datetime import date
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
    CompletionLines,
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
        t.co.write()
        changeset.from_mutation.assert_called_once_with(t.co)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(Completion, 'path', new_callable=PropertyMock)
    @patch.object(Completion, 'text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, path: PropertyMock) -> None:
        text.return_value = sentinel.text
        path.return_value = LIST_PATH

        with t.subTest('the text of the list, by its path'):
            ret = t.co.lists
            t.assertEqual(ret, {LIST_PATH: sentinel.text})

        with t.subTest('a refused text: the path is not read'):
            path.reset_mock()
            text.side_effect = ValueError('refused')

            with t.assertRaises(ValueError):
                _ = t.co.lists

            path.assert_not_called()

    def test_source(t) -> None:
        ret = t.co.source
        t.assertIs(ret, t.task.source.path)

    def test_path(t) -> None:
        ret = t.co.path
        t.assertIs(ret, t.task.path)

    @patch.object(Completion, '_refuse_repeating_subtask', autospec=True)
    @patch.object(Completion, 'document', new_callable=PropertyMock)
    def test_text(
        t,
        document: PropertyMock,
        refuse_repeating_subtask: MagicMock,
    ) -> None:
        document.return_value = MagicMock(spec=['text'])

        with t.subTest('the text of the document, once nothing refuses it'):
            ret = t.co.text

            refuse_repeating_subtask.assert_called_once_with(t.co)
            t.assertIs(ret, document.return_value.text)

        with t.subTest('a refused completion reads no document'):
            document.reset_mock()
            refuse_repeating_subtask.side_effect = ValueError('refused')

            with t.assertRaises(ValueError):
                _ = t.co.text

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
            repeating.return_value = [t.child]

            with t.assertRaises(ValueError) as caught:
                t.co._refuse_repeating_subtask()

            t.assertEqual(
                str(caught.exception),
                "'A task' has a repeating subtask, a name: remove its repeat "
                'first with update a-selector --repeat None',
            )

        with t.subTest('a scratch, which completes nothing'):
            # Nothing to refuse: the call returns.
            t.co._scratched = True
            t.co._refuse_repeating_subtask()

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
    def test_document(t, todo_document: MagicMock) -> None:
        t.co.lines = MagicMock(spec=['stamps', 'checked_off', 'dropped'])
        t.co.lines.stamps = {3: {'ID': 'zz01ab'}, 1: {'ID': '9o71lx'}}
        t.co.lines.checked_off = [3, 1]
        t.co.lines.dropped = {5}
        doc = todo_document.return_value

        ret = t.co.document

        # Stamped, then checked off, then the dropped lines go.
        todo_document.assert_called_once_with(t.task.doc.text)
        t.assertEqual(
            doc.method_calls,
            [
                call.set_fields(3, {'ID': 'zz01ab'}),
                call.set_fields(1, {'ID': '9o71lx'}),
                call.mark_done(3),
                call.mark_done(1),
                call.drop({5}),
            ],
        )
        t.assertIs(ret, doc)

    @patch(f'{SRC}.CompletionLines', autospec=True)
    def test_lines(t, completion_lines: MagicMock) -> None:
        # Two reads: the lines draw new ids, which the events must name.
        ret = t.co.lines
        again = t.co.lines

        completion_lines.assert_called_once_with(t.task.ancestry, TODAY, False)
        t.assertIs(ret, completion_lines.return_value)
        t.assertIs(again, ret)

    def test_completed_on(t) -> None:
        ret = t.co.completed_on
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
    @patch.object(Completion, 'completed_on', new_callable=PropertyMock)
    def test_completions(
        t,
        completed_on: PropertyMock,
        task_completion: MagicMock,
    ) -> None:
        below, top = ancestry_of(t.parent, t.child), ancestry_of(t.parent)
        lines = MagicMock(
            spec=['ancestries', 'ids', 'recurrence', 'recurrence_fields']
        )
        lines.ancestries = [below, top]
        lines.ids = {3: 'zz01ab', 1: '9o71lx'}
        lines.recurrence_fields = sentinel.recurrence_fields
        t.co.lines = lines
        completed_on.return_value = GIVEN_DAY
        t.co.attrs = sentinel.attrs

        with t.subTest('one a task finished, deepest first'):
            lines.recurrence = None

            ret = t.co.completions

            # Only the task the caller named carries the attributes.
            t.assertEqual(
                task_completion.call_args_list,
                [
                    call(
                        below,
                        'zz01ab',
                        {},
                        GIVEN_DAY,
                        'a-list',
                        sentinel.attrs,
                        False,
                    ),
                    call(top, '9o71lx', {}, GIVEN_DAY, 'a-list', None, False),
                ],
            )
            t.assertEqual(ret, [task_completion.return_value] * 2)

        with t.subTest('a recurrence takes the fields it gains'):
            task_completion.reset_mock()
            lines.recurrence = t.parent

            _ = t.co.completions

            t.assertEqual(
                task_completion.call_args_list,
                [
                    call(
                        below,
                        'zz01ab',
                        {},
                        GIVEN_DAY,
                        'a-list',
                        sentinel.attrs,
                        False,
                    ),
                    call(
                        top,
                        '9o71lx',
                        sentinel.recurrence_fields,
                        GIVEN_DAY,
                        'a-list',
                        None,
                        False,
                    ),
                ],
            )

        with t.subTest('the recurrence, whichever task it is'):
            task_completion.reset_mock()
            lines.recurrence = t.child

            _ = t.co.completions

            t.assertEqual(
                task_completion.call_args_list,
                [
                    call(
                        below,
                        'zz01ab',
                        sentinel.recurrence_fields,
                        GIVEN_DAY,
                        'a-list',
                        sentinel.attrs,
                        False,
                    ),
                    call(top, '9o71lx', {}, GIVEN_DAY, 'a-list', None, False),
                ],
            )

        with t.subTest('a scratch marks each one scratched'):
            task_completion.reset_mock()
            lines.recurrence = None
            lines.ancestries = [below]
            t.co._scratched = True

            _ = t.co.completions

            task_completion.assert_called_once_with(
                below, 'zz01ab', {}, GIVEN_DAY, 'a-list', sentinel.attrs, True
            )

    @patch.object(Completion, '_closes', new_callable=PropertyMock)
    @patch.object(Completion, 'assignments', new_callable=PropertyMock)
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

    @patch.object(Completion, 'completions', new_callable=PropertyMock)
    def test__closes(t, completions: PropertyMock) -> None:
        below = MagicMock(spec=['event'], event=sentinel.below)
        top = MagicMock(spec=['event'], event=sentinel.top)
        completions.return_value = [below, top]

        ret = t.co._closes

        # The event of each completion, deepest first.
        t.assertEqual(ret, [sentinel.below, sentinel.top])

    def test_assignments(t) -> None:
        below = Mock(spec=['assignment'])
        below.assignment.return_value = sentinel.below
        top = Mock(spec=['assignment'])
        top.assignment.return_value = sentinel.top
        t.co.lines = Mock(spec=['assigned'], assigned=[below, top])

        ret = t.co.assignments

        # One event for each new id, deepest first, which names the list.
        below.assignment.assert_called_once_with('a-list')
        top.assignment.assert_called_once_with('a-list')
        t.assertEqual(ret, [sentinel.below, sentinel.top])


class CompletionLinesTests(TestCase):
    """Unit tests for battodo.mutate.CompletionLines."""

    def setUp(t) -> None:
        t.child = child_node()
        t.parent = parent_node()
        t.parent.children = [t.child, done_child_node()]
        t.cl = CompletionLines([t.parent, t.child], GIVEN_DAY)

    @patch.object(CompletionLines, 'ids', new_callable=PropertyMock)
    @patch.object(
        CompletionLines, 'recurrence_fields', new_callable=PropertyMock
    )
    @patch.object(CompletionLines, 'dropped', new_callable=PropertyMock)
    @patch.object(CompletionLines, 'recurrence', new_callable=PropertyMock)
    def test_stamps(
        t,
        recurrence: PropertyMock,
        dropped: PropertyMock,
        recurrence_fields: PropertyMock,
        ids: PropertyMock,
    ) -> None:
        ids.return_value = {3: 'zz01ab', 1: '9o71lx'}
        dropped.return_value = set()

        with t.subTest('a block that stays: each task gains its id'):
            recurrence.return_value = None
            ret = t.cl.stamps
            t.assertEqual(ret, {3: {'ID': 'zz01ab'}, 1: {'ID': '9o71lx'}})

        with t.subTest('a task whose line goes: no id'):
            dropped.return_value = {3}
            ret = t.cl.stamps
            t.assertEqual(ret, {1: {'ID': '9o71lx'}})

        with t.subTest('a finished block that goes: nothing'):
            dropped.return_value = {1, 3}
            ret = t.cl.stamps
            t.assertEqual(ret, {})

        with t.subTest('a recurrence: the fields it gains, then its id'):
            recurrence.return_value = t.parent
            recurrence_fields.return_value = {
                'DUE': '2026-08-15',
                'ADDED': '2026-08-01',
            }

            ret = t.cl.stamps

            t.assertEqual(
                ret,
                {
                    1: {
                        'DUE': '2026-08-15',
                        'ADDED': '2026-08-01',
                        'ID': '9o71lx',
                    }
                },
            )

        with t.subTest('a repeating subtask: its fields on its own line'):
            recurrence.return_value = t.child
            recurrence_fields.return_value = {'DUE': '2026-08-15'}

            ret = t.cl.stamps

            t.assertEqual(ret, {3: {'DUE': '2026-08-15', 'ID': 'zz01ab'}})

    @patch.object(CompletionLines, 'root_done', new_callable=PropertyMock)
    @patch.object(CompletionLines, 'rescheduled', new_callable=PropertyMock)
    def test_recurrence_fields(
        t,
        rescheduled: PropertyMock,
        root_done: PropertyMock,
    ) -> None:
        rescheduled.return_value = date(2026, 8, 15)

        with t.subTest('a top-level recurrence: its next due date, its day'):
            root_done.return_value = True
            ret = t.cl.recurrence_fields
            t.assertEqual(ret, {'DUE': '2026-08-15', 'ADDED': '2026-08-01'})

        with t.subTest('a repeating subtask: its next due date alone'):
            root_done.return_value = False
            ret = t.cl.recurrence_fields
            t.assertEqual(ret, {'DUE': '2026-08-15'})

        with t.subTest('none without a recurrence'):
            rescheduled.return_value = None
            ret = t.cl.recurrence_fields
            t.assertEqual(ret, {})

    @patch.object(CompletionLines, '_kept', new_callable=PropertyMock)
    def test_checked_off(t, kept: PropertyMock) -> None:
        with t.subTest('each closed task whose line stays, deepest first'):
            kept.return_value = [
                ancestry_of(t.parent, t.child),
                ancestry_of(t.parent),
            ]

            ret = t.cl.checked_off

            t.assertEqual(ret, [3, 1])

        with t.subTest('a recurrence: none, as it stays open'):
            kept.reset_mock()
            t.parent.fields = {'REPEAT': '7d'}
            kept.return_value = [ancestry_of(t.parent)]

            ret = t.cl.checked_off

            t.assertEqual(ret, [])

        with t.subTest('a plain step below a repeating task: its line'):
            kept.reset_mock()
            t.parent.fields = {'REPEAT': '7d'}
            kept.return_value = [ancestry_of(t.parent, t.child)]

            ret = t.cl.checked_off

            t.assertEqual(ret, [3])

        with t.subTest('a block that goes: none'):
            kept.reset_mock()
            kept.return_value = []

            ret = t.cl.checked_off

            t.assertEqual(ret, [])

    @patch.object(CompletionLines, 'dropped', new_callable=PropertyMock)
    @patch.object(CompletionLines, 'ancestries', new_callable=PropertyMock)
    def test__kept(
        t,
        ancestries: PropertyMock,
        dropped: PropertyMock,
    ) -> None:
        below = ancestry_of(t.parent, t.child, grandchild_node())
        child, top = ancestry_of(t.parent, t.child), ancestry_of(t.parent)
        ancestries.return_value = [below, child, top]

        with t.subTest('a block that stays: each closed task, deepest first'):
            dropped.return_value = set()
            ret = t.cl._kept
            t.assertEqual(ret, [below, child, top])

        with t.subTest('a recurrence: it alone, as its children go'):
            dropped.return_value = {3, 4, 5}
            ret = t.cl._kept
            t.assertEqual(ret, [top])

        with t.subTest('a block that goes: none'):
            dropped.return_value = {1, 2, 3, 4, 5}
            ret = t.cl._kept
            t.assertEqual(ret, [])

    @patch.object(CompletionLines, 'recurrence', new_callable=PropertyMock)
    @patch.object(CompletionLines, 'root_done', new_callable=PropertyMock)
    def test_dropped(
        t,
        root_done: PropertyMock,
        recurrence: PropertyMock,
    ) -> None:
        recurrence.return_value = None

        with t.subTest('a block that stays: nothing'):
            root_done.return_value = False
            ret = t.cl.dropped
            t.assertEqual(ret, set())

        with t.subTest('a finished block: every line of it'):
            root_done.return_value = True
            ret = t.cl.dropped
            t.assertEqual(ret, {1, 2, 3, 4})

        with t.subTest('a recurrence: its children, not it or its notes'):
            recurrence.return_value = t.parent
            ret = t.cl.dropped
            t.assertEqual(ret, {3, 4})

        with t.subTest('a repeating subtask: its children'):
            root_done.return_value = False
            step = child_node()
            step.children = [grandchild_node()]
            recurrence.return_value = step

            ret = t.cl.dropped

            t.assertEqual(ret, {5})

        with t.subTest('a scratch: the block of the named task'):
            recurrence.return_value = None
            t.cl.scratched = True

            ret = t.cl.dropped

            t.assertEqual(ret, {3})

    @patch.object(CompletionLines, 'ancestries', new_callable=PropertyMock)
    def test_root_done(t, ancestries: PropertyMock) -> None:
        with t.subTest('a cascade that ends below the top level'):
            ancestries.return_value = [ancestry_of(t.parent, t.child)]
            ret = t.cl.root_done
            t.assertFalse(ret)

        with t.subTest('one that reaches it'):
            ancestries.return_value = [
                ancestry_of(t.parent, t.child),
                ancestry_of(t.parent),
            ]

            ret = t.cl.root_done

            t.assertTrue(ret)

    def test_ids(t) -> None:
        t.cl._task_ids = {
            3: Mock(spec=['value'], value='cc03ef'),
            1: Mock(spec=['value'], value='pp02cd'),
        }

        ret = t.cl.ids

        # The order of the items is the order of the draws.
        t.assertEqual([*ret.items()], [(3, 'cc03ef'), (1, 'pp02cd')])

    @patch.object(CompletionLines, 'stamps', new_callable=PropertyMock)
    def test_assigned(t, stamps: PropertyMock) -> None:
        below = Mock(spec=['new'], new=True)
        top = Mock(spec=['new'], new=True)
        t.cl._task_ids = {3: below, 1: top}

        with t.subTest('each task given an id, deepest first'):
            stamps.return_value = {3: {'ID': 'cc03ef'}, 1: {'ID': 'pp02cd'}}
            ret = t.cl.assigned
            t.assertEqual(ret, [below, top])

        with t.subTest('a recurrence: its own alone, as its children go'):
            stamps.reset_mock()
            stamps.return_value = {1: {'DUE': '2026-08-15', 'ID': 'pp02cd'}}

            ret = t.cl.assigned

            t.assertEqual(ret, [top])

        with t.subTest('a finished block that goes: none'):
            stamps.reset_mock()
            stamps.return_value = {}

            ret = t.cl.assigned

            t.assertEqual(ret, [])

        with t.subTest('a task that keeps its id: the other id alone'):
            stamps.reset_mock()
            top.new = False
            stamps.return_value = {3: {'ID': 'cc03ef'}, 1: {'ID': '9o71lx'}}

            ret = t.cl.assigned

            t.assertEqual(ret, [below])

    @patch(f'{SRC}.TaskId', autospec=True)
    @patch.object(CompletionLines, 'ancestries', new_callable=PropertyMock)
    def test__task_ids(
        t,
        ancestries: PropertyMock,
        task_id: MagicMock,
    ) -> None:
        ancestries.return_value = [
            ancestry_of(t.parent, t.child),
            ancestry_of(t.parent),
        ]
        task_id.side_effect = [sentinel.below, sentinel.top]

        # Two reads: a new id must name one task.
        ret = t.cl._task_ids
        again = t.cl._task_ids

        t.assertEqual(task_id.call_args_list, [call(t.child), call(t.parent)])
        t.assertEqual(
            [*ret.items()],
            [(3, sentinel.below), (1, sentinel.top)],
        )
        t.assertIs(again, ret)

    @patch(f'{SRC}.next_due', autospec=True)
    @patch.object(CompletionLines, 'recurrence', new_callable=PropertyMock)
    def test_rescheduled(
        t,
        recurrence: PropertyMock,
        next_due: MagicMock,
    ) -> None:
        t.parent.fields = {'P': '3', 'REPEAT': '7d', 'ID': '9o71lx'}

        with t.subTest('a recurrence that repeats, against the day'):
            recurrence.return_value = t.parent

            ret = t.cl.rescheduled

            next_due.assert_called_once_with('7d', GIVEN_DAY)
            t.assertIs(ret, next_due.return_value)

        with t.subTest('none where there is no recurrence'):
            recurrence.return_value = None
            ret = t.cl.rescheduled
            t.assertIsNone(ret)

    @patch.object(CompletionLines, 'ancestries', new_callable=PropertyMock)
    def test_recurrence(t, ancestries: PropertyMock) -> None:
        with t.subTest('the last task finished, where it repeats'):
            t.child.fields = {'REPEAT': '7d'}
            ancestries.return_value = [ancestry_of(t.parent, t.child)]

            ret = t.cl.recurrence

            t.assertIs(ret, t.child)

        with t.subTest('the top-level task, where the cascade reaches it'):
            t.parent.fields = {'REPEAT': '7d'}
            ancestries.return_value = [
                ancestry_of(t.parent, t.child),
                ancestry_of(t.parent),
            ]

            ret = t.cl.recurrence

            t.assertIs(ret, t.parent)

        with t.subTest('none where the last task finished does not repeat'):
            t.parent.fields = {'P': '4'}
            ret = t.cl.recurrence
            t.assertIsNone(ret)

        with t.subTest('none for a scratch, which reschedules nothing'):
            ancestries.return_value = [ancestry_of(t.parent, t.child)]
            t.cl.scratched = True

            ret = t.cl.recurrence

            t.assertIsNone(ret)

    def test_root(t) -> None:
        ret = t.cl.root
        t.assertIs(ret, t.parent)

    @patch(f'{SRC}.Ancestry', autospec=True)
    @patch.object(CompletionLines, '_still_open', new_callable=PropertyMock)
    def test_ancestries(
        t,
        still_open: PropertyMock,
        ancestry: MagicMock,
    ) -> None:
        below = grandchild_node()
        t.cl.ancestry = [t.parent, t.child, below]
        # Each ancestry stands in as the tuple of the tasks it holds.
        ancestry.side_effect = tuple

        cases = {
            'each task above open: the named task alone': (
                2,
                [(t.parent, t.child, below)],
            ),
            'its parent finished too': (
                1,
                [(t.parent, t.child, below), (t.parent, t.child)],
            ),
            'every task finished, deepest first': (
                0,
                [(t.parent, t.child, below), (t.parent, t.child), (t.parent,)],
            ),
        }
        for name, (count, expected) in cases.items():
            with t.subTest(name):
                still_open.return_value = count
                ret = t.cl.ancestries
                t.assertEqual(ret, expected)

    @patch.object(CompletionLines, '_stops', new_callable=PropertyMock)
    def test_still_open(t, stops: PropertyMock) -> None:
        cases = {
            'no stop: every task above finishes': ([], 0),
            'a stop at the top task: it stays open': ([0], 1),
            'the deepest stop: it and each task above stay open': ([0, 1], 2),
        }
        for name, (found, expected) in cases.items():
            with t.subTest(name):
                stops.return_value = found
                ret = t.cl._still_open
                t.assertEqual(ret, expected)

        with t.subTest('a scratch: each task above stays open, unread'):
            stops.reset_mock()
            t.cl.scratched = True

            ret = t.cl._still_open

            stops.assert_not_called()
            t.assertEqual(ret, 1)

    def test_stops(t) -> None:
        below = grandchild_node()
        t.child.children = [below]
        t.cl.ancestry = [t.parent, t.child, below]

        with t.subTest('every parent finished: no stop'):
            ret = t.cl._stops
            t.assertEqual(ret, [])

        with t.subTest('an open sibling stops the cascade at its parent'):
            t.parent.children[1].done = False
            ret = t.cl._stops
            t.assertEqual(ret, [0])

        with t.subTest('a repeating task finishes no parent'):
            t.parent.children[1].done = True
            below.fields = {'REPEAT': '7d'}
            ret = t.cl._stops
            t.assertEqual(ret, [1])

        with t.subTest('and a cascade ends at a repeating parent'):
            below.fields = {'LOE': '1'}
            t.child.fields = {'REPEAT': '7d'}
            ret = t.cl._stops
            t.assertEqual(ret, [0])

        with t.subTest('two open siblings: a stop at each parent'):
            t.child.fields = {'LOE': '1'}
            t.child.children = [below, grandchild_node()]
            t.parent.children[1].done = False

            ret = t.cl._stops

            t.assertEqual(ret, [0, 1])


class TaskCompletionTests(TestCase):
    """Unit tests for battodo.mutate.TaskCompletion."""

    def setUp(t) -> None:
        t.node = parent_node()
        t.tc = TaskCompletion(
            ancestry_of(t.node, path='a path'),
            '9o71lx',
            {},
            GIVEN_DAY,
            'a-list',
            # Default: attrs=None,
            # Default: scratched=False,
        )

    @patch(f'{SRC}.TaskEvent', autospec=True)
    @patch.object(TaskCompletion, '_delta', new_callable=PropertyMock)
    @patch.object(TaskCompletion, '_event_type', new_callable=PropertyMock)
    def test_event(
        t,
        event_type: PropertyMock,
        delta: PropertyMock,
        task_event: MagicMock,
    ) -> None:
        event_type.return_value = 'an event type'
        delta.return_value = sentinel.delta
        t.tc._attrs = {'cost': '45.00'}

        ret = t.tc.event

        # The close of a top-level task records its path too.
        task_event.assert_called_once_with(
            'an event type',
            '9o71lx',
            t.node,
            'a-list',
            delta=sentinel.delta,
            path='a path',
            attrs={'cost': '45.00'},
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
        with t.subTest('a task that gains no field: nothing'):
            ret = t.tc._gained
            t.assertEqual(ret, {})

        with t.subTest('each field the task gains, against its own'):
            t.node.fields['DUE'] = '2026-08-05'
            t.node.fields['ADDED'] = '2026-07-06'
            t.tc._recurrence_fields = {
                'DUE': '2026-08-15',
                'ADDED': '2026-08-01',
            }

            ret = t.tc._gained

            # The delta keeps the order of the fields.
            t.assertEqual(
                [*ret.items()],
                [
                    ('DUE', ['2026-08-05', '2026-08-15']),
                    ('ADDED', ['2026-07-06', '2026-08-01']),
                ],
            )

        with t.subTest('a field the task does not carry stands against None'):
            t.tc._ancestry = ancestry_of(t.node, child_node())
            t.tc._recurrence_fields = {'DUE': '2026-08-15'}

            ret = t.tc._gained

            t.assertEqual(ret, {'DUE': [None, '2026-08-15']})
