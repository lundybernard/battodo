from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    ANOTHER_PATH,
    LIST_PATH,
    TODAY,
    a_source,
    bare_node,
)
from ..backfill import Backfill, Event, ListBackfill, TaskNode

SRC = 'battodo.mutate.backfill'


class BackfillTests(TestCase):
    """Unit tests for battodo.mutate.Backfill."""

    def setUp(t) -> None:
        t.source = Mock(spec=['lists'])
        t.bf = Backfill(t.source, TODAY)

    def test_write(t) -> None:
        lists = MagicMock(spec=['first', 'second'])
        lists.first = MagicMock(spec=['refuse_changed', 'write'])
        lists.second = MagicMock(spec=['refuse_changed', 'write'])
        t.bf.lists = [lists.first, lists.second]

        t.bf.write()

        # Every list is checked before the first one writes itself.
        t.assertEqual(
            lists.mock_calls,
            [
                call.first.refuse_changed(),
                call.second.refuse_changed(),
                call.first.write(),
                call.second.write(),
            ],
        )

    @patch(f'{SRC}.ListBackfill', autospec=True)
    def test_lists(t, list_backfill: MagicMock) -> None:
        t.source.lists = [
            Mock(spec=['path'], path=path)
            for path in (ANOTHER_PATH, LIST_PATH)
        ]
        dated = MagicMock(spec=['tasks'])
        dated.tasks = []
        undated = MagicMock(spec=['tasks'])
        undated.tasks = [bare_node()]
        list_backfill.side_effect = [dated, undated]

        # Two reads: the write changes the lists the report reads after.
        # Each discovered list, read on the day; only one has a task.
        ret = t.bf.lists
        t.assertEqual(
            list_backfill.call_args_list,
            [
                call(t.source, ANOTHER_PATH, TODAY),
                call(t.source, LIST_PATH, TODAY),
            ],
        )
        t.assertEqual(ret, [undated])

        again = t.bf.lists
        t.assertIs(again, ret)


class ListBackfillTests(TestCase):
    """Unit tests for battodo.mutate.backfill.ListBackfill."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)
        t.source = a_source()
        t.lb = ListBackfill(t.source, t.path, TODAY)

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_refuse_changed(t, changeset: MagicMock) -> None:
        t.lb.refuse_changed()

        changeset.from_mutation.assert_called_once_with(t.lb)
        refuse_changed = changeset.from_mutation.return_value.refuse_changed
        refuse_changed.assert_called_once_with()

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.lb.write()
        changeset.from_mutation.assert_called_once_with(t.lb)
        changeset.from_mutation.return_value.write.assert_called_once_with()

    @patch.object(ListBackfill, 'text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock) -> None:
        text.return_value = sentinel.text
        ret = t.lb.lists
        t.assertEqual(ret, {t.path: sentinel.text})

    def test_lists_read(t) -> None:
        t.lb.parsed = MagicMock(spec=['text'])
        ret = t.lb.lists_read
        t.assertEqual(ret, {t.path: t.lb.parsed.text})

    def test_source(t) -> None:
        ret = t.lb.source
        t.assertIs(ret, t.path.parent)

    @patch.object(ListBackfill, 'document', new_callable=PropertyMock)
    def test_text(t, document: PropertyMock) -> None:
        document.return_value = MagicMock(spec=['text'])
        ret = t.lb.text
        t.assertIs(ret, document.return_value.text)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    @patch.object(ListBackfill, 'stamps', new_callable=PropertyMock)
    def test_document(
        t,
        stamps: PropertyMock,
        todo_document: MagicMock,
    ) -> None:
        t.lb.parsed = MagicMock(spec=['text'])
        stamps.return_value = {
            2: {'ADDED': '2026-08-08', 'ID': 'zz01ab'},
            4: {'ADDED': '2026-08-08'},
        }
        doc = todo_document.return_value

        ret = t.lb.document

        todo_document.assert_called_once_with(t.lb.parsed.text)
        t.assertEqual(
            doc.method_calls,
            [
                call.set_fields(2, {'ADDED': '2026-08-08', 'ID': 'zz01ab'}),
                call.set_fields(4, {'ADDED': '2026-08-08'}),
            ],
        )
        t.assertIs(ret, doc)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    def test_parsed(t, todo_document: MagicMock) -> None:
        # Two reads: one read of the file answers every property.
        ret = t.lb.parsed
        todo_document.assert_called_once_with(t.path.read_text.return_value)
        t.assertIs(ret, todo_document.return_value)

        again = t.lb.parsed
        t.assertIs(again, ret)
        t.path.read_text.assert_called_once_with()

    @patch.object(ListBackfill, 'tasks', new_callable=PropertyMock)
    def test_stamps(t, tasks: PropertyMock) -> None:
        tasks.return_value = [bare_node(), undated_due_node()]
        t.lb.ids = {1: 'zz01ab', 6: 'ud05ef'}

        ret = t.lb.stamps

        # The add date on each; an id only where the task has none.
        t.assertEqual(
            ret,
            {
                1: {'ADDED': '2026-08-08', 'ID': 'zz01ab'},
                6: {'ADDED': '2026-08-08'},
            },
        )

    def test_tasks(t) -> None:
        undated = MagicMock(spec=['needs_added'], needs_added=True)
        dated = MagicMock(spec=['needs_added'], needs_added=False)
        t.lb.parsed = MagicMock(spec=['tasks'])
        t.lb.parsed.tasks = [undated, dated]

        ret = t.lb.tasks

        # The tasks that take an add date, in file order.
        t.assertEqual(ret, [undated])

    @patch.object(ListBackfill, 'tasks', new_callable=PropertyMock)
    def test_ids(t, tasks: PropertyMock) -> None:
        # Two reads: an id drawn at random must name one task.
        tasks.return_value = [bare_node(), undated_due_node()]
        t.source.draw_task_id.return_value = 'zz01ab'

        ret = t.lb.ids
        t.assertEqual(ret, {1: 'zz01ab', 6: 'ud05ef'})

        again = t.lb.ids
        t.assertIs(again, ret)
        t.source.draw_task_id.assert_called_once_with()

    def test_entries(t) -> None:
        ret = t.lb.entries
        # A backfill logs no completed-log record.
        t.assertEqual(ret, [])

    @patch.object(ListBackfill, '_snapshots', new_callable=PropertyMock)
    @patch.object(ListBackfill, '_streams', new_callable=PropertyMock)
    def test_events(t, streams: PropertyMock, snapshots: PropertyMock) -> None:
        streams.return_value = ['task/zz01ab']
        snapshots.return_value = [sentinel.snapshot]

        ret = t.lb.events

        # The date is the migration's: a replay must not read it as an
        # observed fact.
        t.assertEqual(
            ret,
            [
                Event(
                    'TaskAdded',
                    'task/zz01ab',
                    {
                        'delta': {'ADDED': [None, '2026-08-08']},
                        'snapshot': sentinel.snapshot,
                        'backfilled': True,
                    },
                )
            ],
        )

    def test_delta(t) -> None:
        ret = t.lb._delta
        # No add date before, the migration's after.
        t.assertEqual(ret, {'ADDED': [None, '2026-08-08']})

    @patch.object(ListBackfill, 'tasks', new_callable=PropertyMock)
    def test_streams(t, tasks: PropertyMock) -> None:
        tasks.return_value = [bare_node(), undated_due_node()]
        t.lb.ids = {1: 'zz01ab', 6: 'ud05ef'}

        ret = t.lb._streams

        t.assertEqual(ret, ['task/zz01ab', 'task/ud05ef'])

    @patch.object(TaskNode, 'listed_snapshot', autospec=True)
    @patch.object(ListBackfill, 'tasks', new_callable=PropertyMock)
    def test_snapshots(t, tasks: PropertyMock, snapshot: MagicMock) -> None:
        tasks.return_value = [bare_node()]
        snapshot.return_value = sentinel.snapshot
        t.path.stem = 'a-list'

        ret = t.lb._snapshots

        snapshot.assert_called_once_with(tasks.return_value[0], 'a-list')
        t.assertEqual(ret, [sentinel.snapshot])


def undated_due_node() -> TaskNode:
    """A top-level task with an id and a due date, but no add date."""
    return TaskNode(
        raw_index=6,
        indent=0,
        done=False,
        title='A task due soon',
        fields={'P': '1', 'DUE': '2026-08-20', 'ID': 'ud05ef'},
    )
