from unittest import TestCase
from unittest.mock import Mock, sentinel

from ..form_page import Addition, AdditionPage, Block, Entry, Lack, Outcome


class FormPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.FormPage, by a subclass."""

    def setUp(t) -> None:
        t.page = task_page()
        t.subtask_page = subtask_page()

    def test_writer(t) -> None:
        ret = t.page.writer
        label = 'The name is a label that the writing program supplied.'
        entries = (
            Entry('Recorded as  ', 'agent\ufffd'),
            Entry('             ', label),
            Entry('             ', 'It does not prove who wrote the record.'),
        )
        t.assertEqual(ret, Block('Writer', entries))

    def test_replaced(t) -> None:
        for page, kind in ((t.page, 'task'), (t.subtask_page, 'subtask')):
            with t.subTest(kind):
                ret = page.replaced
                expected = (
                    'A field shows \ufffd for each character that a screen '
                    f'cannot show. The {kind} gets the character that you '
                    'typed.'
                )
                t.assertEqual(ret, expected)

    def test_filled(t) -> None:
        texts = {'title': 'A\x1b', 'due': 'b', 'priority': 'c', 'tags': 'd'}

        ret = t.page.filled(texts)

        expected = Addition('a\tlist', 'A\x1b', 'b', 'c', 'd')
        t.assertEqual(ret.change, expected)
        t.assertEqual(ret.writer, t.page.writer)
        t.assertIs(ret._write, sentinel.write)

    def test_write(t) -> None:
        t.page._write = Mock(spec=['__call__'])

        ret = t.page.write()

        t.assertIs(ret, t.page._write.return_value)
        t.page._write.assert_called_once_with(t.page.change)

    def test_after(t) -> None:
        with t.subTest('a parent that changed'):
            parent = Mock(spec=['title'], title='A chore')
            asks = Addition('b-list', 'A step', parent=parent)

            ret = t.subtask_page.after(Outcome(False, 'b-list', (), asks=asks))

            entries = (
                Entry('Parent       ', 'A chore'),
                Entry('List         ', 'b-list'),
            )
            t.assertEqual(ret.target, Block('New subtask', entries))
            t.assertEqual(ret.writer, t.subtask_page.writer)

        with t.subTest('no new parent'):
            ret = t.page.after(Outcome(False, 'a-list', ()))
            t.assertIs(ret, t.page)


class AdditionPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.AdditionPage."""

    def setUp(t) -> None:
        t.page = task_page()
        t.subtask_page = subtask_page()

    def test_fields(t) -> None:
        for page, expected in (
            (t.page, ['title', 'due', 'priority', 'tags']),
            (t.subtask_page, ['title', 'due', 'tags']),
        ):
            with t.subTest(expected):
                ret = [field.name for field in page.fields]
                t.assertEqual(ret, expected)

    def test_target(t) -> None:
        entry = Entry('List         ', 'a\ufffdlist')
        with t.subTest('a task'):
            ret = t.page.target
            t.assertEqual(ret, Block('New task', (entry,)))

        with t.subTest('a subtask'):
            ret = t.subtask_page.target
            parent = Entry('Parent       ', 'A\ufffdtask')
            t.assertEqual(ret, Block('New subtask', (parent, entry)))

    def test_enter_again(t) -> None:
        for page, kind in ((t.page, 'task'), (t.subtask_page, 'subtask')):
            with t.subTest(kind):
                ret = page.enter_again
                t.assertEqual(ret, f'press enter again to add the {kind}')

    def test_lack(t) -> None:
        hint = 'a title is needed: type one, then press enter'
        for title, expected in (('A task', None), (' ', Lack('title', hint))):
            with t.subTest(title=title):
                t.page.change = Addition('a-list', title)
                ret = t.page.lack
                t.assertEqual(ret, expected)

    def test_is_touched(t) -> None:
        with t.subTest('no text'):
            ret = t.page.is_touched
            t.assertIs(ret, False)

        for addition in (
            Addition('a-list', title=' '),
            Addition('a-list', due=' '),
            Addition('a-list', priority=' '),
            Addition('a-list', tags=' '),
        ):
            with t.subTest(addition):
                t.page.change = addition
                ret = t.page.is_touched
                t.assertIs(ret, True)


def task_page() -> AdditionPage:
    """The page of a new top-level task."""
    return AdditionPage(Addition('a\tlist'), 'agent\x1b', sentinel.write)


def subtask_page() -> AdditionPage:
    """The page of a new subtask."""
    parent = Mock(spec=['title'], title='A\x1btask')
    addition = Addition('a\tlist', parent=parent)
    return AdditionPage(addition, 'agent', sentinel.write)
