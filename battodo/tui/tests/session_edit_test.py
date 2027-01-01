from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import RefusalError, Session

SRC = 'battodo.tui.session'
OUTCOMES = ('after_failure', 'after_refusal', 'after_write')


class SessionEditTests(TestCase):
    """Unit tests for battodo.tui.session.Session.edit."""

    get_item: MagicMock
    update_item: MagicMock

    def setUp(t) -> None:
        for target in ('get_item', 'update_item'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        current_time = t.enterContext(
            patch(f'{SRC}.current_time', autospec=True)
        )
        current_time.return_value = sentinel.now
        t.get_item.return_value = Mock(
            spec=['category', 'node'], category='a-list', node=sentinel.node
        )
        t.change = Mock(
            spec=['task_id', 'given', 'over', *OUTCOMES], task_id='ab12cd'
        )
        # The same edit over a new read is an equal one.
        t.change.over.return_value = t.change
        t.session = Session(sentinel.conf)

    def test_edit(t) -> None:
        with t.subTest('a write'):
            t.change.given.side_effect = lambda name, empty='a word': (
                name,
                empty,
            )

            ret = t.session.edit(t.change)

            t.assertIs(ret, t.change.after_write.return_value)
            t.change.after_write.assert_called_once_with(
                t.update_item.return_value
            )
            t.get_item.assert_called_once_with(
                sentinel.conf, sentinel.now, selector='ab12cd', exact_id=True
            )
            t.change.over.assert_called_once_with('a-list', sentinel.node)
            t.update_item.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                front_end='tui',
                selector='ab12cd',
                title=('title', ''),
                priority=('priority', ''),
                due=('due', 'a word'),
                tags=('tags', 'a word'),
                loe=('loe', 'a word'),
                repeat=('repeat', 'a word'),
                description=('description', 'a word'),
                reopen=False,
            )

        for error, after in (
            (RefusalError('why', field='due'), t.change.after_refusal),
            (OSError('why'), t.change.after_failure),
        ):
            with t.subTest('a write that fails', error=error):
                t.update_item.side_effect = error

                ret = t.session.edit(t.change)

                t.assertIs(ret, after.return_value)
                after.assert_called_once_with(error)

        with t.subTest('a task that changed'):
            t.update_item.reset_mock()
            found = Mock(spec=['after_change'])
            t.change.over.return_value = found

            ret = t.session.edit(t.change)

            t.assertIs(ret, found.after_change.return_value)
            found.after_change.assert_called_once_with()
            t.update_item.assert_not_called()

        with t.subTest('a task that is not open any more'):
            t.change.after_refusal.reset_mock()
            error = RefusalError('why', field='selector')
            t.get_item.side_effect = error

            ret = t.session.edit(t.change)

            t.assertIs(ret, t.change.after_refusal.return_value)
            t.change.after_refusal.assert_called_once_with(error)
            t.update_item.assert_not_called()
