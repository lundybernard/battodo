from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import TODAY, a_source, bare_node
from ..backfill import Backfill, Event, ListBackfill, TaskNode

SRC = 'battodo.mutate.backfill'


class BackfillTests(TestCase):
    """Unit tests for battodo.mutate.Backfill."""

    def setUp(t) -> None:
        t.source = Mock(spec=['lists', 'imported', 'path'], imported=False)
        t.bf = Backfill(t.source, TODAY)

    @patch.object(Backfill, '_changeset', new_callable=PropertyMock)
    def test_write(t, changeset: PropertyMock) -> None:
        write = MagicMock(spec=[])
        changeset.return_value = Mock(spec=['write'], write=write)
        lists = MagicMock(spec=['first', 'second'])
        lists.first = MagicMock(spec=['refuse_changed', 'write'])
        lists.second = MagicMock(spec=['refuse_changed', 'write'])
        t.bf._lists = [lists.first, lists.second]

        with t.subTest('no import: each list is a write of its own'):
            t.bf.write(sentinel.author)

            # Every list is checked before the first one writes itself.
            t.assertEqual(
                lists.mock_calls,
                [
                    call.first.refuse_changed(),
                    call.second.refuse_changed(),
                    call.first.write(sentinel.author),
                    call.second.write(sentinel.author),
                ],
            )
            write.assert_not_called()
            t.assertEqual(t.bf.warnings, ())

        with t.subTest('an import: one write for every list'):
            lists.reset_mock()
            t.source.imported = True

            t.bf.write(sentinel.author)

            write.assert_called_once_with(sentinel.author)
            t.assertEqual(lists.mock_calls, [])
            t.assertIs(t.bf.warnings, write.return_value)

        with t.subTest('an import, and no task to stamp: no write'):
            write.reset_mock()
            t.bf._lists = []

            t.bf.write(sentinel.author)

            write.assert_not_called()

    @patch(f'{SRC}.Changeset', autospec=True)
    def test__changeset(t, changeset: MagicMock) -> None:
        paths = [Path('/a-source/a-list.md'), Path('/a-source/b-list.md')]
        t.bf._lists = [
            Mock(
                spec=['path', 'text', 'lists_read', 'events'],
                path=path,
                text=f'{path.stem} as written',
                lists_read={path: f'{path.stem} as read'},
                events=[f'an event of {path.stem}'],
            )
            for path in paths
        ]

        ret = t.bf._changeset

        t.assertIs(ret, changeset.return_value)
        changeset.assert_called_once_with(
            {paths[0]: 'a-list as written', paths[1]: 'b-list as written'},
            ['an event of a-list', 'an event of b-list'],
            paths[0],
            t.source.path,
            {paths[0]: 'a-list as read', paths[1]: 'b-list as read'},
        )

    @patch(f'{SRC}.ListBackfill', autospec=True)
    def test__lists(t, list_backfill: MagicMock) -> None:
        t.source.lists = [sentinel.a_list, sentinel.another_list]
        dated = MagicMock(spec=['tasks'])
        dated.tasks = []
        undated = MagicMock(spec=['tasks'])
        undated.tasks = [bare_node()]
        list_backfill.side_effect = [dated, undated]

        # Two reads: the write changes the lists `stamped` reads after.
        # Each discovered list, read on the day; only one has a task.
        ret = t.bf._lists
        t.assertEqual(
            list_backfill.call_args_list,
            [
                call(t.source, sentinel.a_list, TODAY),
                call(t.source, sentinel.another_list, TODAY),
            ],
        )
        t.assertEqual(ret, [undated])

        again = t.bf._lists
        t.assertIs(again, ret)

    def test_stamped(t) -> None:
        t.bf._lists = [
            Mock(spec=['path', 'tasks'], path=Path(name), tasks=tasks)
            for name, tasks in (
                ('/a-source/a-list.md', [sentinel.task, sentinel.another]),
                ('/a-source/b-list.md', [sentinel.task]),
            )
        ]

        ret = t.bf.stamped

        t.assertEqual(ret, {'a-list.md': 2, 'b-list.md': 1})


class ListBackfillTests(TestCase):
    """Unit tests for battodo.mutate.backfill.ListBackfill."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)
        t.todo = Mock(spec=['path', 'text', 'document'], path=t.path)
        t.source = a_source()
        t.lb = ListBackfill(t.source, t.todo, TODAY)

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_refuse_changed(t, changeset: MagicMock) -> None:
        t.lb.refuse_changed()

        changeset.from_mutation.assert_called_once_with(t.lb)
        refuse_changed = changeset.from_mutation.return_value.refuse_changed
        refuse_changed.assert_called_once_with()

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.lb.write(sentinel.author)
        changeset.from_mutation.assert_called_once_with(t.lb)
        write = changeset.from_mutation.return_value.write
        write.assert_called_once_with(sentinel.author)

    @patch.object(ListBackfill, 'text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock) -> None:
        text.return_value = sentinel.text
        ret = t.lb.lists
        t.assertEqual(ret, {t.path: sentinel.text})

    def test_lists_read(t) -> None:
        ret = t.lb.lists_read
        t.assertEqual(ret, {t.path: t.todo.text})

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
        stamps.return_value = {
            2: {'ADDED': '2026-08-08', 'ID': 'zz01ab'},
            4: {'ADDED': '2026-08-08'},
        }
        doc = todo_document.return_value

        ret = t.lb.document

        # A document of its own: the edit leaves the one of the list as read.
        todo_document.assert_called_once_with(t.todo.text)
        t.assertEqual(
            doc.method_calls,
            [
                call.set_fields(2, {'ADDED': '2026-08-08', 'ID': 'zz01ab'}),
                call.set_fields(4, {'ADDED': '2026-08-08'}),
            ],
        )
        t.assertIs(ret, doc)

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
        t.todo.document = Mock(spec=['tasks'], tasks=[undated, dated])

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
        t.path.name = 'a-list.md'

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
                    'a-list.md',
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
