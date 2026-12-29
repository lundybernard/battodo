from datetime import UTC, date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..session import (
    Answer,
    LastSubtaskError,
    Note,
    Outcome,
    RefusalError,
    Session,
)

SRC = 'battodo.tui.session'
# What a write reads of a close.
NAMES = ('list_name', 'task_id', 'title', 'scratch', 'above', 'last')
OUTCOMES = ('after_change', 'after_failure', 'after_refusal', 'after_write')


class SessionTests(TestCase):
    """Unit tests for battodo.tui.session.Session."""

    def setUp(t) -> None:
        t.session = Session(sentinel.conf)

    @patch(f'{SRC}.source_path', autospec=True)
    def test_source_dir(t, source_path: MagicMock) -> None:
        configured = Mock(spec=Path)
        source_path.return_value = configured

        ret = t.session.source_dir

        source_path.assert_called_once_with(sentinel.conf)
        expanded = configured.expanduser.return_value
        t.assertIs(ret, expanded.resolve.return_value)


class SessionReadTests(TestCase):
    """Unit tests for the reads of battodo.tui.session.Session."""

    current_time: MagicMock
    get_history: MagicMock
    get_journal_warning: MagicMock
    get_list_warnings: MagicMock
    get_view: MagicMock

    def setUp(t) -> None:
        for target in (
            'current_time',
            'get_history',
            'get_journal_warning',
            'get_list_warnings',
            'get_view',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.current_time.return_value = sentinel.now
        t.get_journal_warning.return_value = None
        t.get_list_warnings.return_value = []
        t.session = Session(sentinel.conf)

    def test_view(t) -> None:
        selection = Mock(spec=['every_category'], every_category=[])
        t.get_view.return_value = selection

        with t.subTest('one read serves every reader'):
            ret = (t.session.view, t.session.view)

            t.assertEqual(ret, (Answer(selection), Answer(selection)))
            t.get_view.assert_called_once_with(
                sentinel.conf, sentinel.now, show_all=False
            )
            t.get_list_warnings.assert_called_once_with(
                sentinel.conf, call='get_view'
            )

        with t.subTest('an error in a list that the view leaves out'):
            t.session.__dict__.pop('view', None)
            category = MagicMock(spec=['rows'])
            type(category).rows = PropertyMock(side_effect=ValueError('why'))
            selection.every_category = [category]

            answer = t.session.view

            t.assertEqual(answer, Answer(None, (), 'why'))

    def test_read_again(t) -> None:
        selection = Mock(spec=['every_category'], every_category=[])
        t.get_view.return_value = selection
        for label, state in (
            ('before the first read', {}),
            ('after a read', {'view': sentinel.old_view}),
        ):
            with t.subTest(label):
                t.session.__dict__.pop('view', None)
                t.session.__dict__.update(state)

                t.session.read_again()
                ret = t.session.view

                t.assertEqual(ret, Answer(selection))

    def test_notes(t) -> None:
        history = Mock(spec=['entries'])
        history.entries = [
            entry(9, {'note': 'A later note', 'place': 'Here'}),
            entry(8, {'place': 'Here'}),
            entry(7, {'note': 'A note'}),
        ]
        t.get_history.return_value = history

        with t.subTest('each note of the task'):
            ret = t.session.notes('ab12cd')

            notes = (
                Note(date(2026, 8, 9), 'A later note'),
                Note(date(2026, 8, 7), 'A note'),
            )
            t.assertEqual(ret, Answer(notes))
            t.get_history.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                selector='ab12cd',
                exact_id=True,
            )
            t.get_journal_warning.assert_called_once_with(
                sentinel.conf, call='get_history'
            )

        with t.subTest('a damaged record holds a number'):
            history.entries = [entry(9, {'note': 5})]
            ret = t.session.notes('ab12cd')
            t.assertEqual(ret, Answer((Note(date(2026, 8, 9), '5'),)))

        for label, field, expected in (
            ('no history of the task', 'selector', Answer(())),
            ('no source', 'source_dir', Answer(None, (), 'why')),
        ):
            with t.subTest(label):
                t.get_history.side_effect = RefusalError('why', field=field)
                ret = t.session.notes('ab12cd')
                t.assertEqual(ret, expected)

        for label, task_id in (('no id', None), ('an empty id', '')):
            with t.subTest(label):
                t.get_history.reset_mock()

                ret = t.session.notes(task_id)

                t.assertEqual(ret, Answer(()))
                t.get_history.assert_not_called()

    def test__answer(t) -> None:
        read = Mock(spec=['__call__'], return_value=sentinel.value)

        with t.subTest('no warning'):
            ret = t.session._answer('get_view', read)

            t.assertEqual(ret, Answer(sentinel.value, (), None))
            read.assert_called_once_with(sentinel.now)
            t.current_time.assert_called_once_with(sentinel.conf)
            t.get_journal_warning.assert_called_once_with(
                sentinel.conf, call='get_view'
            )
            t.get_list_warnings.assert_called_once_with(
                sentinel.conf, call='get_view'
            )

        t.get_journal_warning.return_value = 'of the journal'
        t.get_list_warnings.return_value = ['of a list', 'of another']
        warnings = ('of the journal', 'of a list', 'of another')
        with t.subTest('the warning on the journal comes first'):
            ret = t.session._answer('get_view', read)
            t.assertEqual(ret, Answer(sentinel.value, warnings, None))

        for label, error, refusal in (
            ('an error with a text', OSError('why'), 'why'),
            ('an error without a text', KeyError(), 'KeyError'),
        ):
            with t.subTest(label):
                read.side_effect = error
                ret = t.session._answer('get_view', read)
                t.assertEqual(ret, Answer(None, warnings, refusal))

        with t.subTest('an unknown time zone'):
            t.current_time.side_effect = ValueError('a zone')
            ret = t.session._answer('get_view', read)
            t.assertEqual(ret, Answer(None, warnings, 'a zone'))

        with t.subTest('no source'):
            t.get_list_warnings.side_effect = ValueError('a source')
            ret = t.session._answer('get_view', read)
            t.assertEqual(ret, Answer(None, (), 'a source'))


class SessionWriteTests(TestCase):
    """Unit tests for the writes of battodo.tui.session.Session."""

    Author: MagicMock
    Closing: MagicMock
    complete_item: MagicMock
    current_time: MagicMock
    get_item: MagicMock
    get_lists: MagicMock

    def setUp(t) -> None:
        for target in (
            'Author',
            'Closing',
            'complete_item',
            'current_time',
            'get_item',
            'get_lists',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        author = Mock(spec=['actor'], actor='agent')
        t.Author.from_config.return_value = author
        t.current_time.return_value = sentinel.now
        t.closing = Mock(
            spec=['require_id', 'progress', 'confirms', *OUTCOMES, *NAMES],
            progress='closing a task',
            list_name='a-list',
            task_id='ab12cd',
            title='A task',
            scratch=False,
            above=('A group',),
            last=None,
        )
        t.closing.after_refusal.return_value = Outcome(False, '', ('why not',))
        # The close by a new read is the same one.
        t.below = Mock(spec=['__call__'], return_value=t.closing)
        t.Closing.of_task.return_value = Mock(spec=['below'], below=t.below)
        t.get_lists.return_value = []
        t.session = Session(sentinel.conf)

    def test_today(t) -> None:
        t.current_time.return_value = datetime(2026, 8, 5, 23, 30, tzinfo=UTC)
        ret = t.session.today
        t.current_time.assert_called_once_with(sentinel.conf)
        t.assertEqual(ret, '2026-08-05')

    def test_actor(t) -> None:
        ret = (t.session.actor, t.session.actor)
        t.assertEqual(ret, ('agent', 'agent'))
        t.Author.from_config.assert_called_once_with(sentinel.conf, 'tui')

    def test_accepts(t) -> None:
        t.session._messages = ('of the last write',)
        with t.subTest('a task with an id'):
            ret = t.session.accepts(t.closing)
            t.assertTrue(ret)
            t.assertEqual(t.session.notices, ())

        for error in (RefusalError('why', field='actor'), TypeError('why')):
            with t.subTest('a name that fails', error=error):
                t.closing.reset_mock()
                t.session.__dict__.pop('actor', None)
                t.Author.from_config.side_effect = error

                ret = t.session.accepts(t.closing)

                t.assertFalse(ret)
                t.assertEqual(t.session.notices, ('why not',))
                t.closing.after_refusal.assert_called_once_with(error)

        with t.subTest('a task without an id'):
            t.closing.reset_mock()
            refusal = RefusalError('why')
            t.closing.require_id.side_effect = refusal

            ret = t.session.accepts(t.closing)

            t.assertFalse(ret)
            t.assertEqual(t.session.notices, ('why not',))
            t.closing.after_refusal.assert_called_once_with(refusal)

        with t.subTest('while another write runs'):
            t.session._running = t.closing
            ret = t.session.accepts(t.closing)
            t.assertFalse(ret)
            t.assertEqual(t.session.notices, ('closing a task',))

    def test_begin(t) -> None:
        with t.subTest('no write runs'):
            t.session._messages = ('of the last write',)

            ret = t.session.begin(t.closing)

            t.assertIs(ret, True)
            t.assertTrue(t.session.writes)
            t.assertEqual(t.session.notices, ('closing a task',))

        with t.subTest('while another write runs'):
            t.session._running = t.closing

            ret = t.session.begin(sentinel.change)

            t.assertIs(ret, False)
            t.assertIs(t.session._running, t.closing)

    def test_end(t) -> None:
        t.session._running = t.closing
        t.session.__dict__['view'] = sentinel.old_view

        t.session.end(Outcome(True, 'a-list', ('a message',), 'a summary'))

        t.assertFalse(t.session.writes)
        t.assertEqual(t.session.notices, ('a summary', 'a message'))
        t.assertNotIn('view', t.session.__dict__)

    def test_drop_messages(t) -> None:
        t.session._messages = ('of the last write',)
        t.session.__dict__['view'] = sentinel.view

        t.session.drop_messages()

        t.assertEqual(t.session.notices, ())
        t.assertIs(t.session.view, sentinel.view)

    def test_read_again(t) -> None:
        t.session._messages = ('of the last write',)
        t.session.read_again()
        t.assertEqual(t.session.notices, ())

    def test_close(t) -> None:
        t.get_item.return_value = Mock(
            spec=['category', 'node'], category='a-list', node=sentinel.node
        )
        t.get_lists.return_value = [
            a_category(
                [a_node('ef56ab')],
                # The library closes the open line with the id.
                [sentinel.other, a_node('ab12cd', done=True)],
                [sentinel.task, a_node('st01ab')],
                [sentinel.task, sentinel.group, a_node('ab12cd')],
            )
        ]
        t.complete_item.return_value = sentinel.receipt

        for scratch in (False, True):
            with t.subTest(scratch=scratch):
                t.get_item.reset_mock()
                t.get_lists.reset_mock()
                t.Closing.of_task.reset_mock()
                t.below.reset_mock()
                t.complete_item.reset_mock()
                t.closing.reset_mock()
                t.closing.scratch = scratch

                ret = t.session.close(t.closing)

                t.assertIs(ret, t.closing.after_write.return_value)
                t.closing.after_write.assert_called_once_with(
                    sentinel.receipt, None
                )
                t.get_item.assert_called_once_with(
                    sentinel.conf,
                    sentinel.now,
                    selector='ab12cd',
                    exact_id=True,
                )
                t.Closing.of_task.assert_called_once_with(
                    'a-list',
                    sentinel.node,
                    above=('A group',),
                )
                t.get_lists.assert_called_once_with(
                    sentinel.conf, sentinel.now
                )
                t.below.assert_called_once_with(
                    [sentinel.task, sentinel.group]
                )
                t.complete_item.assert_called_once_with(
                    sentinel.conf,
                    sentinel.now,
                    front_end='tui',
                    selector='ab12cd',
                    scratch=scratch,
                    exact_id=True,
                    last_subtask='refuse',
                )

        with t.subTest('a task that the second read does not find'):
            t.below.reset_mock()
            t.get_lists.return_value = []

            t.session.close(t.closing)

            t.below.assert_called_once_with([])

        for last, again in ((None, False), (a_refusal('ta01ab'), True)):
            with t.subTest('a refusal of the write', again=again):
                t.closing.reset_mock()
                t.closing.last = last
                refusal = RefusalError('why')
                t.complete_item.side_effect = refusal

                ret = t.session.close(t.closing)

                t.assertIs(ret, t.closing.after_refusal.return_value)
                t.closing.after_refusal.assert_called_once_with(
                    refusal, again=again
                )

        with t.subTest('a write that fails'):
            t.closing.reset_mock()
            failure = OSError('why')
            t.complete_item.side_effect = failure

            ret = t.session.close(t.closing)

            t.assertIs(ret, t.closing.after_failure.return_value)
            t.closing.after_failure.assert_called_once_with(failure)

        with t.subTest('a task that changed'):
            t.complete_item.reset_mock()
            t.closing.reset_mock()
            t.below.return_value = Mock(spec=['list_name'], list_name='b-list')

            ret = t.session.close(t.closing)

            t.assertIs(ret, t.closing.after_change.return_value)
            t.closing.after_change.assert_called_once_with('b-list')
            t.complete_item.assert_not_called()

        for error in (RefusalError('why', field='selector'), OSError('why')):
            with t.subTest('a read that fails', error=error):
                t.complete_item.reset_mock()
                t.closing.reset_mock()
                t.get_item.side_effect = error

                ret = t.session.close(t.closing)

                t.assertIs(ret, t.closing.after_refusal.return_value)
                t.closing.after_refusal.assert_called_once_with(error)
                t.complete_item.assert_not_called()

    def test__complete(t) -> None:
        refusal = LastSubtaskError(
            'A task', 'ta01ab', repeats=False, subtask_count=1
        )

        with t.subTest('the refused question is the confirmed one'):
            asked = Mock(
                spec=['confirms'],
                confirms=Mock(spec=['__call__'], return_value=True),
            )
            t.complete_item.side_effect = [refusal, sentinel.receipt]

            ret = t.session._complete(t.closing, asked)

            t.assertIs(ret, sentinel.receipt)
            asked.confirms.assert_called_once_with(t.closing, refusal)
            t.assertEqual(
                t.complete_item.mock_calls,
                [
                    call(
                        sentinel.conf,
                        sentinel.now,
                        front_end='tui',
                        selector='ab12cd',
                        scratch=False,
                        exact_id=True,
                        last_subtask=last_subtask,
                    )
                    for last_subtask in ('refuse', 'finish')
                ],
            )

        with t.subTest('another question'):
            t.complete_item.reset_mock()
            asked.confirms.return_value = False
            t.complete_item.side_effect = [refusal]

            with t.assertRaises(LastSubtaskError) as caught:
                t.session._complete(t.closing, asked)

            t.assertIs(caught.exception, refusal)

    def test__reopened(t) -> None:
        item = Mock(spec=['node'], node=sentinel.node)
        for label, last, found, expected in (
            ('an open one', a_refusal('ta01ab'), item, sentinel.node),
            ('a closed one', a_refusal('ta01ab'), RefusalError('why'), None),
            ('a read that fails', a_refusal('ta01ab'), OSError('why'), None),
        ):
            with t.subTest(label):
                t.get_item.reset_mock()
                t.closing.last = last
                t.get_item.side_effect = [found]

                ret = t.session._reopened(t.closing)

                t.assertIs(ret, expected)
                t.get_item.assert_called_once_with(
                    sentinel.conf,
                    sentinel.now,
                    selector='ta01ab',
                    exact_id=True,
                )

        for label, refusal in (
            ('no last subtask', None),
            ('a top-level task without an id', a_refusal(None)),
            ('one that does not repeat', a_refusal('ta01ab', repeats=False)),
        ):
            with t.subTest(label):
                t.get_item.reset_mock()
                t.closing.last = refusal

                ret = t.session._reopened(t.closing)

                t.assertIsNone(ret)
                t.get_item.assert_not_called()


def a_refusal(task_id: str | None, *, repeats: bool = True) -> Mock:
    """What a write reads of the refusal of a last subtask."""
    return Mock(spec=['task_id', 'repeats'], task_id=task_id, repeats=repeats)


def a_category(*ancestries: list[object]) -> Mock:
    """The list `a-list`: one open task, and the ancestry of each task."""
    task = Mock(spec=['ancestries'], ancestries=ancestries)
    row = Mock(spec=['task'], task=task)
    category = Mock(spec=['name', 'rows'], rows=[row])
    category.name = 'a-list'
    return category


def a_node(task_id: str, *, done: bool = False) -> Mock:
    """The task with this id."""
    return Mock(spec=['task_id', 'done'], task_id=task_id, done=done)


def entry(day: int, attrs: dict[str, object]) -> Mock:
    """An entry of a history, on a day of August 2026."""
    return Mock(spec=['day', 'attrs'], day=date(2026, 8, day), attrs=attrs)
