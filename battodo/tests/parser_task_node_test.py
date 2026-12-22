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

    def test_is_subtask(t) -> None:
        with t.subTest('a top-level task is not a subtask'):
            ret = t.tk.is_subtask
            t.assertFalse(ret)

        with t.subTest('an indented task carrying a field is'):
            t.tk.indent = 2
            ret = t.tk.is_subtask
            t.assertTrue(ret)

        with t.subTest('one carrying none is a checklist item'):
            t.tk.fields = {}
            ret = t.tk.is_subtask
            t.assertFalse(ret)

    def test_is_checklist_item(t) -> None:
        with t.subTest('a top-level task is not one'):
            ret = t.tk.is_checklist_item
            t.assertFalse(ret)

        with t.subTest('nor is a top-level task that carries no field'):
            t.tk.fields = {}
            ret = t.tk.is_checklist_item
            t.assertFalse(ret)

        with t.subTest('an indented task carrying no field is one'):
            t.tk.indent = 2
            ret = t.tk.is_checklist_item
            t.assertTrue(ret)

        with t.subTest('one carrying a field is a subtask'):
            t.tk.fields = {'LOE': '1'}
            ret = t.tk.is_checklist_item
            t.assertFalse(ret)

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

    def test_schema_fields(t) -> None:
        t.tk.fields = {
            'TAGS': 'a-tag',
            'ID': 'zz01ab',
            'REPEAT': '7d',
            'ADDED': '2026-07-01',
            'DUE': '2026-08-20',
            'LOE': '1',
            'P': '2',
        }

        ret = t.tk.schema_fields

        # SCHEMA.md's fields in its order; btodo's own fields left out.
        t.assertEqual(
            list(ret.items()),
            [
                ('P', '2'),
                ('LOE', '1'),
                ('DUE', '2026-08-20'),
                ('REPEAT', '7d'),
                ('TAGS', 'a-tag'),
            ],
        )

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

    def test_refuse_checklist_item(t) -> None:
        with t.subTest('a task that carries a field takes another'):
            # Nothing to refuse: the call returns.
            t.tk.refuse_checklist_item()

        with t.subTest('a checklist item is refused'):
            t.tk.indent = 2
            t.tk.fields = {}

            with t.assertRaises(ValueError) as caught:
                t.tk.refuse_checklist_item()

            t.assertEqual(
                str(caught.exception),
                "'A task' is a checklist item: a field written to it "
                'would promote it to a subtask',
            )

    def test_refuse_attributes(t) -> None:
        with t.subTest('a task that carries a field takes attributes'):
            # Nothing to refuse: the call returns.
            t.tk.refuse_attributes({'cost': '45.00'})

        with t.subTest('a checklist item with none'):
            t.tk.indent = 2
            t.tk.fields = {}

            # Nothing to refuse, for no attributes and for an empty map.
            t.tk.refuse_attributes(None)
            t.tk.refuse_attributes({})

        with t.subTest('a checklist item with attributes is refused'):
            with t.assertRaises(ValueError) as caught:
                t.tk.refuse_attributes({'note': 'a note'})

            t.assertEqual(
                str(caught.exception),
                'a checklist item takes no attributes',
            )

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
