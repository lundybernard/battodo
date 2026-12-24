from dataclasses import replace
from datetime import date
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, PropertyMock, patch, sentinel

from ..parser import TaskNode, join_description, parse_date


class TaskNodeTests(TestCase):
    """Unit tests for battodo.parser.TaskNode."""

    def setUp(t) -> None:
        t.tk = TaskNode(
            raw_index=2,
            indent=0,
            done=False,
            title='A task',
            fields={'P': '2', 'LOE': '1'},
            raw='- [ ] A task [P:2] [LOE:1]',
            # Default: children=[],
            # Default: note_indices=[],
            # Default: description_lines=[],
        )

    def test_loe(t) -> None:
        with t.subTest('an integer value reads as a number'):
            ret = t.tk.loe
            t.assertEqual(ret, 1)

        with t.subTest('an absent field reads as absent'):
            t.tk.fields = {}
            ret = t.tk.loe
            t.assertIsNone(ret)

        with t.subTest('an empty field reads as absent'):
            t.tk.fields = {'LOE': ''}
            ret = t.tk.loe
            t.assertIsNone(ret)

        with t.subTest('a value that is not an integer reads as absent'):
            t.tk.fields = {'LOE': '?'}
            ret = t.tk.loe
            t.assertIsNone(ret)

    def test_due(t) -> None:
        with t.subTest('the field reads back as it stands'):
            t.tk.fields = {'DUE': '2026-01-01'}
            ret = t.tk.due
            t.assertEqual(ret, '2026-01-01')

        with t.subTest('an absent field reads as absent'):
            t.tk.fields = {}
            ret = t.tk.due
            t.assertIsNone(ret)

    @patch.object(TaskNode, '_readable_dues', new_callable=PropertyMock)
    def test_earliest_due(t, readable_dues: PropertyMock) -> None:
        with t.subTest('the earliest date'):
            readable_dues.return_value = ['2026-01-02', '2026-01-01']
            ret = t.tk.earliest_due
            t.assertEqual(ret, '2026-01-01')

        with t.subTest('the first text of one date in two forms'):
            readable_dues.return_value = ['20260101', '2026-01-01']
            ret = t.tk.earliest_due
            t.assertEqual(ret, '20260101')

        with t.subTest('the stored text where no date can be read'):
            readable_dues.return_value = []
            t.tk.fields = {'DUE': 'YYYY-MM-DD'}

            ret = t.tk.earliest_due

            t.assertEqual(ret, 'YYYY-MM-DD')

        with t.subTest('absent where the task has no due date either'):
            readable_dues.return_value = []
            t.tk.fields = {}

            ret = t.tk.earliest_due

            t.assertIsNone(ret)

    @patch.object(TaskNode, '_open_subtasks', new_callable=PropertyMock)
    def test__readable_dues(t, open_subtasks: PropertyMock) -> None:
        open_subtasks.return_value = [
            Mock(spec=['due'], due='2026-01-01'),
            Mock(spec=['due'], due=None),
            Mock(spec=['due'], due='YYYY-MM-DD'),
        ]

        with t.subTest('the date of the task, then those of its subtasks'):
            t.tk.fields = {'DUE': '2026-01-02'}
            ret = t.tk._readable_dues
            t.assertEqual(ret, ['2026-01-02', '2026-01-01'])

        with t.subTest('a task with no due date adds none'):
            t.tk.fields = {}
            ret = t.tk._readable_dues
            t.assertEqual(ret, ['2026-01-01'])

    def test_added(t) -> None:
        with t.subTest('the field reads back as it stands'):
            t.tk.fields = {'ADDED': '2026-07-01'}
            ret = t.tk.added
            t.assertEqual(ret, '2026-07-01')

        with t.subTest('a hand-written task carries none'):
            t.tk.fields = {}
            ret = t.tk.added
            t.assertIsNone(ret)

    def test_repeat(t) -> None:
        with t.subTest('the field reads back as it stands'):
            t.tk.fields = {'REPEAT': '14d'}
            ret = t.tk.repeat
            t.assertEqual(ret, '14d')

        with t.subTest('an absent field reads as absent'):
            t.tk.fields = {}
            ret = t.tk.repeat
            t.assertIsNone(ret)

    def test_task_id(t) -> None:
        with t.subTest('the field reads back as it stands'):
            t.tk.fields = {'ID': 'zz01ab'}
            ret = t.tk.task_id
            t.assertEqual(ret, 'zz01ab')

        with t.subTest('a task btodo has never touched carries none'):
            t.tk.fields = {}
            ret = t.tk.task_id
            t.assertIsNone(ret)

    def test_tags(t) -> None:
        with t.subTest('a comma-separated value splits'):
            t.tk.fields = {'TAGS': 'first,second'}
            ret = t.tk.tags
            t.assertEqual(ret, ['first', 'second'])

        with t.subTest('an empty entry is dropped'):
            t.tk.fields = {'TAGS': 'first,,second,'}
            ret = t.tk.tags
            t.assertEqual(ret, ['first', 'second'])

        with t.subTest('an absent field gives no tags'):
            t.tk.fields = {}
            ret = t.tk.tags
            t.assertEqual(ret, [])

        with t.subTest('an empty field gives no tags'):
            t.tk.fields = {'TAGS': ''}
            ret = t.tk.tags
            t.assertEqual(ret, [])

    def test_repeating_subtasks(t) -> None:
        step = TaskNode(
            raw_index=3,
            indent=2,
            done=False,
            title='A repeating step',
            fields={'REPEAT': '7d'},
        )
        below = TaskNode(
            raw_index=5,
            indent=4,
            done=False,
            title='A repeating step below',
            fields={'REPEAT': '3d'},
        )
        plain = TaskNode(
            raw_index=4,
            indent=2,
            done=False,
            title='A plain step',
            fields={'LOE': '1'},
            children=[below],
        )

        with t.subTest('a task with no subtask has none'):
            ret = t.tk.repeating_subtasks
            t.assertEqual(ret, [])

        with t.subTest('each open one, at any depth, in file order'):
            t.tk.children = [step, plain]
            ret = t.tk.repeating_subtasks
            t.assertEqual(ret, [step, below])

        with t.subTest('a closed one, or an empty repeat, is none'):
            step.done = True
            below.fields = {'REPEAT': ''}

            ret = t.tk.repeating_subtasks

            t.assertEqual(ret, [])

    def test__open_subtasks(t) -> None:
        below = TaskNode(
            raw_index=4,
            indent=4,
            done=False,
            title='An open step below a closed one',
            fields={},
        )
        closed = TaskNode(
            raw_index=3,
            indent=2,
            done=True,
            title='A closed step',
            fields={},
            children=[below],
        )
        last = TaskNode(
            raw_index=5,
            indent=2,
            done=False,
            title='A last step',
            fields={},
        )

        with t.subTest('a task with no subtask has none'):
            ret = t.tk._open_subtasks
            t.assertEqual(ret, [])

        with t.subTest('each open one, at any depth, in file order'):
            t.tk.children = [closed, last]
            ret = t.tk._open_subtasks
            t.assertEqual(ret, [below, last])

    def test_block(t) -> None:
        with t.subTest('a task alone owns its own line'):
            ret = t.tk.block
            t.assertEqual(ret, {2})

        with t.subTest('its notes and its children join it, at any depth'):
            t.tk.note_indices = [3]
            t.tk.children = [
                TaskNode(
                    raw_index=4,
                    indent=2,
                    done=False,
                    title='A subtask',
                    fields={'LOE': '1'},
                    children=[
                        TaskNode(
                            raw_index=6,
                            indent=4,
                            done=False,
                            title='A fieldless subtask',
                            fields={},
                        ),
                    ],
                    note_indices=[5],
                ),
            ]

            ret = t.tk.block

            t.assertEqual(ret, {2, 3, 4, 5, 6})

    def test_ancestries(t) -> None:
        grandchild = TaskNode(
            raw_index=4,
            indent=4,
            done=False,
            title='A fieldless subtask',
            fields={},
        )
        child = TaskNode(
            raw_index=3,
            indent=2,
            done=False,
            title='A subtask',
            fields={'LOE': '1'},
            children=[grandchild],
        )
        second = TaskNode(
            raw_index=5,
            indent=2,
            done=True,
            title='A done subtask',
            fields={'LOE': '1'},
        )

        with t.subTest('a task alone is its own ancestry'):
            ret = t.tk.ancestries
            t.assertEqual(ret, [[t.tk]])

        with t.subTest('then each task below it, at any depth, in file order'):
            t.tk.children = [child, second]

            ret = t.tk.ancestries

            t.assertEqual(
                ret,
                [
                    [t.tk],
                    [t.tk, child],
                    [t.tk, child, grandchild],
                    [t.tk, second],
                ],
            )

    def test_description(t) -> None:
        with t.subTest('the description lines, joined by newlines'):
            t.tk.description_lines = ['A line.', 'Another line.']
            ret = t.tk.description
            t.assertEqual(ret, 'A line.\nAnother line.')

        with t.subTest('none, where the task has no description lines'):
            t.tk.description_lines = []
            ret = t.tk.description
            t.assertIsNone(ret)

    @patch.object(TaskNode, 'description', new_callable=PropertyMock)
    def test_snapshot(t, description: PropertyMock) -> None:
        description.return_value = None

        ret = t.tk.snapshot

        with t.subTest('the title, the check mark and the fields'):
            t.assertEqual(
                ret,
                {
                    'title': 'A task',
                    'done': False,
                    'fields': {'P': '2', 'LOE': '1'},
                },
            )

        with t.subTest('the fields are a copy of the task fields'):
            t.assertIsNot(ret['fields'], t.tk.fields)

        with t.subTest('and the description, where the task has one'):
            description.return_value = 'A description.'
            ret = t.tk.snapshot
            t.assertEqual(ret['description'], 'A description.')

        with t.subTest('and its children, each as its own snapshot'):
            description.return_value = None
            child: Any = Mock(spec=['snapshot'], snapshot=sentinel.child)
            t.tk.children = [child]

            ret = t.tk.snapshot

            t.assertEqual(ret['children'], [sentinel.child])

    @patch.object(TaskNode, 'snapshot', new_callable=PropertyMock)
    def test_listed_snapshot(t, snapshot: PropertyMock) -> None:
        snapshot.return_value = {'title': 'A task'}

        ret = t.tk.listed_snapshot('a-list')

        t.assertEqual(ret, {'title': 'A task', 'list': 'a-list'})

    def test_with_subtask_ids(t) -> None:
        below = TaskNode(
            raw_index=4,
            indent=4,
            done=False,
            title='A step below',
            fields={},
        )
        step = TaskNode(
            raw_index=3,
            indent=2,
            done=False,
            title='A step with an empty id',
            fields={'ID': '', 'LOE': '1'},
            children=[below],
        )
        left_out = TaskNode(
            raw_index=5,
            indent=2,
            done=True,
            title='A step that the ids leave out',
            fields={'LOE': '1'},
        )
        t.tk.children = [step, left_out]

        ret = t.tk.with_subtask_ids({2: 'tk01ab', 3: 'st02cd', 4: 'be03ef'})

        with t.subTest('each task below takes its id, at any depth'):
            identified = replace(
                step,
                fields={'ID': 'st02cd', 'LOE': '1'},
                children=[replace(below, fields={'ID': 'be03ef'})],
            )
            t.assertEqual(ret, replace(t.tk, children=[identified, left_out]))

        with t.subTest('a new id takes the place of an empty one'):
            t.assertEqual([*ret.children[0].fields], ['ID', 'LOE'])

        with t.subTest('the task that it copies stays as it is'):
            t.assertEqual(step.fields, {'ID': '', 'LOE': '1'})
            t.assertEqual(below.fields, {})

    def test_field_delta(t) -> None:
        t.tk.fields = {'P': '2', 'DUE': '2026-08-01', 'ID': ''}

        with t.subTest('each field given, against the value on the line'):
            ret = t.tk.field_delta(
                {'DUE': None, 'TAGS': '', 'P': '2', 'ID': 'zz01ab'}
            )

            # The journal keeps the order given, and `''` is a value.
            in_order = [
                ('DUE', ['2026-08-01', None]),
                ('TAGS', [None, '']),
                ('P', ['2', '2']),
                ('ID', ['', 'zz01ab']),
            ]
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('nothing, where no field is given'):
            ret = t.tk.field_delta({})
            t.assertEqual(ret, {})

    def test_needs_added(t) -> None:
        with t.subTest('an open top-level task with no add date'):
            ret = t.tk.needs_added
            t.assertTrue(ret)

        with t.subTest('and with a due date that reads'):
            t.tk.fields = {'P': '2', 'DUE': '2026-08-20'}
            ret = t.tk.needs_added
            t.assertTrue(ret)

        with t.subTest('a due date that does not read is left alone'):
            t.tk.fields = {'P': '2', 'DUE': 'YYYY-MM-DD'}
            ret = t.tk.needs_added
            t.assertFalse(ret)

        with t.subTest('a task that carries its add date'):
            t.tk.fields = {'P': '2', 'ADDED': '2026-07-01'}
            ret = t.tk.needs_added
            t.assertFalse(ret)

        with t.subTest('a subtask'):
            t.tk.fields = {'P': '2'}
            t.tk.indent = 2

            ret = t.tk.needs_added

            t.assertFalse(ret)

        with t.subTest('a finished task'):
            t.tk.indent = 0
            t.tk.done = True

            ret = t.tk.needs_added

            t.assertFalse(ret)

    def test_raw_index(t) -> None:
        ret = t.tk.raw_index
        t.assertEqual(ret, 2)

    def test_children(t) -> None:
        ret = t.tk.children
        t.assertEqual(ret, [])

    def test_note_indices(t) -> None:
        ret = t.tk.note_indices
        t.assertEqual(ret, [])


class ParseDateTests(TestCase):
    """Unit tests for battodo.parser.parse_date."""

    def test_date(t) -> None:
        ret = parse_date('2026-08-08')
        t.assertEqual(ret, date(2026, 8, 8))

    def test_unreadable(t) -> None:
        for value in ('YYYY-MM-DD', 'not a date', '', None):
            with t.subTest(str(value)):
                ret = parse_date(value)
                t.assertIsNone(ret)


class JoinDescriptionTests(TestCase):
    """Unit tests for battodo.parser.join_description."""

    def test_lines(t) -> None:
        ret = join_description(['A line.', 'Another line.'])
        t.assertEqual(ret, 'A line.\nAnother line.')

    def test_none(t) -> None:
        ret = join_description([])
        t.assertIsNone(ret)
