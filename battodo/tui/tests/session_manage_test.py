from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import LastSubtaskError, RefusalError, Session

SRC = 'battodo.tui.session'
CALLS = ('annotate_item', 'complete_item', 'update_item')
OUTCOMES = ('after_change', 'after_failure', 'after_refusal', 'after_write')


class SessionManageTests(TestCase):
    """Unit tests for battodo.tui.session.Session.manage."""

    get_item: MagicMock
    annotate_item: MagicMock
    complete_item: MagicMock
    update_item: MagicMock

    def setUp(t) -> None:
        for target in ('get_item', 'get_lists', *CALLS):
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
            spec=[
                'task_id',
                'close_refusal',
                'end',
                'closing',
                'edit',
                'date',
                'given_note',
                'given_attrs',
                'over',
                'below',
                'asked',
                *OUTCOMES,
            ],
            task_id='ab12cd',
            close_refusal='',
            end=Mock(spec=['closes'], closes=True),
            closing=Mock(
                spec=['task_id', 'scratch', 'confirms'],
                task_id='ab12cd',
                scratch=sentinel.scratch,
            ),
            edit=Mock(
                spec=['task_id', 'given', 'is_changed'], task_id='ab12cd'
            ),
            date='',
            given_note='A note',
            given_attrs='cost=4.50',
            asked=None,
        )
        t.change.closing.confirms.return_value = False
        t.change.edit.given.side_effect = lambda name, empty='a word': name
        # The same change over a new read is an equal one.
        t.change.over.return_value = t.change
        t.change.below.return_value = t.change
        t.enterContext(patch.object(Session, 'today', sentinel.today))
        t.session = Session(sentinel.conf)

    def test_manage(t) -> None:
        texts = {'note': 'A note', 'attrs': 'cost=4.50'}
        common = {'front_end': 'tui', 'selector': 'ab12cd'}
        names = (
            *('title', 'due', 'priority', 'tags', 'loe', 'repeat'),
            'description',
        )
        fields = {name: name for name in names}
        update = {**fields, 'reopen': False, 'date': ''}
        for label, closes, is_changed, attrs, call, expected in (
            (
                # The library refuses a day that is empty.
                'a close, with the day as the user typed it',
                *(True, True, 'cost=4.50', 'complete_item'),
                {
                    'scratch': sentinel.scratch,
                    'exact_id': True,
                    'last_subtask': 'refuse',
                    'date': '',
                    **texts,
                },
            ),
            (
                'changed fields, a note and details',
                *(False, True, 'cost=4.50', 'update_item'),
                {**update, **texts},
            ),
            (
                'changed fields and a note',
                *(False, True, None, 'update_item'),
                {**update, 'note': 'A note', 'attrs': None},
            ),
            (
                'a note and details',
                *(False, False, 'cost=4.50', 'update_item'),
                {**update, **texts},
            ),
            (
                'a note alone',
                *(False, False, None, 'annotate_item'),
                {'text': 'A note', 'date': '', 'exact_id': True},
            ),
        ):
            with t.subTest(label):
                t.reset()
                t.change.end.closes = closes
                t.change.edit.is_changed = is_changed
                t.change.given_attrs = attrs

                ret = t.session.manage(t.change)

                t.assertIs(ret, t.change.after_write.return_value)
                receipt = getattr(t, call).return_value
                t.change.after_write.assert_called_once_with(
                    receipt,
                    today=sentinel.today,
                    reopened=t.session._reopened,
                )
                t.get_item.assert_called_once_with(
                    sentinel.conf,
                    sentinel.now,
                    selector='ab12cd',
                    exact_id=True,
                )
                t.change.over.assert_called_once_with('a-list', sentinel.node)
                getattr(t, call).assert_called_once_with(
                    sentinel.conf, sentinel.now, **common, **expected
                )
                count = sum(getattr(t, each).call_count for each in CALLS)
                t.assertEqual(count, 1)

        t.change.end.closes = True
        last = LastSubtaskError(
            'A parent', 'ta01ab', repeats=False, subtask_count=1
        )
        for error, after in (
            (RefusalError('why', field='date'), t.change.after_refusal),
            (last, t.change.after_refusal),
            (OSError('why'), t.change.after_failure),
        ):
            with t.subTest('a write that fails', error=error):
                t.reset()
                t.complete_item.side_effect = error

                ret = t.session.manage(t.change)

                t.assertIs(ret, after.return_value)
                after.assert_called_once_with(error)
                t.assertEqual(t.complete_item.call_count, 1)

        with t.subTest('a subtask with an open subtask of its own'):
            t.reset()
            t.change.close_refusal = 'why not'

            ret = t.session.manage(t.change)

            t.assertIs(ret, t.change.after_refusal.return_value)
            (error,) = t.change.after_refusal.call_args.args
            t.assertEqual(str(error), 'why not')
            t.complete_item.assert_not_called()

        with t.subTest('a task that changed'):
            t.reset()
            found = Mock(spec=['after_change'])
            t.change.below.return_value = found

            ret = t.session.manage(t.change)

            t.assertIs(ret, found.after_change.return_value)
            t.complete_item.assert_not_called()

        with t.subTest('a task that is not open any more'):
            t.reset()
            error = RefusalError('why', field='selector')
            t.get_item.side_effect = error

            ret = t.session.manage(t.change)

            t.assertIs(ret, t.change.after_refusal.return_value)
            t.complete_item.assert_not_called()

    def reset(t) -> None:
        """Forget each call, for the next subtest."""
        mocks: tuple[Any, ...] = (t.get_item, t.change.over)
        after = (getattr(t.change, name) for name in OUTCOMES)
        for each in (*mocks, *after, *(getattr(t, name) for name in CALLS)):
            each.reset_mock()
