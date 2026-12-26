from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import RefusalError, Session
from .session_test import a_category, a_node

SRC = 'battodo.tui.session'
OUTCOMES = ('after_failure', 'after_refusal', 'after_write')


class SessionReopenTests(TestCase):
    """Unit tests for battodo.tui.session.Session.reopen."""

    Reopening: MagicMock
    get_lists: MagicMock
    update_item: MagicMock

    def setUp(t) -> None:
        for target in ('Reopening', 'get_lists', 'update_item'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        current_time = t.enterContext(
            patch(f'{SRC}.current_time', autospec=True)
        )
        current_time.return_value = sentinel.now
        t.ticked = [sentinel.task, a_node('st01ab', done=True)]
        t.category = a_category(
            [a_node('ef56ab')],
            [sentinel.task, a_node('st02ab', done=True)],
            t.ticked,
        )
        t.get_lists.return_value = [t.category]
        t.change = Mock(spec=['task_id', *OUTCOMES], task_id='st01ab')
        # The same line in a new read gives an equal reopen.
        t.Reopening.of_task.return_value = t.change
        t.session = Session(sentinel.conf)

    def test_reopen(t) -> None:
        with t.subTest('a write'):
            ret = t.session.reopen(t.change)

            t.assertIs(ret, t.change.after_write.return_value)
            t.change.after_write.assert_called_once_with(
                t.update_item.return_value
            )
            t.get_lists.assert_called_once_with(sentinel.conf, sentinel.now)
            t.Reopening.of_task.assert_called_once_with('a-list', t.ticked)
            t.update_item.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                front_end='tui',
                selector='st01ab',
                exact_id=True,
            )

        for error, after in (
            (RefusalError('why', field='selector'), t.change.after_refusal),
            (OSError('why'), t.change.after_failure),
        ):
            with t.subTest('a write that fails', error=error):
                t.update_item.reset_mock()
                t.change.reset_mock()
                t.update_item.side_effect = error

                ret = t.session.reopen(t.change)

                t.assertIs(ret, after.return_value)
                after.assert_called_once_with(error)

        with t.subTest('a line that changed'):
            t.update_item.reset_mock()
            found = Mock(spec=['after_change'])
            t.Reopening.of_task.return_value = found

            ret = t.session.reopen(t.change)

            t.assertIs(ret, found.after_change.return_value)
            found.after_change.assert_called_once_with()
            t.update_item.assert_not_called()

    def test__found_reopening(t) -> None:
        for label, categories in (
            ('no ticked line below an open task', []),
            (
                'two ticked lines below open tasks, before the library counts',
                [t.category, t.category],
            ),
            (
                'an open line with its id',
                [t.category, a_category([a_node('st01ab')])],
            ),
            ('an open line alone', [a_category([a_node('st01ab')])]),
        ):
            with t.subTest(label):
                t.get_lists.return_value = categories

                with t.assertRaises(RefusalError) as caught:
                    t.session._found_reopening(t.change)

                t.assertEqual(
                    str(caught.exception),
                    'it is not a ticked subtask of an open task any more, or '
                    'another line has its id',
                )
