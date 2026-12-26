from unittest import TestCase
from unittest.mock import Mock, sentinel

from ..form_page import (
    Addition,
    AdditionPage,
    Block,
    EditPage,
    Entry,
    Field,
    Lack,
    Outcome,
)

# The fields of a form, with the raw texts of a change.
FIELDS = (
    Field('title', 'Title', 'needed', 'A\x1b'),
    Field('due', 'Due', 'such as 2026-08-31', 'b'),
    Field('priority', 'Priority', 'a whole number', 'c'),
    Field('tags', 'Tags', 'such as home,garden', 'd'),
)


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
                    f'cannot show. The text of the {kind} keeps the character '
                    'itself.'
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
        texts = {'title': 'A\x1b', 'due': 'b', 'priority': 'c', 'tags': 'd'}
        title, due, priority, tags = FIELDS
        for page, expected in (
            (t.page, (title, due, priority, tags)),
            (t.subtask_page, (title, due, tags)),
        ):
            with t.subTest(page.change.kind):
                ret = page.filled(texts).fields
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

    def test_save_again(t) -> None:
        for page, kind in ((t.page, 'task'), (t.subtask_page, 'subtask')):
            with t.subTest(kind):
                ret = page.save_again('a key')
                t.assertEqual(ret, f'press a key again to add the {kind}')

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


class EditPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.EditPage."""

    def setUp(t) -> None:
        t.change = Mock(
            spec=[
                'has_title',
                'is_changed',
                'is_subtask',
                'kind',
                'list_name',
                'stored',
                'title',
                'due',
                'priority',
                'tags',
                'loe',
                'repeat',
                'description',
            ],
            has_title=True,
            is_changed=True,
            is_subtask=False,
            kind='task',
            list_name='a\tlist',
            stored=Mock(spec=['title'], title='A stored\x1btask'),
            title='A\x1b',
            due='b',
            priority='c',
            tags='d',
            loe='e',
            repeat='f',
            description='g\nh',
        )
        t.page = EditPage(t.change, 'agent', sentinel.write)

    def test_fields(t) -> None:
        title, due, priority, tags = FIELDS
        hint = 'enter starts a line, ctrl+s saves'
        last = (
            Field('loe', 'Effort', 'a whole number of 1 or more', 'e'),
            Field('repeat', 'Repeat', 'such as 7d or weekly:mon', 'f'),
            Field('description', 'Description', hint, 'g\nh'),
        )
        for is_subtask, expected in (
            (False, (title, due, priority, tags, *last)),
            (True, (title, due, tags, *last)),
        ):
            with t.subTest(is_subtask=is_subtask):
                t.change.is_subtask = is_subtask
                ret = t.page.fields
                t.assertEqual(ret, expected)

    def test_target(t) -> None:
        for kind, mark in (
            ('task', 'Task         '),
            ('subtask', 'Subtask      '),
        ):
            with t.subTest(kind):
                t.change.kind = kind

                ret = t.page.target

                entries = (
                    Entry(mark, 'A stored\ufffdtask', is_cut=True),
                    Entry('List         ', 'a\ufffdlist'),
                )
                t.assertEqual(ret, Block(f'Edit {kind}', entries))

    def test_save_again(t) -> None:
        ret = t.page.save_again('a key')
        t.assertEqual(ret, 'press a key again to save the task')

    def test_lack(t) -> None:
        no_title = Lack(
            'title', 'a title is needed: type one, then press enter'
        )
        no_change = Lack(
            None,
            'nothing is changed: change a field, or press escape to go back',
        )
        for has_title, is_changed, expected in (
            (True, True, None),
            (True, False, no_change),
            (False, True, no_title),
            (False, False, no_title),
        ):
            with t.subTest(has_title=has_title, is_changed=is_changed):
                t.change.has_title = has_title
                t.change.is_changed = is_changed

                ret = t.page.lack

                t.assertEqual(ret, expected)

    def test_is_touched(t) -> None:
        for expected in (True, False):
            with t.subTest(expected):
                t.change.is_changed = expected
                ret = t.page.is_touched
                t.assertIs(ret, expected)


def task_page() -> AdditionPage:
    """The page of a new top-level task."""
    return AdditionPage(Addition('a\tlist'), 'agent\x1b', sentinel.write)


def subtask_page() -> AdditionPage:
    """The page of a new subtask."""
    parent = Mock(spec=['title'], title='A\x1btask')
    addition = Addition('a\tlist', parent=parent)
    return AdditionPage(addition, 'agent', sentinel.write)
