from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, create_autospec

from ..selector import (
    SelectionError,
    TaskNode,
    TaskRecord,
    TaskSelection,
    TodoDocument,
)


class TaskSelectionTests(TestCase):
    """Unit tests for battodo.selector.TaskSelection."""

    def setUp(t) -> None:
        t.path = Path('/a-source/a-list.md')

        # One list holding every case the lookup distinguishes: an id, a
        # child no id is stamped on, a checked task, three titles
        # sharing a letter, and a title that quotes another task's id.
        t.child = TaskNode(
            raw_index=1,
            indent=2,
            done=False,
            title='Subtask below it',
            fields={},
        )
        t.checked = TaskNode(
            raw_index=2,
            indent=2,
            done=True,
            title='Checked subtask',
            fields={},
        )
        t.parent = TaskNode(
            raw_index=0,
            indent=0,
            done=False,
            title='Branch task',
            fields={'ID': '9o71lx'},
            children=[t.child, t.checked],
        )
        t.sibling = TaskNode(
            raw_index=3,
            indent=0,
            done=False,
            title='Bare top-level task',
            fields={},
        )
        t.quoting = TaskNode(
            raw_index=4,
            indent=0,
            done=False,
            title='Title quoting 9o71lx',
            fields={},
        )
        t.doc = create_autospec(TodoDocument, instance=True)
        t.doc.ancestries = [
            [t.parent],
            [t.parent, t.child],
            [t.parent, t.checked],
            [t.sibling],
            [t.quoting],
        ]

        todo = Mock(spec=['path', 'document'], path=t.path, document=t.doc)
        t.source = Mock(spec=['lists'], lists=[todo])
        t.ts = TaskSelection(t.source, 'b')

    def searching(t, selector: str) -> TaskSelection:
        """A selection over the fixture list."""
        return TaskSelection(t.source, selector)

    def error(t, selection: TaskSelection) -> str:
        """The message a failed resolution carries."""
        with t.assertRaises(SelectionError) as caught:
            _ = selection.record
        return str(caught.exception)

    def test__selects(t) -> None:
        cases = {
            'a task whose id is the selector': ('9o71lx', t.parent, True),
            'a task whose title holds it, in any case': (
                'BRANCH ta',
                t.parent,
                True,
            ),
            'a title that quotes an id': ('9o71lx', t.quoting, True),
            'a task that holds neither': ('Branch', t.sibling, False),
        }

        for name, (selector, task, expected) in cases.items():
            with t.subTest(name):
                t.ts._selector = selector
                ret = t.ts._selects(task)
                t.assertIs(ret, expected)

    def test_records(t) -> None:
        with t.subTest('every open task the selector reaches, any depth'):
            ret = t.searching('b').records

            t.assertEqual(
                ret,
                [
                    TaskRecord(t.path, t.doc, [t.parent]),
                    TaskRecord(t.path, t.doc, [t.parent, t.child]),
                    TaskRecord(t.path, t.doc, [t.sibling]),
                ],
            )

        with t.subTest('a checked task is not open'):
            ret = t.searching('Checked subtask').records
            t.assertEqual(ret, [])

        with t.subTest('a title matches whatever its case'):
            ret = t.searching('BRANCH ta').records
            t.assertEqual([record.task for record in ret], [t.parent])

        with t.subTest('an id narrows out the titles that quote it'):
            ret = t.searching('9o71lx').records
            t.assertEqual([record.task for record in ret], [t.parent])

    def test_record(t) -> None:
        with t.subTest('the one open task the selector names'):
            only = TaskRecord(t.path, t.doc, [t.parent])
            t.ts.records = [only]

            ret = t.ts.record

            t.assertIs(ret, only)

        with t.subTest('nothing open matches'):
            selection = TaskSelection(t.source, 'Checked subtask')
            selection.records = []

            message = t.error(selection)

            t.assertEqual(message, "no open task matches 'Checked subtask'")

        with t.subTest('more than one does'):
            selection = TaskSelection(t.source, 'b')
            selection.records = [
                TaskRecord(t.path, t.doc, [t.parent]),
                TaskRecord(t.path, t.doc, [t.parent, t.child]),
            ]

            message = t.error(selection)

            t.assertEqual(
                message,
                "'b' matches 2 open tasks: 'Branch task', 'Subtask below it'",
            )
