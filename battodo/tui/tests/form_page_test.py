from dataclasses import replace
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch, sentinel

from ..form_page import (
    Addition,
    AdditionPage,
    Annotation,
    AnnotationPage,
    Block,
    Edit,
    EditPage,
    Entry,
    Field,
    Lack,
    LeaveLines,
    Outcome,
    written_lines,
)
from .pinned_labels import pin_labels

# The fields of a form, with the raw texts of a change.
FIELDS = (
    Field('title', 'Title', 'needed', 'A\x1b'),
    Field('due', 'Due', 'such as 2026-08-31', 'b'),
    Field('priority', 'Priority', 'a whole number', 'c'),
    Field('tags', 'Tags', 'such as home,garden', 'd'),
    Field('loe', 'Effort', 'a whole number of 1 or more', 'e'),
    Field('repeat', 'Repeat', 'such as 7d or weekly:mon', 'f'),
)


def use_keys(t: TestCase, module: str = 'form_page') -> None:
    """Name these keys in the hints of a page of `module`, for a test."""
    t.enterContext(
        patch(
            f'battodo.tui.{module}.said',
            autospec=True,
            side_effect=lambda text: text.format(
                save='ctrl+s',
                leave='escape',
                end_line='enter',
                quit_and_drop=':q!',
            ),
        )
    )


class FieldTests(TestCase):
    """Unit tests for battodo.tui.form_page.Field."""

    def test_chosen(t) -> None:
        choices = (('a', 'first'), ('b', 'second'), ('c', 'third'))
        field = Field('outcome', '', '', 'b', choices=choices)
        for label, text, count, expected in (
            ('the next one', 'a', 1, 'b'),
            ('the one before', 'c', -1, 'b'),
            ('none after the last one', 'c', 1, 'c'),
            ('none before the first one', 'a', -1, 'a'),
        ):
            with t.subTest(label):
                ret = field.chosen(text, count)
                t.assertEqual(ret, expected)

    def test_reduces(t) -> None:
        for text, expected in (
            ('', False),
            ('a\nb c', False),
            ('a \nb\t', False),
            # A save refuses this text and changes nothing of it.
            ('a\x1f', False),
            # The user can still type the last line.
            ('a\n', False),
            ('a\n  ', False),
            ('a\n\n', True),
            ('a\n\nb', True),
            ('\na', True),
            ('a\n  b', True),
            ('a\tb', True),
            ('\n', True),
        ):
            with t.subTest(text=text):
                field = Field('description', 'Description', '', '')
                ret = field.reduces(text)
                t.assertIs(ret, expected)

        with t.subTest('the stored text, which no save writes again'):
            ret = Field('description', '', '', 'a\tb').reduces('a\tb')
            t.assertIs(ret, False)

        with t.subTest('a field of one line'):
            ret = FIELDS[0].reduces(' a')
            t.assertIs(ret, False)

    def test_has_lines(t) -> None:
        for name, expected in (('description', True), ('title', False)):
            with t.subTest(name):
                ret = Field(name, '', '', '').has_lines
                t.assertIs(ret, expected)

    def test_is_changed(t) -> None:
        for name, stored, text, expected in (
            ('title', '', '', False),
            ('title', '', ' ', False),
            ('title', 'A task', ' A task ', False),
            ('title', 'A task', 'A task\xa0', False),
            ('title', 'A task', 'A task', False),
            ('title', 'A task', 'A  task', True),
            ('title', 'A task', '', True),
            # Only a title loses its outer spaces.
            ('tags', 'home', 'home ', True),
            ('description', '', '\n ', False),
            ('description', 'a', 'a\n', False),
            ('description', 'a\tb', 'a\tb', False),
            ('description', 'a', 'a\nb', True),
        ):
            with t.subTest(name=name, stored=stored, text=text):
                # The form can hold another text than the task.
                field = Field(name, '', '', 'typed', stored)
                ret = field.is_changed(text)
                t.assertIs(ret, expected)

    def test_rewrites(t) -> None:
        for name, held, text, expected in (
            ('title', 'A task', ' A task ', False),
            ('title', 'A task', 'A  task', True),
            # Only a title loses its outer spaces.
            ('tags', 'home', 'home ', True),
            ('due', '2026-08-31', '20260831', True),
            ('due', '2026-08-31', '2026-08-31', False),
            ('description', 'a\nb', 'a\n\nb', True),
        ):
            with t.subTest(name=name, held=held, text=text):
                ret = Field(name, '', '', held).rewrites(text)
                t.assertIs(ret, expected)

    def test_written(t) -> None:
        for label, name, text, expected in (
            ('a field of one line', 'title', ' A\tb', ' A\tb'),
            ('a new description', 'description', 'e\n\n  f\n', 'e\nf'),
            ('the stored one keeps its tab', 'description', 'g\th', 'g\th'),
            ('a day without hyphens', 'due', '20260831', '2026-08-31'),
            ('no day', 'due', 'x', 'x'),
        ):
            with t.subTest(label):
                ret = Field(name, '', '', '', 'g\th').written(text)
                t.assertEqual(ret, expected)


class WrittenLinesTests(TestCase):
    """Unit tests for battodo.tui.form_page.written_lines."""

    def test_lines(t) -> None:
        for text, expected in (
            ('', ''),
            ('a\nb c', 'a\nb c'),
            ('\n  a\n \n\tb \n', 'a\nb'),
            ('ab\tc\t\td\t', 'ab  c       d'),
            (' \n', ''),
            ('a\x0cb\u2028c', 'a\x0cb\u2028c'),
            # A control character that Python counts as a space.
            ('a\x1f\n\x1fb\n\x1f', 'a\x1f\n\x1fb\n\x1f'),
        ):
            with t.subTest(text=text):
                ret = written_lines(text)
                t.assertEqual(ret, expected)


class FormPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.FormPage, by a subclass."""

    def setUp(t) -> None:
        pin_labels(t)
        t.page = task_page()
        t.subtask_page = subtask_page()

    def test_closes(t) -> None:
        ret = t.page.closes
        t.assertIs(ret, False)

    def test_is_bare_scratch(t) -> None:
        ret = t.page.is_bare_scratch
        t.assertIs(ret, False)

    def test_save_question(t) -> None:
        ret = t.page.save_question
        t.assertEqual(ret, '')

    def test_leave(t) -> None:
        typed = LeaveLines(
            'press escape again to drop what you typed',
            'A change is not saved. ctrl+s saves it, escape goes back.',
        )
        unknown = LeaveLines(
            'A save has no known result. Look at the task. escape again drops '
            'the form.',
            'A save has no known result. Look at the task. escape goes back.',
            quit='A save has no known result. Look at the task. :q! quits.',
        )
        in_history = LeaveLines(
            'A save has no known result. See the history. escape again drops '
            'the form.',
            'A save has no known result. See the history. escape goes back.',
            quit='A save has no known result. See the history. :q! quits.',
        )
        in_list = LeaveLines(
            'A save has no known result. Look at the list. escape again drops '
            'the form.',
            'A save has no known result. Look at the list. escape goes back.',
            quit='A save has no known result. Look at the list. :q! quits.',
        )
        failed = Outcome(False, 'a-list', (), unsure=True)
        for label, unsure, expected in (
            ('no save', None, typed),
            ('a save with an unknown result', failed, unknown),
            (
                'the same for a note on a subtask',
                replace(failed, leave_row='unsure_history'),
                in_history,
            ),
            (
                'the same for a new task of a list',
                replace(failed, leave_row='unsure_list'),
                in_list,
            ),
        ):
            with t.subTest(label):
                t.page._unsure = unsure
                ret = t.page.leave
                t.assertEqual(ret, expected)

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
                    'itself, unless btodo refuses it: then delete the \ufffd.'
                )
                t.assertEqual(ret, expected)

    def test_filled(t) -> None:
        texts = {
            'title': 'A\x1b',
            'due': 'b',
            'priority': 'c',
            'tags': 'd',
            'loe': 'e',
            'repeat': 'f',
            'description': 'g\n\n  h',
        }
        t.page._unsure = Outcome(False, 'a-list', (), unsure=True)

        ret = t.page.filled(texts)

        # The page holds each line of a description as a list keeps it.
        expected = Addition(
            'a\tlist', 'A\x1b', 'b', 'c', 'd', 'e', 'f', 'g\nh'
        )
        t.assertEqual(ret.change, expected)
        t.assertEqual(ret.writer, t.page.writer)
        t.assertIs(ret._write, sentinel.write)
        t.assertIs(ret._unsure, t.page._unsure)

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

        with t.subTest('a change as its write left it'):
            renewed = Addition('a-list', 'A step')

            ret = t.page.after(Outcome(True, 'a-list', (), renewed=renewed))

            t.assertIs(ret.change, renewed)
            t.assertIs(ret._write, sentinel.write)

        with t.subTest('no new parent'):
            ret = t.page.after(Outcome(False, 'a-list', ()))
            t.assertIs(ret.change, t.page.change)

        failed = Outcome(False, 'a-list', (), unsure=True)
        for label, before, outcome, unsure in (
            ('a save with an unknown result', None, failed, failed),
            (
                'a refusal after it',
                *(failed, Outcome(False, 'a-list', ()), failed),
            ),
            (
                'a save after it that keeps the form open',
                *(failed, Outcome(True, 'a-list', (), renewed=renewed), None),
            ),
        ):
            with t.subTest(label):
                t.page._unsure = before
                ret = t.page.after(outcome)
                t.assertIs(ret._unsure, unsure)

    def test_unasked(t) -> None:
        ret = t.page.unasked()
        t.assertIs(ret, t.page)


class AdditionPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.AdditionPage."""

    def setUp(t) -> None:
        use_keys(t)
        pin_labels(t)
        t.page = task_page()
        t.subtask_page = subtask_page()

    def test_starts_in_edit(t) -> None:
        for name, page in (('task', t.page), ('subtask', t.subtask_page)):
            with t.subTest(name):
                ret = page.starts_in_edit
                t.assertIs(ret, True)

    def test_fields(t) -> None:
        texts = {
            'title': 'A\x1b',
            'due': 'b',
            'priority': 'c',
            'tags': 'd',
            'loe': 'e',
            'repeat': 'f',
            'description': 'g\nh',
        }
        title, due, priority, *rest = FIELDS
        hint = 'enter starts a line, ctrl+s saves'
        description = Field('description', 'Description', hint, 'g\nh')
        for page, expected in (
            (t.page, (title, due, priority, *rest, description)),
            (t.subtask_page, (title, due, *rest, description)),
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
        hint = 'a title is needed: type one, then press ctrl+s'
        for title, expected in (('A task', None), (' ', Lack('title', hint))):
            with t.subTest(title=title):
                t.page.change = Addition('a-list', title)
                ret = t.page.lack
                t.assertEqual(ret, expected)


class EditPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.EditPage."""

    def setUp(t) -> None:
        use_keys(t)
        pin_labels(t)
        t.stored = {
            'title': 'A stored\x1btask',
            'due': 'old b',
            'priority': 'old c',
            'tags': 'old d',
            'loe': 'old e',
            'repeat': 'old f',
            'description': 'g\th',
        }
        t.change = Mock(
            spec=[
                'has_title',
                'is_changed',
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
            kind='task',
            list_name='a\tlist',
            stored=Mock(spec=list(t.stored), **t.stored),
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
        hint = 'enter starts a line, ctrl+s saves'
        description = Field('description', 'Description', hint, 'g\nh')
        title, due, priority, *rest = (
            replace(field, stored=t.stored[field.name])
            for field in (*FIELDS, description)
        )
        for kind, expected in (
            ('task', (title, due, priority, *rest)),
            ('subtask', (title, due, *rest)),
        ):
            with t.subTest(kind):
                t.change.kind = kind
                ret = t.page.fields
                t.assertEqual(ret, expected)

    def test_replaced(t) -> None:
        ret = t.page.replaced
        expected = (
            'A field shows \ufffd for each character that a screen cannot '
            'show. The text of the task keeps the character itself, unless '
            'btodo refuses it: then delete the \ufffd. A description can show '
            'a line break instead, and an edit of the description stores the '
            'line break.'
        )
        t.assertEqual(ret, expected)

    def test_filled(t) -> None:
        texts: dict[str, Any] = {
            'title': ' A',
            'due': 'b',
            'priority': 'c',
            'tags': 'd',
            'loe': 'e',
            'repeat': 'f',
        }
        task = ('a-list', 'ab12cd', t.change.stored)
        old: dict[str, Any] = dict.fromkeys([*texts, 'description'], 'x')
        t.page.change = Edit(*task, **old, is_subtask=True)
        for label, typed, expected in (
            ('a new description', 'e\n\n  f\n', 'e\nf'),
            ('the stored one keeps its tab', 'g\th', 'g\th'),
        ):
            with t.subTest(label):
                ret = t.page.filled({**texts, 'description': typed})

                change = replace(t.page.change, **texts, description=expected)
                t.assertEqual(ret.change, change)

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

    def test_starts_in_edit(t) -> None:
        ret = t.page.starts_in_edit
        t.assertIs(ret, False)

    def test_save_again(t) -> None:
        ret = t.page.save_again('a key')
        t.assertEqual(ret, 'press a key again to save the task')

    def test_lack(t) -> None:
        no_title = Lack(
            'title', 'a title is needed: type one, then press ctrl+s'
        )
        no_change = Lack(
            None,
            'no change to save: change a field, or press escape to go back',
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


class AnnotationPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.AnnotationPage."""

    def setUp(t) -> None:
        use_keys(t)
        pin_labels(t)
        annotation = Annotation('a\tlist', 'ab12cd', 'A\x1btask')
        t.page = AnnotationPage(annotation, 'agent', sentinel.write)

    def test_starts_in_edit(t) -> None:
        ret = t.page.starts_in_edit
        t.assertIs(ret, True)

    def test_fields(t) -> None:
        ret = t.page.filled({'text': ' A\x1b'}).fields
        t.assertEqual(ret, (Field('text', 'Note', 'needed', ' A\x1b'),))

    def test_target(t) -> None:
        for is_subtask, mark in (
            (False, 'Task         '),
            (True, 'Subtask      '),
        ):
            with t.subTest(is_subtask=is_subtask):
                t.page.change = replace(t.page.change, is_subtask=is_subtask)

                ret = t.page.target

                entries = (
                    Entry(mark, 'A\ufffdtask', is_cut=True),
                    Entry('List         ', 'a\ufffdlist'),
                )
                t.assertEqual(ret, Block('New note', entries))

    def test_save_again(t) -> None:
        ret = t.page.save_again('a key')
        t.assertEqual(ret, 'press a key again to add the note')

    def test_lack(t) -> None:
        hint = 'a note is needed: type one, then press ctrl+s'
        for text, expected in (('A note', None), (' ', Lack('text', hint))):
            with t.subTest(text=text):
                t.page.change = Annotation('a-list', 'ab12cd', 'A task', text)
                ret = t.page.lack
                t.assertEqual(ret, expected)


def task_page() -> AdditionPage:
    """The page of a new top-level task."""
    return AdditionPage(Addition('a\tlist'), 'agent\x1b', sentinel.write)


def subtask_page() -> AdditionPage:
    """The page of a new subtask."""
    parent = Mock(spec=['title'], title='A\x1btask')
    addition = Addition('a\tlist', parent=parent)
    return AdditionPage(addition, 'agent', sentinel.write)
