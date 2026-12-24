"""Contract tests for the task lookup, against real list files.

Inputs are a real directory holding real todo lists. This layer asserts
state; interaction checks stay in the isolation tests beside the code.
"""

from unittest import TestCase

from battodo.lists import TodoSource
from battodo.selector import TaskSelection
from tests.selections import a_selector_source


class TaskSelectionTests(TestCase):
    """Contract tests for battodo.selector.TaskSelection."""

    def setUp(t) -> None:
        t.dir = a_selector_source(t)

    def test_records(t) -> None:
        with t.subTest('every open task the selector reaches, at any depth'):
            ret = TaskSelection(TodoSource(t.dir), 'one of').records

            t.assertEqual(
                [record.title for record in ret],
                [
                    'The top one of three',
                    'A nested one of three',
                    'The low one of three',
                ],
            )

        with t.subTest('a checked task is not open'):
            ret = TaskSelection(TodoSource(t.dir), 'A closed step').records
            t.assertEqual(ret, [])

        with t.subTest('an id narrows out the titles that quote it'):
            ret = TaskSelection(TodoSource(t.dir), 'pt01ab').records

            t.assertEqual(
                [record.title for record in ret],
                ['A parent task'],
            )

        with t.subTest('the id of a checked task leaves the titles'):
            ret = TaskSelection(TodoSource(t.dir), 'cs01ab').records

            t.assertEqual(
                [record.title for record in ret],
                ['A quote of cs01ab'],
            )

        with t.subTest('a part of an id names only the titles that hold it'):
            ret = TaskSelection(TodoSource(t.dir), 'pt01').records

            t.assertEqual(
                [record.title for record in ret],
                ['A quote of pt01ab'],
            )

        with t.subTest('an id in another case is no id'):
            ret = TaskSelection(TodoSource(t.dir), 'TO01AB').records
            t.assertEqual(ret, [])

    def test_record(t) -> None:
        with t.subTest('by id, with the list that holds it'):
            record = TaskSelection(TodoSource(t.dir), 'pt01ab').record
            t.assertEqual(record.title, 'A parent task')
            t.assertEqual(record.path.name, 'work.md')

        with t.subTest('by part of a title, case-insensitively'):
            record = TaskSelection(TodoSource(t.dir), 'A PARENT t').record
            t.assertEqual(record.title, 'A parent task')

        with t.subTest('a subtask, which has no id to be found by'):
            record = TaskSelection(TodoSource(t.dir), 'the low one').record

            t.assertEqual(
                [task.title for task in record.ancestry],
                [
                    'A parent task',
                    'A nested one of three',
                    'The low one of three',
                ],
            )
