from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from ..addition import Addition, Outcome, Parent, TaskReceipt

SRC = 'battodo.tui.addition'


class AdditionTests(TestCase):
    """Unit tests for battodo.tui.addition.Addition."""

    def setUp(t) -> None:
        t.addition = Addition('a-list', 'A task')
        t.subtask = Addition(
            'a-list', 'A step', parent=Parent('ab12cd', 'A task')
        )

    def test_has_title(t) -> None:
        for title, expected in (('A task', True), ('', False), (' ', False)):
            with t.subTest(title=title):
                addition = Addition('a-list', title)
                ret = addition.has_title
                t.assertEqual(ret, expected)

    def test_kind(t) -> None:
        for addition, expected in (
            (t.addition, 'task'),
            (t.subtask, 'subtask'),
        ):
            with t.subTest(expected):
                ret = addition.kind
                t.assertEqual(ret, expected)

    def test_refusal(t) -> None:
        for label, addition in (
            ('a task', t.addition),
            ('a subtask of a task with an id', t.subtask),
        ):
            with t.subTest(label):
                ret = addition.refusal
                t.assertEqual(ret, '')

        with t.subTest('a subtask of a task without an id'):
            addition = Addition('a-list', parent=Parent('', 'A task'))

            ret = addition.refusal

            expected = (
                "'A task' takes no subtask here: it has no id. On the command "
                "line, a note gives it one: btodo task '<a part of its "
                "title>' note '<a note>'"
            )
            t.assertEqual(ret, expected)

    def test_below(t) -> None:
        for task_id, expected in (('ef56ab', 'ef56ab'), (None, '')):
            with t.subTest(task_id=task_id):
                task = Mock(
                    spec=['task_id', 'title'], task_id=task_id, title='A chore'
                )
                parent = Parent(expected, 'A chore')

                ret = t.subtask.below('b-list', task)

                t.assertEqual(ret, Addition('b-list', 'A step', parent=parent))

    def test_progress(t) -> None:
        ret = t.addition.progress
        expected = (
            "adding 'A task': a quit waits for the end of this write, and no "
            'other write starts before it'
        )
        t.assertEqual(ret, expected)

    def test_after_refusal(t) -> None:
        error = OSError()
        text = t.enterContext(patch(f'{SRC}.refusal_text', autospec=True))
        field = t.enterContext(patch(f'{SRC}.refused_field', autospec=True))
        text.return_value, field.return_value = 'a text', 'a field'
        parent = Parent('ab12cd', 'A task')
        for addition, name in (
            (Addition('a-list', 'A task'), "'A task'"),
            (Addition('a-list'), "a new task of the list 'a-list'"),
            (
                Addition('a-list', parent=parent),
                "a new subtask of the task 'A task'",
            ),
        ):
            with t.subTest(name):
                text.reset_mock()
                field.reset_mock()

                ret = addition.after_refusal(error)

                message = f'{name} is not added: a text'
                expected = Outcome(
                    False, 'a-list', (message,), field='a field'
                )
                t.assertEqual(ret, expected)
                text.assert_called_once_with(error)
                field.assert_called_once_with(error)

        with t.subTest('a parent that is not open any more'):
            text.reset_mock()
            field.return_value = 'selector'

            ret = t.subtask.after_refusal(OSError('why'))

            message = "'A step' is not added: parent 'A task': why"
            expected = Outcome(False, 'a-list', (message,), field='selector')
            t.assertEqual(ret, expected)
            text.assert_not_called()

    def test_after_change(t) -> None:
        message = (
            "'A step' is not added: the title or the list of its parent task "
            "changed. Press ctrl+s again to add it to the task 'A task' of the "
            "list 'a-list'"
        )
        expected = Outcome(False, 'a-list', (message,), asks=t.subtask)

        ret = t.subtask.after_change()

        t.assertEqual(ret, expected)

    def test_after_failure(t) -> None:
        for error, reason in (
            (OSError('why'), 'why'),
            (KeyError(), 'KeyError'),
        ):
            with t.subTest(error=error):
                ret = t.addition.after_failure(error)
                message = (
                    f"'A task' can be in the list 'a-list' or not: {reason}; "
                    'look at the list before you send the form again'
                )
                expected = Outcome(
                    False,
                    'a-list',
                    (message,),
                    unsure=True,
                    leave_row='unsure_list',
                )
                t.assertEqual(ret, expected)

        with t.subTest('a subtask'):
            ret = t.subtask.after_failure(OSError('why'))
            message = (
                "'A step' can be in the task 'A task' or not: why; look at "
                'the task before you send the form again'
            )
            expected = Outcome(
                False, 'a-list', (message,), unsure=True, leave_row='unsure'
            )
            t.assertEqual(ret, expected)

    def test_after_write(t) -> None:
        receipt = TaskReceipt(
            None, 'ab12cd', ('a line',), Path('a-list.md'), ('a', 'b')
        )
        for addition, summary in (
            (
                t.addition,
                "'A task' is added to the list 'a-list' with the id ab12cd",
            ),
            (
                t.subtask,
                "'A step' is added to the task 'A task' with the id ab12cd",
            ),
        ):
            with t.subTest(addition.title):
                ret = addition.after_write(receipt)
                expected = Outcome(
                    True, 'a-list', ('a', 'b'), summary, task_id='ab12cd'
                )
                t.assertEqual(ret, expected)
