from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from ..annotation import Annotation, Outcome, TaskReceipt

SRC = 'battodo.tui.annotation'


class AnnotationTests(TestCase):
    """Unit tests for battodo.tui.annotation.Annotation."""

    def setUp(t) -> None:
        t.annotation = Annotation('a-list', 'ab12cd', 'A task', 'A note')
        t.below = Annotation(
            'a-list', 'st01ab', 'A step', 'A note', is_subtask=True
        )

    def test_of_task(t) -> None:
        task = Mock(
            spec=['task_id', 'title'], task_id='ef56ab', title='A chore'
        )
        with t.subTest('default parameters'):
            ret = Annotation.of_task('b-list', task)
            t.assertEqual(ret, Annotation('b-list', 'ef56ab', 'A chore', ''))

        with t.subTest('a task without an id, and a text'):
            task.task_id = None
            ret = Annotation.of_task('b-list', task, 'A note')
            t.assertEqual(ret, Annotation('b-list', '', 'A chore', 'A note'))

        with t.subTest('a subtask'):
            ret = Annotation.of_task('b-list', task, is_subtask=True)
            expected = Annotation('b-list', '', 'A chore', is_subtask=True)
            t.assertEqual(ret, expected)

    def test_kind(t) -> None:
        ret = t.annotation.kind
        t.assertEqual(ret, 'note')

    def test_holder(t) -> None:
        for annotation, expected in (
            (t.annotation, 'task'),
            (t.below, 'subtask'),
        ):
            with t.subTest(expected):
                ret = annotation.holder
                t.assertEqual(ret, expected)

    def test_refusal(t) -> None:
        with t.subTest('a task with an id'):
            ret = t.annotation.refusal
            t.assertEqual(ret, '')

        with t.subTest('a task without an id'):
            ret = Annotation('a-list', '', 'A task').refusal
            expected = (
                "'A task' takes no note here: it has no id. On the command "
                "line, a note gives it one: btodo task '<a part of its "
                "title>' note '<a note>'"
            )
            t.assertEqual(ret, expected)

    def test_has_text(t) -> None:
        for text, expected in (('A note', True), ('', False), (' ', False)):
            with t.subTest(text=text):
                annotation = Annotation('a-list', 'ab12cd', 'A task', text)
                ret = annotation.has_text
                t.assertIs(ret, expected)

    def test_progress(t) -> None:
        ret = t.annotation.progress
        expected = (
            "adding a note to 'A task': a quit waits for the end of this "
            'write, and no other write starts before it'
        )
        t.assertEqual(ret, expected)

    @patch(f'{SRC}.refused_field', autospec=True)
    @patch(f'{SRC}.refusal_text', autospec=True)
    def test_after_refusal(
        t, refusal_text: MagicMock, refused_field: MagicMock
    ) -> None:
        error = OSError()
        refusal_text.return_value = 'a text'
        refused_field.return_value = 'a field'

        ret = t.annotation.after_refusal(error)

        message = "the note is not added to 'A task': a text"
        expected = Outcome(False, 'a-list', (message,), field='a field')
        t.assertEqual(ret, expected)
        refusal_text.assert_called_once_with(error)
        refused_field.assert_called_once_with(error)

    def test_after_change(t) -> None:
        for annotation, holder, name in (
            (t.annotation, 'task', "task 'A task'"),
            (t.below, 'subtask', "subtask 'A step'"),
        ):
            with t.subTest(holder):
                ret = annotation.after_change()

                message = (
                    'the note is not added: the title or the list of its '
                    f'{holder} changed. Press ctrl+s again to add it to the '
                    f"{name} of the list 'a-list'"
                )
                expected = Outcome(
                    False, 'a-list', (message,), asks=annotation
                )
                t.assertEqual(ret, expected)

    def test_after_failure(t) -> None:
        task, history = 'the task', 'the history of the subtask'
        why, unnamed = OSError('why'), KeyError()
        for annotation, title, error, reason, place, row in (
            (t.annotation, 'A task', why, 'why', task, 'unsure'),
            (t.annotation, 'A task', unnamed, 'KeyError', task, 'unsure'),
            (t.below, 'A step', why, 'why', history, 'unsure_history'),
        ):
            with t.subTest(title, error=error):
                ret = annotation.after_failure(error)
                message = (
                    f"the note on '{title}' can be in the journal or not: "
                    f'{reason}; look at {place} before you send the form '
                    'again'
                )
                expected = Outcome(
                    False, 'a-list', (message,), unsure=True, leave_row=row
                )
                t.assertEqual(ret, expected)

    def test_after_write(t) -> None:
        receipt = TaskReceipt(
            None, 'ab12cd', ('a line',), Path('a-list.md'), ('a', 'b')
        )

        ret = t.annotation.after_write(receipt)

        summary = "a note is added to 'A task'"
        t.assertEqual(ret, Outcome(True, 'a-list', ('a', 'b'), summary))
