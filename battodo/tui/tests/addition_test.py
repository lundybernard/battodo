from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ..addition import Addition, Outcome, TaskReceipt

SRC = 'battodo.tui.addition'


class AdditionTests(TestCase):
    """Unit tests for battodo.tui.addition.Addition."""

    def setUp(t) -> None:
        t.addition = Addition('a-list', 'A task')

    def test_has_title(t) -> None:
        for title, expected in (('A task', True), ('', False), (' ', False)):
            with t.subTest(title=title):
                addition = Addition('a-list', title)
                ret = addition.has_title
                t.assertEqual(ret, expected)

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
        for title, name in (
            ('A task', "'A task'"),
            ('', "a new task of the list 'a-list'"),
        ):
            with t.subTest(title=title):
                text.reset_mock()
                field.reset_mock()
                addition = Addition('a-list', title)

                ret = addition.after_refusal(error)

                message = f'{name} is not added: a text'
                expected = Outcome(
                    False, 'a-list', (message,), field='a field'
                )
                t.assertEqual(ret, expected)
                text.assert_called_once_with(error)
                field.assert_called_once_with(error)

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
                t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

    def test_after_write(t) -> None:
        receipt = TaskReceipt(
            None, 'ab12cd', ('a line',), Path('a-list.md'), ('a', 'b')
        )
        ret = t.addition.after_write(receipt)
        summary = "'A task' is added to the list 'a-list' with the id ab12cd"
        expected = Outcome(
            True, 'a-list', ('a', 'b'), summary, task_id='ab12cd'
        )
        t.assertEqual(ret, expected)
