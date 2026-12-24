"""Contract tests for TaskEdit, against real files."""

from typing import Any
from unittest import TestCase

from battodo.mutate.task_edit import TaskEdit
from battodo.task import Task
from tests.samples import TODAY, a_fielded_source, a_task, supplied_edit


class TaskEditTests(TestCase):
    """Contract tests for battodo.mutate.task_edit.TaskEdit."""

    def setUp(t) -> None:
        # The task with every field, and a task that carries no repeat
        # and no description.
        source = a_fielded_source(t)
        t.task = a_task(source, 'ef01ab', TODAY)
        t.bare = a_task(source, 'A task with no id', TODAY)

    def test_fields(t) -> None:
        cases = {
            'a new value is a change': (
                t.task,
                {'P': '5'},
                {'P': '5'},
            ),
            'each value the task holds is no change': (
                t.task,
                {'P': '2', 'DUE': '20260901', 'REPEAT': '7d', 'TAGS': 'a-tag'},
                {},
            ),
            'a clear of a field the task carries is a change': (
                t.task,
                {'REPEAT': 'None'},
                {'REPEAT': None},
            ),
            'a clear of a field the task does not carry is not': (
                t.bare,
                {'REPEAT': 'None'},
                {},
            ),
            'a clear of a due date and tags the task carries is a change': (
                t.task,
                {'DUE': 'None', 'TAGS': 'None'},
                {'DUE': None, 'TAGS': None},
            ),
            'a clear of a due date and tags it does not carry is not': (
                t.bare,
                {'DUE': 'None', 'TAGS': 'None'},
                {},
            ),
        }
        for name, (task, fields, expected) in cases.items():
            with t.subTest(name):
                edit = edit_of(task, fields)
                ret = edit.fields
                t.assertEqual(ret, expected)

    def test_empty(t) -> None:
        with t.subTest('an edit that names only what the task holds: empty'):
            edit = edit_of(
                t.task,
                {'P': '2', 'DUE': '20260901'},
                'A task with every field',
                'A description line, indented by hand.',
            )
            ret = edit.empty
            t.assertIs(ret, True)

        with t.subTest('an edit that clears the description: not empty'):
            edit = edit_of(t.task, description='None')
            ret = edit.empty
            t.assertIs(ret, False)

    def test_delta(t) -> None:
        held_title = 'A task with every field'
        held_description = 'A description line, indented by hand.'
        # Each case: the edit, the fields written, the delta.
        cases: dict[str, tuple[TaskEdit, dict[str, str | None], Any]] = {
            'each written field, the title, the description': (
                edit_of(
                    t.task, title='A new title', description='A new line.'
                ),
                {'P': '5', 'DUE': '2026-09-01'},
                {
                    'P': ['2', '5'],
                    'DUE': ['2026-09-01', '2026-09-01'],
                    'title': ['A task with every field', 'A new title'],
                    'description': [
                        'A description line, indented by hand.',
                        'A new line.',
                    ],
                },
            ),
            'a cleared description, against null': (
                edit_of(t.task, description=''),
                {},
                {
                    'description': [
                        'A description line, indented by hand.',
                        None,
                    ],
                },
            ),
            'nothing that the task holds': (
                edit_of(
                    t.task, title=held_title, description=held_description
                ),
                {},
                {},
            ),
            'a title that changes the task': (
                edit_of(t.task, title='A new title'),
                {},
                {'title': ['A task with every field', 'A new title']},
            ),
            'no title, where the task holds it': (
                edit_of(t.task, title=held_title),
                {},
                {},
            ),
            'no title, where it holds it, a trailing space aside': (
                edit_of(t.task, title='A task with every field '),
                {},
                {},
            ),
            'a description that changes the task': (
                edit_of(t.task, description='A new line.'),
                {},
                {
                    'description': [
                        'A description line, indented by hand.',
                        'A new line.',
                    ],
                },
            ),
            'no description, where the task holds it, as the file indents it': (
                edit_of(t.task, description=held_description),
                {},
                {},
            ),
            'no description, where it clears a task with none': (
                edit_of(t.bare, description='None'),
                {},
                {},
            ),
        }
        for name, (edit, written, expected) in cases.items():
            with t.subTest(name):
                ret = edit.delta(written, None)
                t.assertEqual(ret, expected)

        with t.subTest('the list last, where the task joins another one'):
            renamed = edit_of(t.task, title='A new title')

            ret = renamed.delta({'P': '5'}, ('a-list', 'another-list'))

            in_order = [
                ('P', ['2', '5']),
                ('title', ['A task with every field', 'A new title']),
                ('list', ['a-list', 'another-list']),
            ]
            t.assertEqual([*ret.items()], in_order)


def edit_of(
    task: Task,
    fields: dict[str, str] | None = None,
    title: str | None = None,
    description: str | None = None,
) -> TaskEdit:
    """The edit of `task` that names these values, and no list."""
    return TaskEdit(supplied_edit(fields or {}, title, description), task)
