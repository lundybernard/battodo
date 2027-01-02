from dataclasses import replace
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..closing import LastSubtaskError
from ..key_table import Act
from ..managing import Edit, Managing, Outcome, TaskReceipt
from ..managing_page import ManagingPage
from ..session import Session
from .pinned_labels import pin_labels

SRC = 'battodo.tui.session'
TODAY = '2026-08-05'
ALSO = "'A step' is not closed: its close also completes the parent task"
AGAIN = 'Press a key again to close both'
ALL = 'Press a key again to close them all'


def last(title: str = 'A task', *, repeats: bool = False) -> LastSubtaskError:
    """The refusal to close the last subtask of a task."""
    return LastSubtaskError(title, 'ab12cd', repeats=repeats, subtask_count=2)


def step() -> Managing:
    """The form that closes a subtask of a task, as done."""
    node = Mock(
        spec=['task_id', 'title', 'fields', 'description'],
        task_id='st01ab',
        title='A step',
        fields={},
        description=None,
    )
    edit = Edit.of_task('a-list', node, is_subtask=True)
    return Managing(edit, 0, None, TODAY, 'done', TODAY, above=('A task',))


class ManagingLastTests(TestCase):
    """Unit tests for battodo.tui.managing.Managing of a last subtask."""

    maxDiff = None

    def setUp(t) -> None:
        pin_labels(t)
        rows = {'save': Act(('a key',), 'Save', '')}
        t.enterContext(patch.dict('battodo.tui.key_table.TABLE', rows))
        t.change = step()

    def test_below(t) -> None:
        task = Mock(
            spec=['title', 'open_subtasks'],
            title='Another',
            open_subtasks=['the group', 'the step', 'one more'],
        )
        group = Mock(spec=['title', 'done'], title='A group', done=False)

        ret = t.change.below([task, group])

        expected = (('A group', 'Another'), 1)
        t.assertEqual((ret.above, ret.others), expected)
        closing = ret.closing
        t.assertEqual((closing.above, closing.others), expected)

    def test_filled(t) -> None:
        asked = replace(t.change, asked=t.change.closing)
        for label, texts, expected in (
            ('the same texts', {'date': TODAY, 'due': ''}, asked.asked),
            ('another note', {'date': TODAY, 'note': 'Later'}, None),
            ('another due date', {'due': '2026-08-20'}, None),
        ):
            with t.subTest(label):
                ret = asked.filled(texts)
                t.assertIs(ret.asked, expected)

    def test_after_refusal(t) -> None:
        for label, change, error, expected in (
            ('the last one', {}, last(), f"{ALSO} 'A task'. {AGAIN}"),
            (
                'below two groups',
                {'above': ('A group', 'x' * 20 + 'y' * 20, 'A task')},
                last(),
                (
                    f"{ALSO} 'A task', and each subtask between the two: "
                    f"'A group', '{'x' * 14}…{'y' * 14}'. {ALL}"
                ),
            ),
            (
                'with two others, and the task repeats',
                {'others': 2},
                last(repeats=True),
                (
                    f"{ALSO} 'A task'. 2 open subtasks below ticked ones are "
                    'removed too. The parent task opens again with its next '
                    f'due date, and its 2 subtasks are removed. {AGAIN}'
                ),
            ),
        ):
            with t.subTest(label):
                changed: dict[str, Any] = change
                ret = replace(t.change, **changed).after_refusal(error)

                t.assertEqual(ret.messages, (expected,))
                assert isinstance(ret.asks, Managing)
                assert ret.asks.asked is not None
                t.assertIs(ret.asks.asked.last, error)
                t.assertEqual(
                    (ret.written, ret.field, ret.asks), (False, None, t.change)
                )

        with t.subTest('after another question'):
            asked = replace(t.change, asked=t.change.closing)

            ret = asked.after_refusal(last())

            changed_task = 'The task changed: read this question again.'
            t.assertEqual(
                ret.messages, (changed_task, f"{ALSO} 'A task'. {AGAIN}")
            )

    def test_after_change(t) -> None:
        # The question goes away, so that no next save answers it.
        asked = replace(
            t.change, asked=t.change.closing, before=t.change._shown
        )
        ret = asked.after_change()
        assert isinstance(ret.asks, Managing)
        t.assertIsNone(ret.asks.asked)

    def test_after_write(t) -> None:
        receipt = Mock(
            spec=TaskReceipt, entries=['a', 'b'], task=None, warnings=('why',)
        )

        ret = t.change.after_write(receipt, TODAY)

        summary = "'A step' is completed, and with it 'A task'"
        t.assertEqual((ret.summary, ret.messages), (summary, ('why',)))
        t.assertIs(ret.stays, False)


class ManagingPageLastTests(TestCase):
    """Unit tests for battodo.tui.managing_page.ManagingPage after a question."""

    def test_after(t) -> None:
        pin_labels(t)
        change = step()
        asked = replace(change, asked=change.closing)
        page = ManagingPage(asked, 'agent', sentinel.write)
        for label, asks, expected in (
            ('a message without a question', None, None),
            ('a question', asked, asked.asked),
        ):
            with t.subTest(label):
                outcome = Outcome(False, 'a-list', ('why',), asks=asks)

                ret = page.after(outcome)

                t.assertEqual(ret.change, change)
                t.assertIs(ret.change.asked, expected)

        with t.subTest('a close that can be done or not'):
            unsure = Outcome(False, 'a-list', ('why',), unsure=True)
            refused = Outcome(False, 'a-list', ('why',))

            ret = page.after(unsure)
            # A refusal of the next save says nothing of the first one.
            later = ret.after(refused)

            t.assertEqual(ret.change, change)
            t.assertIsNone(ret.change.asked)
            refusal = (
                'A save has no known result. Look at the task. escape goes '
                'back.'
            )
            t.assertEqual(ret.leave.refusal, refusal)
            t.assertEqual(later.leave.refusal, refusal)

    def test_unasked(t) -> None:
        change = step()
        page = ManagingPage(change, 'agent', sentinel.write)
        with t.subTest('no question'):
            ret = page.unasked()
            t.assertIs(ret, page)

        with t.subTest('a question'):
            page.change = replace(change, asked=change.closing)

            ret = page.unasked()

            t.assertEqual(ret.change, change)
            t.assertIsNone(ret.change.asked)
            t.assertIs(ret._write, sentinel.write)


class SessionManageLastTests(TestCase):
    """Unit tests for battodo.tui.session.Session.manage of a last subtask."""

    complete_item: MagicMock
    get_item: MagicMock
    get_lists: MagicMock

    def setUp(t) -> None:
        pin_labels(t)
        for target in ('complete_item', 'get_item', 'get_lists'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        # The change of the test holds what the read of the subtask gives.
        t.enterContext(
            patch.object(
                Session,
                '_found_edit',
                autospec=True,
                side_effect=lambda session, change: change,
            )
        )
        t.enterContext(patch.object(Session, 'today', TODAY))
        t.enterContext(patch.object(Session, '_now', sentinel.now))
        t.receipt = Mock(
            spec=TaskReceipt, entries=['a', 'b'], task=None, warnings=()
        )
        t.get_item.return_value = Mock(
            spec=['node'], node=Mock(spec=['due'], due='2026-08-12')
        )
        t.session = Session(sentinel.conf)

    def test_manage(t) -> None:
        change = step()
        error = last(repeats=True)
        asked = replace(change, asked=replace(change.closing, last=error))
        done = "'A step' is completed, and with it 'A task'"
        again = "'A task' repeats: it is open again, and due 2026-08-12"
        for label, request, found, calls, expected in (
            ('no question before', change, error, ['refuse'], None),
            ('the same question', asked, error, ['refuse', 'finish'], again),
            (
                'another question',
                *(asked, last('Renamed', repeats=True), ['refuse'], None),
            ),
        ):
            with t.subTest(label):
                t.complete_item.reset_mock()
                t.complete_item.side_effect = [found, t.receipt]

                ret = t.session.manage(request)

                given = [
                    each.kwargs['last_subtask']
                    for each in t.complete_item.call_args_list
                ]
                t.assertEqual(given, calls)
                t.assertIs(ret.written, expected is not None)
                if expected:
                    t.assertEqual(ret.notices, (done, expected))
