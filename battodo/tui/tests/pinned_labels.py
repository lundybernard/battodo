"""The labels that the tests of the terminal UI expect.

A test runs with these, so a change of a shipped label fails no test of
another behaviour.
"""

from unittest import TestCase
from unittest.mock import patch

from ..labels import LABELS

PINNED = {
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


def pin_labels(t: TestCase) -> None:
    """Give each field its label in `PINNED`, for a test."""
    t.enterContext(patch.dict(LABELS, PINNED))
