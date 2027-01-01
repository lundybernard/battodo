from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from ..reopening import Outcome, RefusalError, Reopening, TaskReceipt
from .pinned_labels import pin_labels


class ReopeningTests(TestCase):
    """Unit tests for battodo.tui.reopening.Reopening."""

    def setUp(t) -> None:
        pin_labels(t)
        t.reopening = Reopening('a-list', 'st01ab', 'A step')

    def test_of_task(t) -> None:
        task, group = a_node('A task'), a_node('A group')
        ticked = a_node('A ticked group', done=True)
        nearest = a_node('The nearest group', done=True)
        step = a_node('A step', task_id='st01ab', done=True)
        for label, above, groups in (
            ('below an open task', [task], ()),
            ('below an open group', [task, group], ()),
            (
                'below ticked groups',
                [task, ticked, group, nearest],
                ('The nearest group', 'A ticked group'),
            ),
        ):
            with t.subTest(label):
                ret = Reopening.of_task('a-list', [*above, step])
                t.assertEqual(
                    ret, Reopening('a-list', 'st01ab', 'A step', groups)
                )

        with t.subTest('a line without an id'):
            step.task_id = None
            ret = Reopening.of_task('a-list', [task, step])
            t.assertEqual(ret, Reopening('a-list', '', 'A step'))

    def test_require_id(t) -> None:
        with t.subTest('a line with an id'):
            t.reopening.require_id()

        with t.subTest('a line without an id'):
            reopening = Reopening('a-list', '', 'A step')

            with t.assertRaises(RefusalError) as caught:
                reopening.require_id()

            t.assertEqual(
                str(caught.exception),
                'it has no id, and a reopen needs one: add a new subtask '
                'instead',
            )

    def test_progress(t) -> None:
        ret = t.reopening.progress
        t.assertEqual(
            ret,
            "opening 'A step' again: a quit waits for the end of this write, "
            'and no other write starts before it',
        )

    def test_after_change(t) -> None:
        ret = t.reopening.after_change()
        message = (
            "'A step' is not open again: its title, its list or a ticked task "
            'above it changed after the UI last read the line'
        )
        t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

    def test_after_refusal(t) -> None:
        error = RefusalError('why', field='selector')
        ret = t.reopening.after_refusal(error)
        message = "'A step' is not open again: id: why"
        t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

    def test_after_failure(t) -> None:
        for label, error, reason in (
            ('an error with a text', OSError('why'), 'why'),
            ('an error without a text', KeyError(), 'KeyError'),
        ):
            with t.subTest(label):
                ret = t.reopening.after_failure(error)
                message = (
                    f"'A step' can be open again or not: {reason}; look at "
                    'the task before you repeat the change'
                )
                t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

    def test_after_write(t) -> None:
        receipt = TaskReceipt(
            None, 'st01ab', ('a line',), Path('a-list.md'), ('a warning',)
        )
        for groups, more in (
            ((), ''),
            (('A group',), ", and with it 'A group'"),
            (('A group', 'Another'), ", and with it 'A group', 'Another'"),
        ):
            with t.subTest(groups=groups):
                reopening = Reopening('a-list', 'st01ab', 'A step', groups)

                ret = reopening.after_write(receipt)

                t.assertEqual(
                    ret,
                    Outcome(
                        True,
                        'a-list',
                        ('a warning',),
                        f"'A step' is open again{more}",
                        stays=True,
                    ),
                )


def a_node(
    title: str, *, task_id: str | None = None, done: bool = False
) -> Mock:
    """The task with this title, as the parser reads it."""
    return Mock(
        spec=['title', 'task_id', 'done'],
        title=title,
        task_id=task_id,
        done=done,
    )
