from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, create_autospec

from ..selector import (
    SelectionError,
    Selector,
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


class SelectorTests(TestCase):
    """Unit tests for battodo.selector.Selector."""

    def setUp(t) -> None:
        t.selector = Selector('Ab12')

    def test_matches(t) -> None:
        carrier = a_candidate('Ab12', 'The carrier of the id')
        other_case = a_candidate('aB12', 'The carrier in another case')
        quoting = a_candidate(None, 'Quotes AB12')
        leading = a_candidate(None, 'AB12 leads this title')
        later = a_candidate('zz99', 'Quotes ab12 later')
        untitled = a_candidate('yy88', None)
        untitled_carrier = a_candidate('Ab12', None)
        cases = {
            'an id narrows out the titles that quote it': (
                [quoting, carrier, later],
                [carrier],
            ),
            'an id names every candidate that carries it': (
                [carrier, quoting, untitled_carrier],
                [carrier, untitled_carrier],
            ),
            'an id names a candidate without a title': (
                [quoting, untitled_carrier],
                [untitled_carrier],
            ),
            'an id in another case is no id': (
                [other_case, quoting],
                [quoting],
            ),
            'each title that holds it, in the order given': (
                [later, untitled, quoting],
                [later, quoting],
            ),
            'no id and no title names nothing': ([other_case, untitled], []),
        }

        for name, (candidates, expected) in cases.items():
            with t.subTest(name):
                ret = t.selector.matches(candidates)
                t.assertEqual(ret, expected)

        with t.subTest('a space around the text is a part of it'):
            selector = Selector(' Ab12 ')

            ret = selector.matches([carrier, quoting, leading, later])

            t.assertEqual(ret, [later])

    def test__in_title(t) -> None:
        cases = {
            'a title that holds it, in any case': ('Quotes aB12', True),
            'a title that does not': ('Quotes ab21', False),
            'no title': (None, False),
        }

        for name, (title, expected) in cases.items():
            with t.subTest(name):
                ret = t.selector._in_title(title)
                t.assertIs(ret, expected)

        with t.subTest('lower() keeps the letter that casefold() expands'):
            selector = Selector('SS')
            ret = selector._in_title('Quotes ß')
            t.assertIs(ret, False)

    def test__part(t) -> None:
        ret = t.selector._part
        t.assertEqual(ret, 'ab12')


def a_candidate(task_id: str | None, title: str | None) -> Mock:
    """A stand-in for what a selector reads of one task."""
    return Mock(spec=['task_id', 'title'], task_id=task_id, title=title)
