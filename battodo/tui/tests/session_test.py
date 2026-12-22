from dataclasses import replace
from datetime import date, datetime
from json import dumps
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch
from zoneinfo import ZoneInfo

from ..session import (
    RankedTask,
    Ranking,
    Refusal,
    Session,
    Subtask,
    TodoItem,
    displayable,
    refusals,
)

SRC = 'battodo.tui.session'
TZ = ZoneInfo('America/Los_Angeles')
NOW = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
TODAY = date(2026, 8, 5)
ESCAPE = chr(0x1B)
RAW = f'A{ESCAPE}c'
FILTERED = 'A\N{REPLACEMENT CHARACTER}c'

TASK_RECORD = {
    'list': 'the-list',
    'id': 'ab12cd',
    'title': 'A title',
    'rank': 6.0,
    'priority': 2.0,
    'loe': None,
    'due': '2026-08-07',
    'subtasks': 3,
}
RANKED_TASK = RankedTask(
    list_name='the-list',
    task_id='ab12cd',
    title='A title',
    rank=6.0,
    due='2026-08-07',
    subtasks=3,
)
LIST_RECORD = {'name': 'the-list', 'hidden': 2, 'tasks': [TASK_RECORD]}
VIEW_RECORD = {
    'date': '2026-08-05',
    'active': ['the-list'],
    'categories': [LIST_RECORD, LIST_RECORD],
}
RANKING = Ranking(day=TODAY, hidden=4, tasks=(RANKED_TASK, RANKED_TASK))

CHILD_RECORD: dict[str, object] = {
    'id': None,
    'title': 'A child',
    'done': True,
    'loe': 2,
    'due': '2026-08-06',
    'subtasks': [],
}
CHILD = Subtask(title='A child', done=True, due='2026-08-06', subtasks=())
SUBTASK_RECORD = {
    'id': None,
    'title': 'A subtask',
    'done': False,
    'loe': None,
    'due': None,
    'subtasks': [CHILD_RECORD],
}
SUBTASK = Subtask(title='A subtask', done=False, due=None, subtasks=(CHILD,))
ITEM_RECORD = {
    'list': 'the-list',
    'id': 'ab12cd',
    'title': 'A title',
    'done': False,
    'rank': 6.0,
    'priority': 2.0,
    'loe': 3,
    'due': '2026-08-07',
    'added': '2026-08-01',
    'repeat': '7d',
    'tags': ['a-tag', 'b-tag'],
    'description': 'line one\nline two',
    'subtasks': [SUBTASK_RECORD],
}
ITEM = TodoItem(
    list_name='the-list',
    task_id='ab12cd',
    title='A title',
    rank=6.0,
    priority=2.0,
    loe=3,
    due='2026-08-07',
    added='2026-08-01',
    repeat='7d',
    tags=('a-tag', 'b-tag'),
    description='line one\nline two',
    subtasks=(SUBTASK,),
)


class SessionTests(TestCase):
    """Unit tests for battodo.tui.session.Session."""

    add_item: MagicMock
    complete_item: MagicMock
    datetime: MagicMock
    discover_lists: MagicMock
    get_item: MagicMock
    get_view: MagicMock
    time_zone: MagicMock

    def setUp(t) -> None:
        for target in (
            'add_item',
            'complete_item',
            'datetime',
            'discover_lists',
            'get_item',
            'get_view',
            'time_zone',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.datetime.now.return_value = NOW
        t.time_zone.return_value = TZ

        view = Mock(spec=['source_dir'], source_dir='~/the-source')
        t.conf = Mock(spec=['view'], view=view)
        t.session = Session(t.conf)

    def test__now(t) -> None:
        ret = t.session._now

        t.assertEqual(ret, NOW)
        t.time_zone.assert_called_once_with(t.conf)
        t.datetime.now.assert_called_once_with(TZ)

    def test_lists(t) -> None:
        with t.subTest('the stem of each discovered file'):
            t.discover_lists.return_value = [Path('a.md'), Path('b.md')]

            ret = t.session.lists

            t.assertEqual(ret, ['a', 'b'])
            t.discover_lists.assert_called_once_with(
                Path('~/the-source').expanduser()
            )

        with t.subTest('raises Refusal when a list does not read'):
            t.discover_lists.side_effect = OSError('unreadable')

            with t.assertRaises(Refusal) as caught:
                _ = t.session.lists

            t.assertEqual(str(caught.exception), 'unreadable')

        with t.subTest('filters the text'):
            t.discover_lists.side_effect = None
            t.discover_lists.return_value = [Path(f'{RAW}.md')]

            ret = t.session.lists

            t.assertEqual(ret, [FILTERED])

    def test_ranking(t) -> None:
        for show_all in (False, True):
            with t.subTest('reads the JSON view', show_all=show_all):
                t.get_view.reset_mock()
                t.get_view.return_value = dumps(VIEW_RECORD)

                ret = t.session.ranking(show_all=show_all)

                t.assertEqual(ret, RANKING)
                t.get_view.assert_called_once_with(
                    t.conf, NOW, show_all=show_all
                )

        with t.subTest('raises Refusal when battodo refuses'):
            t.get_view.reset_mock()
            t.get_view.side_effect = ValueError('no such source')

            with t.assertRaises(Refusal) as caught:
                t.session.ranking(show_all=False)

            t.assertEqual(str(caught.exception), 'no such source')

        with t.subTest('filters the text'):
            t.get_view.side_effect = None
            tasks = [TASK_RECORD | {'title': RAW}]
            t.get_view.return_value = dumps(
                VIEW_RECORD | {'categories': [LIST_RECORD | {'tasks': tasks}]}
            )

            ret = t.session.ranking(show_all=False)

            t.assertEqual(ret.tasks[0].title, FILTERED)

    def test_item(t) -> None:
        with t.subTest('reads the JSON item'):
            t.get_item.return_value = dumps(ITEM_RECORD)

            ret = t.session.item('ab12cd')

            t.assertEqual(ret, ITEM)
            t.get_item.assert_called_once_with(t.conf, NOW, selector='ab12cd')

        with t.subTest('raises Refusal when battodo refuses'):
            t.get_item.reset_mock()
            t.get_item.side_effect = ValueError('no such task')

            with t.assertRaises(Refusal) as caught:
                t.session.item('ab12cd')

            t.assertEqual(str(caught.exception), 'no such task')

        with t.subTest('filters the text'):
            t.get_item.side_effect = None
            t.get_item.return_value = dumps(ITEM_RECORD | {'title': RAW})

            ret = t.session.item('ab12cd')

            t.assertEqual(ret.title, FILTERED)

    def test_add(t) -> None:
        with t.subTest('default parameters'):
            t.add_item.return_value = 'the entry\nthe-list.md'

            ret = t.session.add('the-list', 'A title')

            t.assertEqual(ret, 'the entry')
            t.add_item.assert_called_once_with(
                t.conf,
                NOW,
                list_name='the-list',
                title='A title',
                priority=None,
                loe=None,
                due=None,
                repeat=None,
                tags=None,
                description=None,
            )

        with t.subTest('each given field'):
            t.add_item.reset_mock()

            t.session.add(
                'the-list',
                'A title',
                priority='3',
                loe='2',
                due='2026-08-07',
                repeat='7d',
                tags='a-tag',
                description='A line',
            )

            t.add_item.assert_called_once_with(
                t.conf,
                NOW,
                list_name='the-list',
                title='A title',
                priority='3',
                loe='2',
                due='2026-08-07',
                repeat='7d',
                tags='a-tag',
                description='A line',
            )

        with t.subTest('raises Refusal for a blank title'):
            t.add_item.reset_mock()

            with t.assertRaises(Refusal) as caught:
                t.session.add('the-list', '  ')

            t.assertEqual(str(caught.exception), 'a task needs a title')
            t.add_item.assert_not_called()

        with t.subTest('raises Refusal when battodo refuses'):
            t.add_item.reset_mock()
            t.add_item.side_effect = ValueError('unreadable due date')

            with t.assertRaises(Refusal) as caught:
                t.session.add('the-list', 'A title')

            t.assertEqual(str(caught.exception), 'unreadable due date')

        with t.subTest('filters the text'):
            t.add_item.side_effect = None
            t.add_item.return_value = RAW

            ret = t.session.add('the-list', 'A title')

            t.assertEqual(ret, FILTERED)

    @patch.object(Session, '_refuse_stale', autospec=True)
    def test_complete(t, _refuse_stale: MagicMock) -> None:
        with t.subTest('default parameters'):
            t.complete_item.return_value = 'the log entry'

            ret = t.session.complete(ITEM)

            t.assertEqual(ret, 'the log entry')
            _refuse_stale.assert_called_once_with(t.session, ITEM)
            t.complete_item.assert_called_once_with(
                t.conf, NOW, selector='ab12cd', scratch=False, note=None
            )

        with t.subTest('a scratch with a note'):
            t.complete_item.reset_mock()

            t.session.complete(ITEM, scratch=True, note='A reason')

            t.complete_item.assert_called_once_with(
                t.conf, NOW, selector='ab12cd', scratch=True, note='A reason'
            )

        with t.subTest('raises Refusal when battodo refuses'):
            t.complete_item.reset_mock()
            t.complete_item.side_effect = ValueError('unreadable repeat')

            with t.assertRaises(Refusal) as caught:
                t.session.complete(ITEM)

            t.assertEqual(str(caught.exception), 'unreadable repeat')

        with t.subTest('filters the text'):
            t.complete_item.side_effect = None
            t.complete_item.return_value = RAW

            ret = t.session.complete(ITEM)

            t.assertEqual(ret, FILTERED)

        with t.subTest('writes nothing on a stale task'):
            t.complete_item.reset_mock()
            _refuse_stale.side_effect = Refusal('stale')

            with t.assertRaises(Refusal) as caught:
                t.session.complete(ITEM)

            t.assertEqual(str(caught.exception), 'stale')
            t.complete_item.assert_not_called()

    @patch.object(Session, 'ranking', autospec=True)
    @patch.object(Session, 'item', autospec=True)
    def test__refuse_stale(t, item: MagicMock, ranking: MagicMock) -> None:
        ranking.return_value = RANKING

        with t.subTest('passes the task that is still open'):
            item.return_value = ITEM

            t.session._refuse_stale(ITEM)

            item.assert_called_once_with(t.session, 'ab12cd')
            ranking.assert_called_once_with(t.session, show_all=True)

        with t.subTest('raises Refusal when another task answers'):
            item.reset_mock()
            item.return_value = replace(ITEM, due='2026-08-14')

            with t.assertRaises(Refusal) as caught:
                t.session._refuse_stale(ITEM)

            t.assertEqual(
                str(caught.exception),
                "'A title' changed since this page was read",
            )

        with t.subTest('raises Refusal when a subtask answers'):
            item.return_value = ITEM
            ranking.return_value = Ranking(TODAY, hidden=0, tasks=())

            with t.assertRaises(Refusal) as caught:
                t.session._refuse_stale(ITEM)

            t.assertEqual(
                str(caught.exception),
                "'A title' changed since this page was read",
            )


class RefusalsTests(TestCase):
    """Unit tests for battodo.tui.session.refusals."""

    def test_error(t) -> None:
        cause = KeyError('the-key')

        with t.assertRaises(Refusal) as caught, refusals():
            raise cause

        t.assertEqual(str(caught.exception), "'the-key'")
        t.assertIs(caught.exception.__cause__, cause)

    def test_no_error(t) -> None:
        with refusals():
            ret = 'the block ran'
        t.assertEqual(ret, 'the block ran')

    def test_control_character(t) -> None:
        with t.assertRaises(Refusal) as caught, refusals():
            raise ValueError(f'no {ESCAPE}c')

        t.assertEqual(str(caught.exception), 'no \N{REPLACEMENT CHARACTER}c')


class DisplayableTests(TestCase):
    """Unit tests for battodo.tui.session.displayable."""

    def test_replaced(t) -> None:
        for label, code in (
            ('null', 0x00),
            ('backspace, before the tab', 0x08),
            ('vertical tab, after the line feed', 0x0B),
            ('carriage return', 0x0D),
            ('escape', 0x1B),
            ('unit separator, the last C0 control', 0x1F),
            ('delete', 0x7F),
            ('the first C1 control', 0x80),
            ('control sequence introducer', 0x9B),
            ('the last C1 control', 0x9F),
            ('Arabic letter mark', 0x061C),
            ('left-to-right mark', 0x200E),
            ('right-to-left mark', 0x200F),
            ('left-to-right embedding', 0x202A),
            ('right-to-left override', 0x202E),
            ('left-to-right isolate', 0x2066),
            ('pop directional isolate', 0x2069),
        ):
            with t.subTest(label):
                ret = displayable(f'a{chr(code)}b')
                t.assertEqual(ret, 'a\N{REPLACEMENT CHARACTER}b')

    def test_kept(t) -> None:
        for label, code in (
            ('tab', 0x09),
            ('line feed', 0x0A),
            ('space', 0x20),
            ('tilde, before delete', 0x7E),
            ('no-break space, after the C1 controls', 0xA0),
            ('zero width joiner, before the marks', 0x200D),
            ('narrow no-break space, after the overrides', 0x202F),
            ('left bracket', 0x5B),
        ):
            with t.subTest(label):
                text = f'a{chr(code)}b'
                ret = displayable(text)
                t.assertEqual(ret, text)

    def test_nested(t) -> None:
        ret = displayable(
            {'a': [f'{ESCAPE}c', 1, None], 'b': {'c': f'{ESCAPE}d'}}
        )
        t.assertEqual(
            ret,
            {
                'a': ['\N{REPLACEMENT CHARACTER}c', 1, None],
                'b': {'c': '\N{REPLACEMENT CHARACTER}d'},
            },
        )


class RankingTests(TestCase):
    """Unit tests for battodo.tui.session.Ranking."""

    def test_from_record(t) -> None:
        ret = Ranking.from_record(VIEW_RECORD)
        t.assertEqual(ret, RANKING)


class RankedTaskTests(TestCase):
    """Unit tests for battodo.tui.session.RankedTask."""

    def test_from_record(t) -> None:
        ret = RankedTask.from_record(TASK_RECORD)
        t.assertEqual(ret, RANKED_TASK)

    def test_selector(t) -> None:
        for label, task_id, selector in (
            ('the id', 'ab12cd', 'ab12cd'),
            ('the title of a task with no id', None, 'A title'),
        ):
            with t.subTest(label):
                task = RankedTask('the-list', task_id, 'A title', 1.0, None, 0)
                ret = task.selector
                t.assertEqual(ret, selector)

    def test_due_label(t) -> None:
        for label, due, expected in (
            ('no due date', None, ''),
            ('before the day', '2026-08-04', 'OVERDUE'),
            ('on the day', '2026-08-05', 'TODAY'),
            ('after the day', '2026-08-06', '2026-08-06'),
            ('not a date', '1 May', '1 May'),
        ):
            with t.subTest(label):
                task = RankedTask('the-list', None, 'A title', 1.0, due, 0)
                ret = task.due_label(TODAY)
                t.assertEqual(ret, expected)


class TodoItemTests(TestCase):
    """Unit tests for battodo.tui.session.TodoItem."""

    def test_from_record(t) -> None:
        ret = TodoItem.from_record(ITEM_RECORD)
        t.assertEqual(ret, ITEM)

    def test_selector(t) -> None:
        for label, task_id, selector in (
            ('the id', 'ab12cd', 'ab12cd'),
            ('the title of a task with no id', None, 'A title'),
        ):
            with t.subTest(label):
                item = replace(ITEM, task_id=task_id)
                ret = item.selector
                t.assertEqual(ret, selector)

    def test_is_same(t) -> None:
        for label, other, expected in (
            ('a new rank', replace(ITEM, rank=9.0), True),
            ('another title', replace(ITEM, title='New'), False),
            ('another list', replace(ITEM, list_name='new'), False),
            ('another subtask', replace(ITEM, subtasks=(CHILD,)), False),
            ('another id', replace(ITEM, task_id='zz99zz'), False),
            ('another due date', replace(ITEM, due=None), False),
        ):
            with t.subTest(label):
                ret = ITEM.is_same(other)
                t.assertEqual(ret, expected)


class SubtaskTests(TestCase):
    """Unit tests for battodo.tui.session.Subtask."""

    def test_from_record(t) -> None:
        ret = Subtask.from_record(SUBTASK_RECORD)
        t.assertEqual(ret, SUBTASK)
