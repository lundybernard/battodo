from unittest import TestCase
from unittest.mock import patch

from ..labels import LABEL_WIDTH, LABELS, mark
from .pinned_labels import PINNED


class LabelsTests(TestCase):
    """Unit tests for battodo.tui.labels.LABELS."""

    maxDiff = None

    def test_text(t) -> None:
        # The one test that a change of a label changes too.
        expected = {
            'list_name': 'List',
            'task_id': 'ID',
            'task': 'Task',
            'subtask': 'Subtask',
            'parent': 'Parent',
            'parent_id': 'Parent ID',
            'title': 'Title',
            'rank': 'Rank',
            'priority': 'Priority',
            'loe': 'Effort',
            'due': 'Due',
            'subtask_due': 'Subtask due',
            'repeat': 'Repeat',
            'tags': 'Tags',
            'added': 'Added',
            'description': 'Description',
            'text': 'Note',
            'subtasks': 'Subtasks',
            'also_opens': 'Also opens',
            'writer': 'Recorded as',
        }
        t.assertEqual(LABELS, expected)

    def test_width(t) -> None:
        for name, label in LABELS.items():
            with t.subTest(name):
                # The gap holds the ` !` of a refused field.
                t.assertLessEqual(len(f'{label} !'), LABEL_WIDTH)

    def test_pinned(t) -> None:
        # Without its pin, a new label fails tests of another behaviour later.
        t.assertEqual(LABELS.keys(), PINNED.keys())


class MarkTests(TestCase):
    """Unit tests for battodo.tui.labels.mark."""

    @patch.dict(LABELS, {'a_field': 'A label'})
    def test_width(t) -> None:
        ret = mark('a_field')
        t.assertEqual(ret, 'A label      ')
