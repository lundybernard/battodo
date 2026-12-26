from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import Outcome, RefusalError, Session

SRC = 'battodo.tui.session'
# What a write reads of a new task.
FIELDS = ('list_name', 'title', 'due', 'priority', 'tags')
OUTCOMES = ('after_failure', 'after_refusal', 'after_write')


class SessionAddTests(TestCase):
    """Unit tests for the add of battodo.tui.session.Session."""

    Author: MagicMock
    current_time: MagicMock

    def setUp(t) -> None:
        for target in ('Author', 'current_time'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        author = Mock(spec=['actor'], actor='agent')
        t.Author.from_config.return_value = author
        t.current_time.return_value = sentinel.now
        t.addition = Mock(
            spec=['progress', *FIELDS, *OUTCOMES],
            progress='adding a task',
            list_name='a-list',
            title='A task',
            due='2026-08-05',
            priority='3',
            tags='a,b',
        )
        t.addition.after_refusal.return_value = Outcome(False, '', ('why',))
        t.session = Session(sentinel.conf)

    def test_accepts_addition(t) -> None:
        with t.subTest('a name that a record can hold'):
            t.session._messages = ('of the last write',)
            ret = t.session.accepts_addition(t.addition)
            t.assertTrue(ret)
            t.assertEqual(t.session.notices, ())

        with t.subTest('a name that fails'):
            t.session.__dict__.pop('actor', None)
            error = TypeError('why')
            t.Author.from_config.side_effect = error

            ret = t.session.accepts_addition(t.addition)

            t.assertFalse(ret)
            t.assertEqual(t.session.notices, ('why',))
            t.addition.after_refusal.assert_called_once_with(error)

        with t.subTest('while another write runs'):
            t.session._running = t.addition
            ret = t.session.accepts_addition(t.addition)
            t.assertFalse(ret)
            t.assertEqual(t.session.notices, ('adding a task',))

    @patch(f'{SRC}.add_item', autospec=True)
    def test_add(t, add_item: MagicMock) -> None:
        add_item.return_value = sentinel.receipt
        with t.subTest('every field'):
            ret = t.session.add(t.addition)

            t.assertIs(ret, t.addition.after_write.return_value)
            t.addition.after_write.assert_called_once_with(sentinel.receipt)
            add_item.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                front_end='tui',
                list_name='a-list',
                title='A task',
                due='2026-08-05',
                priority='3',
                tags='a,b',
            )

        with t.subTest('a title alone'):
            add_item.reset_mock()
            t.addition.configure_mock(due='', priority='', tags='')

            t.session.add(t.addition)

            add_item.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                front_end='tui',
                list_name='a-list',
                title='A task',
                due=None,
                priority=None,
                tags=None,
            )

        for error, expected in (
            (RefusalError('why', field='due'), t.addition.after_refusal),
            (OSError('why'), t.addition.after_failure),
        ):
            with t.subTest(error=error):
                t.addition.reset_mock()
                add_item.side_effect = error

                ret = t.session.add(t.addition)

                t.assertIs(ret, expected.return_value)
                expected.assert_called_once_with(error)
