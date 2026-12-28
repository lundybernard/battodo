from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import Outcome, RefusalError, Session

SRC = 'battodo.tui.session'
# What a write reads of a new task.
FIELDS = (
    'list_name',
    'title',
    'due',
    'priority',
    'tags',
    'loe',
    'repeat',
    'description',
    'parent',
)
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
            title='A title',
        )
        t.subtask = Mock(spec=['below', *FIELDS, *OUTCOMES], title='A title')
        # The constructor of a mock takes `parent` for itself.
        t.addition.parent = None
        t.subtask.parent = Mock(spec=['task_id'], task_id='ab12cd')
        t.addition.after_refusal.return_value = Outcome(False, '', ('why',))
        t.session = Session(sentinel.conf)

    def test_accepts_form(t) -> None:
        with t.subTest('a name that a record can hold'):
            t.session._messages = ('of the last write',)
            ret = t.session.accepts_form(t.addition)
            t.assertTrue(ret)
            t.assertEqual(t.session.notices, ())

        with t.subTest('a name that fails'):
            t.session.__dict__.pop('actor', None)
            error = TypeError('why')
            t.Author.from_config.side_effect = error

            ret = t.session.accepts_form(t.addition)

            t.assertFalse(ret)
            t.assertEqual(t.session.notices, ('why',))
            t.addition.after_refusal.assert_called_once_with(error)

        with t.subTest('while another write runs'):
            t.session._running = t.addition
            ret = t.session.accepts_form(t.addition)
            t.assertFalse(ret)
            t.assertEqual(t.session.notices, ('adding a task',))

    @patch(f'{SRC}.add_subtask', autospec=True)
    @patch(f'{SRC}.add_item', autospec=True)
    @patch(f'{SRC}.get_item', autospec=True)
    def test_add(
        t, get_item: MagicMock, add_item: MagicMock, add_subtask: MagicMock
    ) -> None:
        # The addition below the parent of a new read is the same one.
        below = t.subtask.below
        below.return_value = t.subtask
        get_item.return_value = Mock(
            spec=['category', 'node'], category='a-list', node=sentinel.node
        )

        for label, addition, write, texts, expected in (
            (
                'a task with every field',
                t.addition,
                add_item,
                {
                    'due': '2026-08-05',
                    'priority': '3',
                    'tags': 'a,b',
                    'loe': '5',
                    'repeat': '1w',
                    'description': 'c\nd',
                },
                {
                    'list_name': 'a-list',
                    'due': '2026-08-05',
                    'priority': '3',
                    'tags': 'a,b',
                    'loe': '5',
                    'repeat': '1w',
                    'description': 'c\nd',
                },
            ),
            (
                'a task with a title alone',
                t.addition,
                add_item,
                {
                    'due': '',
                    'priority': '',
                    'tags': '',
                    'loe': '',
                    'repeat': '',
                    'description': '',
                },
                {
                    'list_name': 'a-list',
                    'due': None,
                    'priority': None,
                    'tags': None,
                    'loe': None,
                    'repeat': None,
                    'description': None,
                },
            ),
            (
                'a subtask with every field',
                t.subtask,
                add_subtask,
                {
                    'due': '2026-08-05',
                    'tags': 'a,b',
                    'loe': '5',
                    'repeat': '1w',
                    'description': 'c\nd',
                },
                {
                    'selector': 'ab12cd',
                    'exact_id': True,
                    'due': '2026-08-05',
                    'tags': 'a,b',
                    'loe': '5',
                    'repeat': '1w',
                    'description': 'c\nd',
                },
            ),
            (
                'a subtask with a title alone',
                t.subtask,
                add_subtask,
                {
                    'due': '',
                    'tags': '',
                    'loe': '',
                    'repeat': '',
                    'description': '',
                },
                {
                    'selector': 'ab12cd',
                    'exact_id': True,
                    'due': None,
                    'tags': None,
                    'loe': None,
                    'repeat': None,
                    'description': None,
                },
            ),
        ):
            with t.subTest(label):
                addition.reset_mock()
                write.reset_mock()
                addition.configure_mock(**texts)

                ret = t.session.add(addition)

                t.assertIs(ret, addition.after_write.return_value)
                addition.after_write.assert_called_once_with(
                    write.return_value
                )
                write.assert_called_once_with(
                    sentinel.conf,
                    sentinel.now,
                    front_end='tui',
                    title='A title',
                    **expected,
                )

        with t.subTest('the read of the parent'):
            get_item.reset_mock()
            below.reset_mock()

            t.session.add(t.subtask)

            get_item.assert_called_once_with(
                sentinel.conf, sentinel.now, selector='ab12cd', exact_id=True
            )
            below.assert_called_once_with('a-list', sentinel.node)

        for addition, write in (
            (t.addition, add_item),
            (t.subtask, add_subtask),
        ):
            for error, after in (
                (RefusalError('why', field='due'), addition.after_refusal),
                (OSError('why'), addition.after_failure),
            ):
                with t.subTest('a write that fails', write=write, error=error):
                    addition.reset_mock()
                    write.side_effect = error

                    ret = t.session.add(addition)

                    t.assertIs(ret, after.return_value)
                    after.assert_called_once_with(error)

        with t.subTest('a parent that changed'):
            add_subtask.reset_mock()
            below.return_value = Mock(spec=['after_change'])

            ret = t.session.add(t.subtask)

            t.assertIs(ret, below.return_value.after_change.return_value)
            below.return_value.after_change.assert_called_once_with()
            add_subtask.assert_not_called()

        for error in (RefusalError('why', field='selector'), OSError('why')):
            with t.subTest('a read that fails', error=error):
                t.subtask.reset_mock()
                add_subtask.reset_mock()
                get_item.side_effect = error

                ret = t.session.add(t.subtask)

                t.assertIs(ret, t.subtask.after_refusal.return_value)
                t.subtask.after_refusal.assert_called_once_with(error)
                add_subtask.assert_not_called()
