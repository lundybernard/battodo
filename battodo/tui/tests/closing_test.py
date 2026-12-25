from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from ..closing import Closing, Outcome, RefusalError, TaskReceipt


class ClosingTests(TestCase):
    """Unit tests for battodo.tui.closing.Closing."""

    def setUp(t) -> None:
        t.closing = Closing('a-list', 'ab12cd', 'A task', scratch=False)

    def test_of_task(t) -> None:
        task = Mock(
            spec=['task_id', 'title', 'due', 'open_subtasks', 'added'],
            task_id='ab12cd',
            title='A task',
            due='2026-08-05',
            open_subtasks=['a step', 'another step'],
            added='2026-08-01',
        )
        for task_id, expected in (('ab12cd', 'ab12cd'), (None, '')):
            with t.subTest(task_id=task_id):
                task.task_id = task_id

                ret = Closing.of_task('a-list', task, scratch=True)

                t.assertEqual(
                    ret,
                    Closing(
                        'a-list',
                        expected,
                        'A task',
                        scratch=True,
                        due='2026-08-05',
                        subtasks=2,
                        added='2026-08-01',
                    ),
                )

    def test_require_id(t) -> None:
        with t.subTest('a task with an id'):
            t.closing.require_id()

        with t.subTest('a task without an id'):
            closing = Closing('a-list', '', 'A task', scratch=False)

            with t.assertRaises(RefusalError) as caught:
                closing.require_id()

            t.assertEqual(
                str(caught.exception),
                'it has no id. On the command line, a note gives it one: '
                "btodo task '<a part of its title>' note '<a note>'",
            )

    def test_progress(t) -> None:
        for label, title, name in (
            ('a short title', 'A task', "'A task'"),
            ('a long title', 'x' * 99 + 'y' * 99, f"'{'x' * 30}…{'y' * 30}'"),
        ):
            with t.subTest(label):
                closing = Closing('a-list', 'ab12cd', title, scratch=False)
                ret = closing.progress
                t.assertEqual(
                    ret,
                    f'closing {name}: a quit waits for the end of this write, '
                    'and no other write starts before it',
                )

    def test_summary(t) -> None:
        for scratch, expected in (
            (False, "'A task' is completed"),
            (True, "'A task' is scratched"),
        ):
            with t.subTest(scratch=scratch):
                closing = Closing('a-list', 'ab12cd', 'A task', scratch)
                ret = closing.summary
                t.assertEqual(ret, expected)

    def test_after_change(t) -> None:
        ret = t.closing.after_change('b-list')
        message = (
            "'A task' is not closed: its title, its list, a date or the count "
            'of open subtasks changed after the UI last read the task'
        )
        t.assertEqual(ret, Outcome(False, 'b-list', (message,)))

    def test_after_refusal(t) -> None:
        for label, error, reason in (
            ('no field', RefusalError('why'), 'why'),
            (
                'a field of the UI',
                RefusalError('why', field='selector'),
                'id: why',
            ),
            (
                'another field',
                RefusalError('why', field='actor'),
                'actor: why',
            ),
            ('an error of another type', OSError('why'), 'why'),
        ):
            with t.subTest(label):
                ret = t.closing.after_refusal(error)
                message = f"'A task' is not closed: {reason}"
                t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

    def test_after_failure(t) -> None:
        for label, error, reason in (
            ('an error with a text', OSError('why'), 'why'),
            ('an error without a text', KeyError(), 'KeyError'),
        ):
            with t.subTest(label):
                ret = t.closing.after_failure(error)
                message = (
                    f"'A task' can be closed or not: {reason}; look at the "
                    'task before you repeat the change'
                )
                t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

    def test_after_write(t) -> None:
        for label, due, warnings, messages in (
            ('a plain close', None, (), ()),
            ('a warning', None, ('a', 'b'), ('a', 'b')),
            (
                'a repeating task',
                '2026-08-12',
                ('a',),
                (
                    'a',
                    "'A task' repeats: it is open again, and due 2026-08-12",
                ),
            ),
        ):
            with t.subTest(label):
                task = Mock(spec=['due'], due=due) if due else None
                receipt = TaskReceipt(
                    task, 'ab12cd', ('a line',), Path('a-list.md'), warnings
                )

                ret = t.closing.after_write(receipt)

                t.assertEqual(ret, Outcome(True, 'a-list', messages))
