from pathlib import Path
from unittest import TestCase

from ..refusal import (
    LastSubtaskError,
    NestedMoveError,
    OpenTaskError,
    RefusalError,
    RepeatingSubtaskError,
    UninitializedError,
)


class RefusalErrorTests(TestCase):
    """Unit tests for battodo.refusal.RefusalError."""

    def test___init__(t) -> None:
        with t.subTest('default parameters'):
            ret = RefusalError('a reason')

            t.assertEqual(str(ret), 'a reason')
            t.assertIsNone(ret.field)

        with t.subTest('names the field at fault'):
            ret = RefusalError('a reason', field='a_field')

            t.assertEqual(str(ret), 'a reason')
            t.assertEqual(ret.field, 'a_field')

        with t.subTest('is a ValueError'):
            t.assertIsInstance(ret, ValueError)


class UninitializedErrorTests(TestCase):
    """Unit tests for battodo.refusal.UninitializedError."""

    def test___init__(t) -> None:
        ret = UninitializedError(Path('/a-directory'))

        t.assertEqual(
            str(ret),
            "'/a-directory' is not a btodo source: initialize it, or correct "
            'source_dir',
        )
        t.assertEqual(ret.field, 'source_dir')
        t.assertEqual(ret.path, Path('/a-directory'))


class RepeatingSubtaskErrorTests(TestCase):
    """Unit tests for battodo.refusal.RepeatingSubtaskError."""

    def test___init__(t) -> None:
        ret = RepeatingSubtaskError('A task', "'A step' [ID:st01aa]", 'st01aa')

        t.assertEqual(
            str(ret),
            "'A task' has a repeating subtask, 'A step' [ID:st01aa]: remove "
            'its repeat first',
        )
        t.assertIsNone(ret.field)
        t.assertEqual(ret.title, 'A task')
        t.assertEqual(ret.subtask, "'A step' [ID:st01aa]")
        t.assertEqual(ret.selector, 'st01aa')


class LastSubtaskErrorTests(TestCase):
    """Unit tests for battodo.refusal.LastSubtaskError."""

    def test___init__(t) -> None:
        ret = LastSubtaskError(
            'A task', 'ta01aa', repeats=True, subtask_count=3
        )

        t.assertEqual(
            str(ret), "the close of this subtask also completes 'A task'"
        )
        t.assertEqual(ret.field, 'selector')
        t.assertEqual(ret.title, 'A task')
        t.assertEqual(ret.task_id, 'ta01aa')
        t.assertIs(ret.repeats, True)
        t.assertEqual(ret.subtask_count, 3)


class NestedMoveErrorTests(TestCase):
    """Unit tests for battodo.refusal.NestedMoveError."""

    def test___init__(t) -> None:
        ret = NestedMoveError('A step')

        t.assertEqual(
            str(ret),
            "'A step' is a subtask: only a top-level task moves to another "
            'list',
        )
        t.assertEqual(ret.field, 'list_name')
        t.assertEqual(ret.title, 'A step')


class OpenTaskErrorTests(TestCase):
    """Unit tests for battodo.refusal.OpenTaskError."""

    def test___init__(t) -> None:
        ret = OpenTaskError('a selector')

        t.assertEqual(
            str(ret),
            "'a selector' names an open task: only a closed task reopens "
            'with its subtasks',
        )
        t.assertEqual(ret.field, 'with_subtasks')
        t.assertEqual(ret.selector, 'a selector')
