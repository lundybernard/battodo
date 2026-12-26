from datetime import UTC, datetime
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..projection import (
    ListState,
    Projection,
    SourceState,
    TaskChange,
    TaskState,
)

SRC = 'battodo.projection'


class ProjectionTests(TestCase):
    """Unit tests for battodo.projection.Projection."""

    def setUp(t) -> None:
        t.projection = Projection([])

    @patch(f'{SRC}.SourceState', autospec=True)
    @patch.object(Projection, '_changes', new_callable=PropertyMock)
    def test_lists(t, changes: PropertyMock, source_state: MagicMock) -> None:
        changes.return_value = [sentinel.first, sentinel.last]
        state = source_state.return_value
        state.lists = sentinel.lists

        ret = t.projection.lists
        again = t.projection.lists

        t.assertIs(ret, sentinel.lists)
        t.assertIs(again, sentinel.lists)
        # One replay answers both reads.
        t.assertEqual(
            state.apply.call_args_list,
            [call(sentinel.first), call(sentinel.last)],
        )

    @patch.object(Projection, '_own_changes', new_callable=PropertyMock)
    def test__changes(t, own_changes: PropertyMock) -> None:
        late = Mock(spec=['key'], key=(2, 'aa'))
        early = Mock(spec=['key'], key=(1, 'zz'))
        tied = Mock(spec=['key'], key=(1, 'yy'))
        own_changes.return_value = [late, early, tied]

        ret = t.projection._changes

        t.assertEqual(ret, [tied, early, late])

    @patch(f'{SRC}.TaskChange', autospec=True)
    @patch.object(Projection, '_events', new_callable=PropertyMock)
    def test__own_changes(
        t, events: PropertyMock, task_change: MagicMock
    ) -> None:
        own = Mock(spec=['own'], own=True)
        child_close = Mock(spec=['own'], own=False)
        events.return_value = [child_close, own]

        ret = t.projection._own_changes

        t.assertEqual(ret, [task_change.return_value])
        task_change.assert_called_once_with(own)

    @patch(f'{SRC}.JournalEvent', autospec=True)
    def test__events(t, journal_event: MagicMock) -> None:
        t.projection._raw_events = [sentinel.first_raw, sentinel.last_raw]
        journal_event.side_effect = [sentinel.first, sentinel.last]

        ret = t.projection._events

        t.assertEqual(ret, [sentinel.first, sentinel.last])
        t.assertEqual(
            journal_event.call_args_list,
            [call(sentinel.first_raw), call(sentinel.last_raw)],
        )


def a_change(kind: str = 'TaskUpdated', **values: Any) -> Mock:
    """A stand-in for the change of one event on the stream `ab12cd`."""
    change = Mock(spec=['event', 'task_id', 'list_name', 'delta', 'moves'])
    change.event = Mock(
        spec=['kind', 'snapshot', 'parent_id', 'closes', 'reopen']
    )
    change.event.kind, change.event.parent_id = kind, None
    change.event.snapshot, change.event.reopen = sentinel.snapshot, False
    change.task_id, change.list_name = 'ab12cd', 'a-list'
    change.delta, change.moves = sentinel.delta, False
    change.configure_mock(**values)
    return change


class SourceStateTests(TestCase):
    """Unit tests for battodo.projection.SourceState."""

    def setUp(t) -> None:
        t.ss = SourceState()
        t.a_list = Mock(spec=ListState)
        t.task = Mock(spec=TaskState)

    def test_apply(t) -> None:
        methods = {
            'ListImported': '_import_list',
            'ListUpdated': '_update_list',
            'TaskAdded': '_update',
            'TaskUpdated': '_update',
            'TaskCompleted': '_complete',
            'TaskScratched': '_scratch',
        }
        for kind, name in methods.items():
            with (
                t.subTest(f'{kind} reaches {name}'),
                patch.object(SourceState, name, autospec=True) as method,
            ):
                change = a_change(kind)
                t.ss.apply(change)
                method.assert_called_once_with(t.ss, change)

        for kind in ('TaskAnnotated', 'TaskBumped'):
            with t.subTest(f'{kind} changes no state'):
                t.ss._tasks = {'ab12cd': t.task}
                t.ss.apply(a_change(kind))
                t.assertEqual(t.task.mock_calls, [])

    @patch(f'{SRC}.ListState', autospec=True)
    @patch.object(SourceState, '_forget', autospec=True)
    def test__import_list(t, forget: MagicMock, list_state: MagicMock) -> None:
        first = Mock(spec=['by_id'], by_id={'aa': sentinel.aa})
        last = Mock(
            spec=['by_id'], by_id={'bb': sentinel.bb, 'cc': sentinel.cc}
        )
        imported = Mock(spec=['name', 'children'], children=[first, last])
        imported.name = 'a-list'
        list_state.from_snapshot.return_value = imported
        t.ss.lists = {'a-list': sentinel.old, 'other': sentinel.other}

        t.ss._import_list(a_change('ListImported'))

        list_state.from_snapshot.assert_called_once_with(sentinel.snapshot)
        forget.assert_called_once_with(t.ss, 'a-list')
        t.assertEqual(
            t.ss.lists, {'a-list': imported, 'other': sentinel.other}
        )
        t.assertEqual(
            t.ss._tasks,
            {'aa': sentinel.aa, 'bb': sentinel.bb, 'cc': sentinel.cc},
        )

    def test__forget(t) -> None:
        kept = Mock(spec=['home_list'])
        kept.home_list = ListState('other', ['## Open'], [])
        gone = Mock(spec=['home_list'])
        gone.home_list = ListState('a-list', ['## Open'], [])
        t.ss._tasks = {'aa': gone, 'bb': kept}

        t.ss._forget('a-list')

        t.assertEqual(t.ss._tasks, {'bb': kept})

    def test__update_list(t) -> None:
        change = a_change('ListUpdated')
        change.event.snapshot = {'name': 'a-list'}

        with t.subTest('no effect on a list with no import'):
            t.ss._update_list(change)
            t.assertEqual(t.ss.lists, {})

        with t.subTest('the list takes the changes of the event'):
            t.ss.lists = {'other': sentinel.other, 'a-list': t.a_list}
            t.ss._update_list(change)
            t.a_list.edit.assert_called_once_with(sentinel.delta)

    @patch.object(SourceState, '_task', autospec=True)
    def test__update(t, task: MagicMock) -> None:
        change = a_change()

        with t.subTest('no effect in a list with no import'):
            task.return_value = None
            t.ss._update(change)
            t.assertEqual(t.ss.lists, {})

        with t.subTest('the task takes the changes of the event'):
            task.return_value = t.task

            t.ss._update(change)

            task.assert_called_with(t.ss, change)
            t.assertEqual(
                t.task.mock_calls,
                [
                    call.edit(sentinel.delta),
                    call.identify('ab12cd'),
                ],
            )

        with t.subTest('a task that moves goes to the list of the event'):
            t.task.reset_mock()
            t.ss.lists = {'a-list': t.a_list}
            change.moves = True

            t.ss._update(change)

            t.task.move.assert_called_once_with(t.a_list)

        with t.subTest('a task that opens goes to its new list first'):
            t.task.reset_mock()
            change.event.reopen = True

            t.ss._update(change)

            t.assertEqual(
                t.task.mock_calls[-2:],
                [call.move(t.a_list), call.reopen()],
            )

    @patch(f'{SRC}.TaskState', autospec=True)
    @patch.object(SourceState, '_home', autospec=True)
    def test__start(t, home: MagicMock, task_state: MagicMock) -> None:
        task_state.from_snapshot.return_value = t.task
        change = a_change()

        with t.subTest('no task starts in a list with no import'):
            home.return_value = None
            t.ss._start(change)
            t.assertEqual(t.ss._tasks, {})

        with t.subTest('a task goes last in its home, known with its block'):
            home.return_value = t.a_list
            t.task.by_id, t.task.done = {'bb': sentinel.child}, False

            t.ss._start(change)

            home.assert_called_with(t.ss, change)
            task_state.from_snapshot.assert_called_once_with(
                sentinel.snapshot, t.a_list
            )
            t.a_list.take.assert_called_once_with(t.task)
            t.assertEqual(
                t.ss._tasks, {'bb': sentinel.child, 'ab12cd': t.task}
            )

        with t.subTest('a task adopts the known tasks, before its own count'):
            t.task.reset_mock()
            t.a_list.reset_mock()
            seen: list[dict[str, Any]] = []
            t.task.adopt.side_effect = lambda known: seen.append({**known})
            t.ss._tasks = {'bb': sentinel.known}

            t.ss._start(change)

            t.assertEqual(seen, [{'bb': sentinel.known}])

        with t.subTest(
            'a closed task is known, and its home does not hold it'
        ):
            t.a_list.reset_mock()
            t.ss._tasks, t.task.done = {}, True

            t.ss._start(change)

            t.assertEqual(
                t.ss._tasks, {'bb': sentinel.child, 'ab12cd': t.task}
            )
            t.a_list.take.assert_not_called()

    @patch.object(SourceState, '_start', autospec=True)
    def test__task(t, start: MagicMock) -> None:
        change = a_change()

        with t.subTest('none where no task starts: its list has no import'):
            ret = t.ss._task(change)
            t.assertIsNone(ret)
            start.assert_called_once_with(t.ss, change)

        with t.subTest('a known task, which does not start again'):
            start.reset_mock()
            t.ss._tasks = {'ab12cd': t.task}

            ret = t.ss._task(change)

            t.assertIs(ret, t.task)
            start.assert_not_called()

    def test__list(t) -> None:
        with t.subTest('the imported list'):
            t.ss.lists = {'a-list': t.a_list}
            ret = t.ss._list('a-list')
            t.assertIs(ret, t.a_list)

        with t.subTest('a list with no import stands outside the lists'):
            ret = t.ss._list('other')

            t.assertEqual(ret.name, 'other')
            t.assertEqual(ret.header, ['## Open'])
            t.assertEqual(ret.footer, [])
            t.assertEqual(t.ss.lists, {'a-list': t.a_list})

    @patch.object(SourceState, '_task', autospec=True)
    def test__complete(t, task: MagicMock) -> None:
        change = a_change('TaskCompleted')
        change.event.closes = True

        with t.subTest('no effect in a list with no import'):
            task.return_value = None
            t.ss._complete(change)
            t.assertEqual(t.ss.lists, {})

        with t.subTest('the task is complete'):
            task.return_value = t.task

            t.ss._complete(change)

            task.assert_called_with(t.ss, change)
            t.assertEqual(t.task.mock_calls, [call.complete()])

        with t.subTest('a completion that keeps the task open reschedules it'):
            t.task.reset_mock()
            change.event.closes = False

            t.ss._complete(change)

            t.assertEqual(t.task.mock_calls, [call.reschedule(sentinel.delta)])

    @patch.object(SourceState, '_task', autospec=True)
    def test__scratch(t, task: MagicMock) -> None:
        change = a_change('TaskScratched')

        with t.subTest('no effect in a list with no import'):
            task.return_value = None
            t.ss._scratch(change)
            t.assertEqual(t.ss.lists, {})

        with t.subTest('the task is scratched'):
            task.return_value = t.task

            t.ss._scratch(change)

            task.assert_called_with(t.ss, change)
            t.assertEqual(t.task.mock_calls, [call.scratch()])

    def test__home(t) -> None:
        change = a_change()

        with t.subTest('none without an import of the list'):
            ret = t.ss._home(change)
            t.assertIsNone(ret)

        with t.subTest('the list that the event names'):
            t.ss.lists = {'other': sentinel.other, 'a-list': t.a_list}
            ret = t.ss._home(change)
            t.assertIs(ret, t.a_list)

        with t.subTest('the list where the parent is not known'):
            change.event.parent_id = 'pt01ab'
            t.ss._tasks = {'pt02cd': sentinel.other}

            ret = t.ss._home(change)

            t.assertIs(ret, t.a_list)

        with t.subTest('the parent that the event names'):
            t.ss._tasks = {'other': sentinel.other, 'pt01ab': t.task}
            ret = t.ss._home(change)
            t.assertIs(ret, t.task)


class TaskChangeTests(TestCase):
    """Unit tests for battodo.projection.TaskChange."""

    def setUp(t) -> None:
        t.event = Mock(spec=['raw', 'occurred_at', 'snapshot'])
        t.tc = TaskChange(t.event)

    def test_key(t) -> None:
        t.event.occurred_at = datetime(2026, 10, 2, 8, 30, 0, 1, tzinfo=UTC)
        t.event.raw = {'event_id': 'an-event-id'}

        ret = t.tc.key

        t.assertEqual(
            ret,
            (
                datetime(2026, 10, 2, 8, 30, 0, 1, tzinfo=UTC),
                'an-event-id',
            ),
        )

    def test_task_id(t) -> None:
        cases = {'a letter first': 'ab12cd', 'a digit first': '1b12cd'}
        for name, task_id in cases.items():
            with t.subTest(name):
                t.event.raw = {'stream_id': f'task/{task_id}'}
                ret = t.tc.task_id
                t.assertEqual(ret, task_id)

    def test_list_name(t) -> None:
        t.event.raw = {'payload': {}}

        with t.subTest('the list that the snapshot names'):
            t.event.snapshot = {'title': 'A title', 'list': 'a-list'}
            ret = t.tc.list_name
            t.assertEqual(ret, 'a-list')

        with t.subTest('empty for an old snapshot without a list'):
            t.event.snapshot = {'title': 'A title'}
            ret = t.tc.list_name
            t.assertEqual(ret, '')

        with t.subTest('the list that a move names'):
            t.event.snapshot = {'title': 'A title', 'list': 'a-list'}
            t.event.raw = {'payload': {'delta': {'list': ['a-list', 'other']}}}

            ret = t.tc.list_name

            t.assertEqual(ret, 'other')

    def test_moves(t) -> None:
        with t.subTest('an event that names a new list'):
            t.event.raw = {'payload': {'delta': {'list': ['a-list', 'other']}}}
            ret = t.tc.moves
            t.assertIs(ret, True)

        with t.subTest('an event that names none'):
            t.event.raw = {'payload': {'delta': {'P': ['3', '1']}}}
            ret = t.tc.moves
            t.assertIs(ret, False)

    def test_delta(t) -> None:
        with t.subTest('the changes that the record holds'):
            t.event.raw = {'payload': {'delta': sentinel.delta}}
            ret = t.tc.delta
            t.assertIs(ret, sentinel.delta)

        with t.subTest('none for a record without changes'):
            t.event.raw = {'payload': {}}
            ret = t.tc.delta
            t.assertEqual(ret, {})


class ListStateTests(TestCase):
    """Unit tests for battodo.projection.ListState."""

    def setUp(t) -> None:
        t.a_list = ListState('a-list', ['# A list', '## Open'], [''])

    @patch(f'{SRC}.ListHeader', autospec=True)
    def test_title(t, list_header: MagicMock) -> None:
        ret = t.a_list.title

        t.assertIs(ret, list_header.return_value.title)
        list_header.assert_called_once_with(['# A list', '## Open'])

    @patch(f'{SRC}.ListHeader', autospec=True)
    def test_edit(t, list_header: MagicMock) -> None:
        named = Mock(spec=['titled'])
        named.titled.return_value = ['# A new title']
        marked = Mock(spec=['parked', 'unparked'])
        marked.parked, marked.unparked = ['a mark'], ['no mark']
        below = Mock(spec=['unparked'], unparked=['no mark below'])
        headers = {
            '# A list': named,
            '# A new title': marked,
            '## Done': below,
        }
        list_header.side_effect = lambda lines: headers[lines[0]]
        t.a_list.footer = ['## Done']

        with t.subTest('no change'):
            t.a_list.edit({})
            t.assertEqual(t.a_list.header, ['# A list', '## Open'])
            t.assertIs(t.a_list.parked, False)

        with t.subTest('a title'):
            t.a_list.edit({'title': ['A list', 'A new title']})

            t.assertEqual(t.a_list.header, ['# A new title'])
            t.assertIs(t.a_list.parked, False)
            named.titled.assert_called_once_with('A new title')

        with t.subTest('a list that is parked'):
            t.a_list.edit({'parked': [False, True]})

            t.assertIs(t.a_list.parked, True)
            t.assertEqual(t.a_list.header, ['a mark'])
            t.assertEqual(t.a_list.footer, ['## Done'])

        with t.subTest('a list that is not parked any more'):
            t.a_list.header = ['# A new title']
            t.a_list.parked = True

            t.a_list.edit({'parked': [True, False]})

            t.assertIs(t.a_list.parked, False)
            t.assertEqual(t.a_list.header, ['no mark'])
            t.assertEqual(t.a_list.footer, ['no mark below'])

    def test_drop(t) -> None:
        t.a_list.header = ['## Open', '']
        t.a_list.children = [sentinel.first, sentinel.last]

        with t.subTest('no blank line goes while a task stays'):
            t.a_list.footer = ['', '## Done']

            t.a_list.drop(sentinel.first)

            t.assertEqual(t.a_list.children, [sentinel.last])
            t.assertEqual(t.a_list.footer, ['', '## Done'])

        with t.subTest('one of the two blank lines goes with the last task'):
            t.a_list.drop(sentinel.last)

            t.assertEqual(t.a_list.children, [])
            t.assertEqual(t.a_list.header, ['## Open', ''])
            t.assertEqual(t.a_list.footer, ['## Done'])

        with t.subTest('a line of spaces counts as a blank line'):
            t.a_list.children = [sentinel.last]
            t.a_list.header = ['## Open', ' ']
            t.a_list.footer = ['  ', '## Done']

            t.a_list.drop(sentinel.last)

            t.assertEqual(t.a_list.header, ['## Open', ' '])
            t.assertEqual(t.a_list.footer, ['## Done'])

        single = {
            'text above the task': (['## Open'], ['', '## Done']),
            'text below the task': (['## Open', ''], ['## Done']),
            'the end of the file below the task': (['## Open', ''], []),
        }
        for name, (header, footer) in single.items():
            with t.subTest(f'no blank line goes with {name}'):
                t.a_list.children = [sentinel.last]
                t.a_list.header, t.a_list.footer = [*header], [*footer]

                t.a_list.drop(sentinel.last)

                t.assertEqual(t.a_list.header, header)
                t.assertEqual(t.a_list.footer, footer)

    @patch.object(ListState, 'marked_lines', new_callable=PropertyMock)
    @patch(f'{SRC}.TaskState', autospec=True)
    def test_from_snapshot(
        t, task_state: MagicMock, marked_lines: PropertyMock
    ) -> None:
        header, footer = ['# A list', '## Open', ''], ['', '## Done']
        snapshot = {
            'name': 'a-list',
            'header': header,
            'footer': footer,
            'children': [sentinel.first, sentinel.last],
        }
        task_state.from_snapshot.side_effect = [sentinel.one, sentinel.two]

        ret = ListState.from_snapshot(snapshot)

        t.assertEqual(ret.name, 'a-list')
        t.assertEqual(ret.header, ['# A list', '## Open', ''])
        t.assertEqual(ret.footer, ['', '## Done'])
        t.assertEqual(ret.children, [sentinel.one, sentinel.two])
        t.assertEqual(
            task_state.from_snapshot.call_args_list,
            [call(sentinel.first, ret), call(sentinel.last, ret)],
        )
        # The state holds copies, so that a replay leaves the record alone.
        t.assertIsNot(ret.header, header)
        t.assertIsNot(ret.footer, footer)

        snapshot['children'] = []
        for marked, parked in ((['a mark'], True), ([], False)):
            with t.subTest('parked by a marked line', parked=parked):
                marked_lines.reset_mock()
                marked_lines.return_value = marked

                ret = ListState.from_snapshot(snapshot)

                t.assertIs(ret.parked, parked)

    @patch(f'{SRC}.ListHeader', autospec=True)
    def test_marked_lines(t, list_header: MagicMock) -> None:
        ret = t.a_list.marked_lines

        t.assertIs(ret, list_header.return_value.marked_lines)
        list_header.assert_called_once_with(['# A list', '## Open', ''])

    def test_take(t) -> None:
        with t.subTest('the first task goes under the last line with text'):
            t.a_list.header = ['# A list', '## Open', '', ' ']
            t.a_list.footer = ['## Done']

            t.a_list.take(sentinel.first)

            t.assertEqual(t.a_list.header, ['# A list', '## Open'])
            t.assertEqual(t.a_list.footer, ['', ' ', '## Done'])
            t.assertEqual(t.a_list.children, [sentinel.first])

        with t.subTest('a later task goes last, and no blank line moves'):
            t.a_list.header = ['## Open', '']
            t.a_list.footer = ['## Done']

            t.a_list.take(sentinel.last)

            t.assertEqual(t.a_list.header, ['## Open', ''])
            t.assertEqual(t.a_list.footer, ['## Done'])
            t.assertEqual(t.a_list.children, [sentinel.first, sentinel.last])


class TaskStateTests(TestCase):
    """Unit tests for battodo.projection.TaskState."""

    def setUp(t) -> None:
        t.home = Mock(spec=ListState)
        t.task = TaskState(
            title='A title',
            fields={'P': '3', 'ID': 'ab12cd'},
            description='a line',
            done=False,
            home=t.home,
            # Default: children=[],
        )
        t.home.children = [t.task]

    def test_from_snapshot(t) -> None:
        with t.subTest('an old snapshot, without description or children'):
            fields = {'ID': 'ab12cd'}
            snapshot = {'title': 'A title', 'done': True, 'fields': fields}

            ret = TaskState.from_snapshot(snapshot, t.home)

            t.assertEqual(ret.title, 'A title')
            t.assertEqual(ret.fields, {'ID': 'ab12cd'})
            t.assertIsNone(ret.description)
            t.assertIs(ret.done, True)
            t.assertIs(ret.home, t.home)
            t.assertEqual(ret.children, [])
            # A copy, so that a replay leaves the event alone.
            t.assertIsNot(ret.fields, fields)

        with t.subTest('a task with a description and a subtask'):
            snapshot = {
                'title': 'A title',
                'done': False,
                'fields': {},
                'description': 'a line\nand another',
                'children': [{'title': 'A child', 'done': True, 'fields': {}}],
            }

            ret = TaskState.from_snapshot(snapshot, t.home)

            t.assertEqual(ret.description, 'a line\nand another')
            t.assertIs(ret.done, False)
            (child,) = ret.children
            t.assertEqual(child.title, 'A child')
            t.assertIs(child.home, ret)

    def test_by_id(t) -> None:
        child = Mock(spec=['by_id'], by_id={'cc': sentinel.cc})

        with t.subTest('the task, then each task below it'):
            t.task.children = [child]
            ret = t.task.by_id
            t.assertEqual(ret, {'ab12cd': t.task, 'cc': sentinel.cc})

        with t.subTest('a task without an id is left out'):
            t.task.fields = {'ID': ''}
            ret = t.task.by_id
            t.assertEqual(ret, {'cc': sentinel.cc})

    def test_home_list(t) -> None:
        with t.subTest('the list that holds a top-level task'):
            ret = t.task.home_list
            t.assertIs(ret, t.home)

        with t.subTest('the list of the parent of a subtask'):
            t.task.home = Mock(spec=TaskState, home_list=sentinel.a_list)
            ret = t.task.home_list
            t.assertIs(ret, sentinel.a_list)

    def test_adopt(t) -> None:
        copy = Mock(spec=TaskState, fields={'ID': 'cc'})
        new = Mock(spec=TaskState, fields={'ID': 'dd'})
        bare = Mock(spec=TaskState, fields={})
        task = Mock(spec=TaskState)
        t.task.children = [copy, new, bare]
        order = Mock(spec=['task', 'new', 'bare'])
        order.attach_mock(task, 'task')
        order.attach_mock(new, 'new')
        order.attach_mock(bare, 'bare')
        known = {'cc': task, 'ee': sentinel.other}

        t.task.adopt(known)

        # The copy goes. Each other subtask can hold a known one below it.
        t.assertEqual(t.task.children, [])
        t.assertEqual(copy.mock_calls, [])
        t.assertEqual(
            order.mock_calls,
            [
                call.task.join(t.task),
                call.new.join(t.task),
                call.new.adopt(known),
                call.bare.join(t.task),
                call.bare.adopt(known),
            ],
        )

    def test_join(t) -> None:
        parent = Mock(spec=TaskState)

        with t.subTest('a task leaves its home and goes last below the other'):
            t.task.join(parent)

            t.home.drop.assert_called_once_with(t.task)
            parent.take.assert_called_once_with(t.task)
            t.assertIs(t.task.home, parent)

        with t.subTest('a task that left its home goes below the other too'):
            parent.reset_mock()
            t.home.reset_mock()
            t.task.home, t.home.children = t.home, []

            t.task.join(parent)

            t.home.drop.assert_not_called()
            parent.take.assert_called_once_with(t.task)
            t.assertIs(t.task.home, parent)

    def test_take(t) -> None:
        t.task.children = [sentinel.first]
        t.task.take(sentinel.last)
        t.assertEqual(t.task.children, [sentinel.first, sentinel.last])

    def test_drop(t) -> None:
        t.task.children = [sentinel.first, sentinel.last]
        t.task.drop(sentinel.first)
        t.assertEqual(t.task.children, [sentinel.last])

    def test_edit(t) -> None:
        with t.subTest('the title, without its outer spaces'):
            t.task.edit({'title': ['A title', ' A new title ']})
            t.assertEqual(t.task.title, 'A new title')

        with t.subTest('the description'):
            t.task.edit({'description': ['a line', 'a line\nand another']})
            t.assertEqual(t.task.description, 'a line\nand another')

        with t.subTest('a changed field keeps its place, a new one goes last'):
            t.task.edit({'P': ['3', '1'], 'DUE': [None, '2026-10-02']})
            t.assertEqual(
                [*t.task.fields.items()],
                [('P', '1'), ('ID', 'ab12cd'), ('DUE', '2026-10-02')],
            )

        with t.subTest('a cleared field goes, also one that is not there'):
            t.task.edit({'P': ['1', None], 'TAGS': ['x', None]})
            t.assertEqual(
                [*t.task.fields.items()],
                [('ID', 'ab12cd'), ('DUE', '2026-10-02')],
            )

        with t.subTest('a cleared field that returns goes last'):
            t.task.edit({'P': [None, '2']})
            t.assertEqual(
                [*t.task.fields.items()],
                [('ID', 'ab12cd'), ('DUE', '2026-10-02'), ('P', '2')],
            )

        with t.subTest('an empty value keeps the field'):
            t.task.edit({'P': ['2', '']})
            t.assertEqual(
                [*t.task.fields.items()],
                [('ID', 'ab12cd'), ('DUE', '2026-10-02'), ('P', '')],
            )

        with t.subTest('a change of the box or the list is no edit'):
            t.task.edit({'done': [False, True], 'list': ['a-list', 'other']})

            t.assertIs(t.task.done, False)
            t.assertEqual([*t.task.fields], ['ID', 'DUE', 'P'])

    def test_move(t) -> None:
        other = Mock(spec=ListState)

        with t.subTest('a move to its own home changes nothing'):
            t.task.move(t.home)
            t.assertEqual(t.home.mock_calls, [])

        with t.subTest('a task leaves its home and goes last in the other'):
            t.task.move(other)

            t.home.drop.assert_called_once_with(t.task)
            other.take.assert_called_once_with(t.task)
            t.assertIs(t.task.home, other)

        with t.subTest('a task that left its home only changes the home'):
            t.home.reset_mock()
            other.children = []

            t.task.move(t.home)

            t.assertEqual(t.home.mock_calls, [])
            other.drop.assert_not_called()
            t.assertIs(t.task.home, t.home)

    def test__held(t) -> None:
        with t.subTest('the home holds the task'):
            ret = t.task._held
            t.assertIs(ret, True)

        with t.subTest('the home holds only an equal task'):
            t.home.children = [
                TaskState('A title', t.task.fields, 'a line', False, t.home)
            ]
            ret = t.task._held
            t.assertIs(ret, False)

    @patch.object(TaskState, '_leave', autospec=True)
    def test_complete(t, leave: MagicMock) -> None:
        with t.subTest('a top-level task leaves its list'):
            t.task.complete()
            leave.assert_called_once_with(t.task)

        with t.subTest('a subtask stays, checked, and closes none below it'):
            leave.reset_mock()
            child = Mock(spec=TaskState)
            t.task.home, t.task.children = Mock(spec=TaskState), [child]
            t.task.done = False

            t.task.complete()

            t.assertIs(t.task.done, True)
            t.assertEqual(child.mock_calls, [])
            leave.assert_not_called()

    @patch.object(TaskState, '_leave', autospec=True)
    def test_scratch(t, leave: MagicMock) -> None:
        with t.subTest('an open task leaves its home'):
            t.task.scratch()
            leave.assert_called_once_with(t.task)

        with t.subTest('a closed task stays: the first close counts'):
            leave.reset_mock()
            t.task.done = True

            t.task.scratch()

            leave.assert_not_called()

    @patch.object(TaskState, 'close', autospec=True)
    def test__leave(t, close: MagicMock) -> None:
        with t.subTest('the home drops the task, and the block closes'):
            t.task._leave()
            t.home.drop.assert_called_once_with(t.task)
            close.assert_called_once_with(t.task)

        with t.subTest('no effect on a task that left already'):
            t.home.reset_mock()
            close.reset_mock()
            t.home.children = []

            t.task._leave()

            t.home.drop.assert_not_called()
            close.assert_not_called()

    def test_close(t) -> None:
        child = Mock(spec=TaskState)
        t.task.children = [child]

        t.task.close()

        t.assertIs(t.task.done, True)
        child.close.assert_called_once_with()

    def test_reschedule(t) -> None:
        delta = {'done': [False, True], 'DUE': ['2026-10-02', '2026-10-09']}

        with t.subTest('no effect where the task is due on another day'):
            t.task.children = [sentinel.child]

            t.task.reschedule(delta)

            t.assertEqual(t.task.fields, {'P': '3', 'ID': 'ab12cd'})
            t.assertEqual(t.task.children, [sentinel.child])

        with t.subTest('no effect on a task that left its list'):
            t.home.children = []
            t.task.fields = {'DUE': '2026-10-02', 'ID': 'ab12cd'}

            t.task.reschedule(delta)

            t.assertEqual(t.task.fields, {'DUE': '2026-10-02', 'ID': 'ab12cd'})
            t.assertEqual(t.task.children, [sentinel.child])

        with t.subTest('the task stays open, with no subtasks'):
            t.home.children = [t.task]

            t.task.reschedule(delta)

            t.assertEqual(t.task.fields, {'DUE': '2026-10-09', 'ID': 'ab12cd'})
            t.assertEqual(t.task.children, [])
            t.assertIs(t.task.done, False)

    def test_reopen(t) -> None:
        t.task.done = True

        with t.subTest('a task that its home holds opens where it stands'):
            t.task.reopen()
            t.assertIs(t.task.done, False)
            t.home.take.assert_not_called()

        with t.subTest('a task that left its home goes last in it'):
            t.home.children, t.task.done = [], True

            t.task.reopen()

            t.assertIs(t.task.done, False)
            t.home.take.assert_called_once_with(t.task)

    def test_identify(t) -> None:
        with t.subTest('a task with an id keeps it'):
            t.task.identify('zz99yy')
            t.assertEqual(t.task.fields, {'P': '3', 'ID': 'ab12cd'})

        with t.subTest('an empty id takes the new one where it stands'):
            t.task.fields = {'ID': '', 'P': '3'}

            t.task.identify('zz99yy')

            t.assertEqual(
                [*t.task.fields.items()], [('ID', 'zz99yy'), ('P', '3')]
            )

        with t.subTest('a task without one takes it as its last field'):
            t.task.fields = {'P': '3'}

            t.task.identify('zz99yy')

            t.assertEqual(
                [*t.task.fields.items()], [('P', '3'), ('ID', 'zz99yy')]
            )
