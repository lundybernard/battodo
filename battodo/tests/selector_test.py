from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, PropertyMock, create_autospec, patch, sentinel

from ..selector import (
    SelectionError,
    Selector,
    TaskNode,
    TaskRecord,
    TaskSelection,
    TodoDocument,
)

SRC = 'battodo.selector'


class TaskSelectionTests(TestCase):
    """Unit tests for battodo.selector.TaskSelection."""

    def setUp(t) -> None:
        t.path = Path('/a-source/a-list.md')

        # One list holding every case the walk distinguishes: an open
        # and a checked subtask, and a second top-level task.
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
            fields={},
            children=[t.child, t.checked],
        )
        t.sibling = TaskNode(
            raw_index=3,
            indent=0,
            done=False,
            title='Bare top-level task',
            fields={},
        )
        t.doc = create_autospec(TodoDocument, instance=True)
        t.doc.ancestries = [
            [t.parent],
            [t.parent, t.child],
            [t.parent, t.checked],
            [t.sibling],
        ]

        todo = Mock(spec=['path', 'document'], path=t.path, document=t.doc)
        t.source = Mock(spec=['lists'], lists=[todo])
        t.ts = TaskSelection(t.source, 'a selector')

    def error(t, selection: TaskSelection) -> str:
        """The message a failed resolution carries."""
        with t.assertRaises(SelectionError) as caught:
            _ = selection.record
        t.assertEqual(caught.exception.field, 'selector')
        return str(caught.exception)

    @patch(f'{SRC}.Selector', autospec=True)
    @patch.object(TaskSelection, '_open', new_callable=PropertyMock)
    def test_records(t, open_records: PropertyMock, selector: Mock) -> None:
        open_records.return_value = sentinel.open_records
        matches = selector.return_value.matches

        ret = t.ts.records

        selector.assert_called_once_with('a selector')
        matches.assert_called_once_with(sentinel.open_records)
        t.assertIs(ret, matches.return_value)

    def test__open(t) -> None:
        ret = t.ts._open
        t.assertEqual(
            ret,
            [
                TaskRecord(t.path, t.doc, [t.parent]),
                TaskRecord(t.path, t.doc, [t.parent, t.child]),
                TaskRecord(t.path, t.doc, [t.sibling]),
            ],
        )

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

        with t.subTest('a title that holds a quote takes the other quotes'):
            selection = TaskSelection(t.source, 'title')
            selection.records = [
                a_candidate(None, "The quote's title"),
                a_candidate(None, 'The other title'),
            ]

            message = t.error(selection)

            t.assertEqual(
                message,
                "'title' matches 2 open tasks: "
                "\"The quote's title\", 'The other title'",
            )

    def test_require_id(t) -> None:
        t.child.fields = {'ID': 'Ab12'}
        carrier = TaskRecord(t.path, t.doc, [t.parent, t.child])
        t.sibling.title = 'A task that quotes Ab12'
        quoting = TaskRecord(t.path, t.doc, [t.sibling])
        selection = TaskSelection(t.source, 'Ab12')

        for name, records in {
            'the one task with the id': [carrier],
            'several tasks with it, which a write refuses': [carrier, carrier],
        }.items():
            with t.subTest(name):
                selection.records = records
                selection.require_id()

        for name, records in {
            'no open task answers': [],
            'a title alone holds the text': [quoting],
        }.items():
            with t.subTest(name):
                selection.records = records

                with t.assertRaises(SelectionError) as caught:
                    selection.require_id()

                t.assertEqual(
                    str(caught.exception), "no open task has the id 'Ab12'"
                )
                t.assertEqual(caught.exception.field, 'selector')

    def test_has_open_id(t) -> None:
        t.child.fields = {'ID': '1z01ab'}
        t.sibling.title = 'A task that quotes 1z01ab'
        carrier = TaskRecord(t.path, t.doc, [t.parent, t.child])
        quoting = TaskRecord(t.path, t.doc, [t.sibling])
        selection = TaskSelection(t.source, '1z01ab')
        cases = {
            'one of two tasks has the id': ([quoting, carrier], True),
            'a title alone holds the text': ([quoting], False),
            'no open task answers': ([], False),
        }
        for name, (records, expected) in cases.items():
            with t.subTest(name):
                selection.records = records
                ret = selection.has_open_id
                t.assertIs(ret, expected)

    def test_checked_off(t) -> None:
        t.child.fields = {'ID': '1z01ab'}
        t.checked.fields = {'ID': '1c02ab'}
        cases = {
            'the id of a checked-off task': ('1c02ab', True),
            'the id of an open task': ('1z01ab', False),
            'the title of a checked-off task': ('Checked subtask', False),
        }
        for name, (selector, expected) in cases.items():
            with t.subTest(name):
                ret = TaskSelection(t.source, selector).checked_off
                t.assertIs(ret, expected)

    def test_by_id(t) -> None:
        t.parent.title = 'A task that quotes 1z01ab'
        t.child.fields = {'ID': '1z01ab'}
        t.checked.fields = {'ID': 'cc02ab'}
        other = Path('/a-source/b-list.md')
        cases = {
            'the open task with the id, and no title that quotes it': (
                '1z01ab',
                t.path,
                t.child,
            ),
            'a closed task has the id': ('cc02ab', t.path, None),
            'a title alone holds the text': (
                'A task that quotes',
                t.path,
                None,
            ),
            'another list has the id': ('1z01ab', other, None),
        }
        for name, (selector, path, expected) in cases.items():
            with t.subTest(name):
                ret = TaskSelection(t.source, selector).by_id(path)
                t.assertIs(ret, expected)


class TaskRecordTests(TestCase):
    """Unit tests for battodo.selector.TaskRecord."""

    def setUp(t) -> None:
        t.task = a_candidate('Ab12', 'The task')
        t.record = TaskRecord(
            sentinel.path, sentinel.doc, [sentinel.parent, t.task]
        )

    def test_task(t) -> None:
        ret = t.record._task
        t.assertIs(ret, t.task)

    def test_task_id(t) -> None:
        ret = t.record.task_id
        t.assertEqual(ret, 'Ab12')

    def test_title(t) -> None:
        ret = t.record.title
        t.assertEqual(ret, 'The task')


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

        with t.subTest('an id that starts with a digit'):
            selector = Selector('1d01ab')
            digit_carrier = a_candidate('1d01ab', 'The carrier of such an id')

            ret = selector.matches([carrier, digit_carrier])

            t.assertEqual(ret, [digit_carrier])

        with t.subTest('a space around the text is a part of it'):
            selector = Selector(' Ab12 ')

            ret = selector.matches([carrier, quoting, leading, later])

            t.assertEqual(ret, [later])

        with t.subTest('one character is a part of a title'):
            selector = Selector('q')

            ret = selector.matches([carrier, quoting, leading, later])

            t.assertEqual(ret, [quoting, later])

        with t.subTest('raises SelectionError when empty, on a blank id too'):
            selector = Selector(' ')
            blank_carrier = a_candidate(' ', 'The carrier of a blank id')

            with t.assertRaises(SelectionError) as caught:
                selector.matches([blank_carrier])

            t.assertEqual(
                str(caught.exception),
                "selector ' ' is empty: name a task by its [ID:] value, "
                'or by a part of its title',
            )
            t.assertEqual(caught.exception.field, 'selector')

        for text, refusal in {
            '': "selector '' is empty: name a task by its [ID:] value, "
            'or by a part of its title',
            ' \t\n': "selector ' \\t\\n' is empty: name a task by its [ID:] "
            'value, or by a part of its title',
        }.items():
            with t.subTest('raises SelectionError when empty', text=text):
                selector = Selector(text)

                with t.assertRaises(SelectionError) as caught:
                    selector.matches([])

                t.assertEqual(str(caught.exception), refusal)
                t.assertEqual(caught.exception.field, 'selector')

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
