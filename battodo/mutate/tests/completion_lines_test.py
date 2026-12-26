from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    GIVEN_DAY,
    ancestry_of,
    child_node,
    done_child_node,
    grandchild_node,
    parent_node,
)
from ..completion import CompletionLines

SRC = 'battodo.mutate.completion'


class CompletionLinesTests(TestCase):
    """Unit tests for battodo.mutate.completion.CompletionLines."""

    def setUp(t) -> None:
        t.child = child_node()
        t.parent = parent_node()
        t.parent.children = [t.child, done_child_node()]
        t.cl = CompletionLines(sentinel.source, [t.parent, t.child], GIVEN_DAY)

    @patch.object(CompletionLines, '_kept', new_callable=PropertyMock)
    @patch.object(CompletionLines, 'ids', new_callable=PropertyMock)
    @patch.object(CompletionLines, 'gained', autospec=True)
    def test_stamps(
        t,
        gained: MagicMock,
        ids: PropertyMock,
        kept: PropertyMock,
    ) -> None:
        ids.return_value = {5: 'gc05ab', 3: 'zz01ab', 1: '1t01ab'}

        with t.subTest('each kept line: the fields it gains, then its id'):
            kept.return_value = [
                ancestry_of(t.parent, t.child),
                ancestry_of(t.parent),
            ]
            gained.side_effect = [{}, {'DUE': 'a day', 'ADDED': 'its day'}]

            ret = t.cl.stamps

            t.assertEqual(
                gained.call_args_list,
                [call(t.cl, t.child), call(t.cl, t.parent)],
            )
            t.assertEqual([*ret], [3, 1])
            t.assertEqual([*ret[3].items()], [('ID', 'zz01ab')])
            # The line takes its new fields in this order.
            t.assertEqual(
                [*ret[1].items()],
                [('DUE', 'a day'), ('ADDED', 'its day'), ('ID', '1t01ab')],
            )

        with t.subTest('a block that goes: nothing'):
            gained.reset_mock()
            kept.reset_mock()
            kept.return_value = []

            ret = t.cl.stamps

            t.assertEqual(ret, {})

    @patch(f'{SRC}.next_due', autospec=True)
    @patch.object(CompletionLines, '_root_done', new_callable=PropertyMock)
    @patch.object(CompletionLines, '_recurrence', new_callable=PropertyMock)
    def test_gained(
        t,
        recurrence: PropertyMock,
        root_done: PropertyMock,
        next_due: MagicMock,
    ) -> None:
        t.parent.fields = {'P': '3', 'REPEAT': '7d', 'ID': 'ta01ab'}
        t.child.fields = {'REPEAT': '3d'}
        next_due.return_value = date(2026, 8, 15)

        with t.subTest('a top-level recurrence: its next due date, its day'):
            recurrence.return_value = t.parent
            root_done.return_value = True

            ret = t.cl.gained(t.parent)

            next_due.assert_called_once_with('7d', GIVEN_DAY)
            # The line and the delta take the fields in this order.
            t.assertEqual(
                [*ret.items()],
                [('DUE', '2026-08-15'), ('ADDED', '2026-08-01')],
            )

        with t.subTest('a recurrence with a DUE: next due from the close'):
            next_due.reset_mock()
            recurrence.reset_mock()
            root_done.reset_mock()
            t.parent.fields = {'REPEAT': '7d', 'DUE': '2026-07-25'}

            ret = t.cl.gained(t.parent)

            next_due.assert_called_once_with('7d', GIVEN_DAY)
            t.assertEqual(ret, {'DUE': '2026-08-15', 'ADDED': '2026-08-01'})

        with t.subTest('a task that is not the recurrence: nothing'):
            next_due.reset_mock()
            recurrence.reset_mock()

            ret = t.cl.gained(t.child)

            t.assertEqual(ret, {})

        with t.subTest('a repeating subtask: its next due date alone'):
            next_due.reset_mock()
            recurrence.reset_mock()
            root_done.reset_mock()
            recurrence.return_value = t.child
            root_done.return_value = False

            ret = t.cl.gained(t.child)

            next_due.assert_called_once_with('3d', GIVEN_DAY)
            t.assertEqual(ret, {'DUE': '2026-08-15'})

        with t.subTest('a close without a recurrence: nothing'):
            next_due.reset_mock()
            recurrence.reset_mock()
            recurrence.return_value = None

            ret = t.cl.gained(t.child)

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
            dropped.reset_mock()
            dropped.return_value = {3, 4, 5}

            ret = t.cl._kept

            t.assertEqual(ret, [top])

        with t.subTest('a block that goes: none'):
            dropped.reset_mock()
            dropped.return_value = {1, 2, 3, 4, 5}

            ret = t.cl._kept

            t.assertEqual(ret, [])

    @patch.object(CompletionLines, '_recurrence', new_callable=PropertyMock)
    @patch.object(CompletionLines, '_root_done', new_callable=PropertyMock)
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
            root_done.reset_mock()
            recurrence.reset_mock()
            root_done.return_value = True

            ret = t.cl.dropped

            t.assertEqual(ret, {1, 2, 3, 4})

        with t.subTest('a recurrence: its children, not it or its notes'):
            recurrence.reset_mock()
            recurrence.return_value = t.parent

            ret = t.cl.dropped

            t.assertEqual(ret, {3, 4})

        with t.subTest('a repeating subtask: its children'):
            root_done.reset_mock()
            recurrence.reset_mock()
            root_done.return_value = False
            step = child_node()
            step.children = [grandchild_node()]
            recurrence.return_value = step

            ret = t.cl.dropped

            t.assertEqual(ret, {5})

        with t.subTest('a scratch: the block of the named task'):
            recurrence.reset_mock()
            recurrence.return_value = None
            t.cl._scratched = True

            ret = t.cl.dropped

            t.assertEqual(ret, {3})

    @patch.object(CompletionLines, 'ancestries', new_callable=PropertyMock)
    def test__root_done(t, ancestries: PropertyMock) -> None:
        with t.subTest('a cascade that ends below the top level'):
            ancestries.return_value = [ancestry_of(t.parent, t.child)]
            ret = t.cl._root_done
            t.assertFalse(ret)

        with t.subTest('one that reaches it'):
            ancestries.reset_mock()
            ancestries.return_value = [
                ancestry_of(t.parent, t.child),
                ancestry_of(t.parent),
            ]

            ret = t.cl._root_done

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
            stamps.return_value = {3: {'ID': 'cc03ef'}, 1: {'ID': 'ta01ab'}}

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

        t.assertEqual(
            task_id.call_args_list,
            [call(sentinel.source, t.child), call(sentinel.source, t.parent)],
        )
        t.assertEqual(
            [*ret.items()],
            [(3, sentinel.below), (1, sentinel.top)],
        )
        t.assertIs(again, ret)

    @patch.object(CompletionLines, 'ancestries', new_callable=PropertyMock)
    def test__recurrence(t, ancestries: PropertyMock) -> None:
        with t.subTest('the last task finished, where it repeats'):
            t.child.fields = {'REPEAT': '7d'}
            ancestries.return_value = [ancestry_of(t.parent, t.child)]

            ret = t.cl._recurrence

            t.assertIs(ret, t.child)

        with t.subTest('the top-level task, where the cascade reaches it'):
            ancestries.reset_mock()
            t.parent.fields = {'REPEAT': '7d'}
            ancestries.return_value = [
                ancestry_of(t.parent, t.child),
                ancestry_of(t.parent),
            ]

            ret = t.cl._recurrence

            t.assertIs(ret, t.parent)

        with t.subTest('none where the last task finished does not repeat'):
            ancestries.reset_mock()
            t.parent.fields = {'P': '4'}

            ret = t.cl._recurrence

            t.assertIsNone(ret)

        with t.subTest('none for a scratch, which reschedules nothing'):
            ancestries.reset_mock()
            ancestries.return_value = [ancestry_of(t.parent, t.child)]
            t.cl._scratched = True

            ret = t.cl._recurrence

            t.assertIsNone(ret)

    @patch(f'{SRC}.Ancestry', autospec=True)
    @patch.object(CompletionLines, '_still_open', new_callable=PropertyMock)
    def test_ancestries(
        t,
        still_open: PropertyMock,
        ancestry: MagicMock,
    ) -> None:
        below = grandchild_node()
        t.cl._ancestry = [t.parent, t.child, below]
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
                still_open.reset_mock()
                still_open.return_value = count

                ret = t.cl.ancestries

                t.assertEqual(ret, expected)

    @patch.object(CompletionLines, '_stops', new_callable=PropertyMock)
    def test__still_open(t, stops: PropertyMock) -> None:
        cases = {
            'no stop: every task above finishes': ([], 0),
            'a stop at the top task: it stays open': ([0], 1),
            'the deepest stop: it and each task above stay open': ([0, 1], 2),
        }
        for name, (found, expected) in cases.items():
            with t.subTest(name):
                stops.reset_mock()
                stops.return_value = found

                ret = t.cl._still_open

                t.assertEqual(ret, expected)

        with t.subTest('a scratch: each task above stays open, unread'):
            stops.reset_mock()
            t.cl._scratched = True

            ret = t.cl._still_open

            stops.assert_not_called()
            t.assertEqual(ret, 1)

    def test__stops(t) -> None:
        below = grandchild_node()
        t.child.children = [below]
        t.cl._ancestry = [t.parent, t.child, below]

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
