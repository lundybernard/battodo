from dataclasses import asdict, replace
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from ..edit import Edit, Outcome, TaskReceipt, _Texts
from .pinned_labels import pin_labels

SRC = 'battodo.tui.edit'
STORED = _Texts(
    'A task', '2026-08-31', '3', 'home', '2', '7d', 'A line\nAnother'
)
# The texts of a task that has only a title.
BARE = _Texts('A task', '', '', '', '', '', '')
# A description that a message cuts, and what the message shows of it.
LONG = f'a line\n{"b" * 60}\na line'
CUT = f'a line / {"b" * 5}…{"b" * 5} / a line'


class EditTests(TestCase):
    """Unit tests for battodo.tui.edit.Edit."""

    def setUp(t) -> None:
        pin_labels(t)
        t.edit = an_edit(STORED)
        t.bare = an_edit(BARE)

    def test_of_task(t) -> None:
        for task_id, expected in (('ab12cd', 'ab12cd'), (None, '')):
            with t.subTest('default parameters', task_id=task_id):
                ret = Edit.of_task('a-list', a_task(STORED, task_id))
                t.assertEqual(ret, replace(t.edit, task_id=expected))

        with t.subTest('a subtask'):
            ret = Edit.of_task('a-list', a_task(STORED), is_subtask=True)
            t.assertEqual(ret, replace(t.edit, is_subtask=True))

    def test_over(t) -> None:
        new = _Texts(
            'A chore', '2026-09-01', '4', 'garden', '5', '1w', 'A text'
        )
        every = _Texts('a', 'b', 'c', 'd', 'e', 'f', 'g')
        for label, typed, texts in (
            ('no change', {}, new),
            ('a changed field', {'due': 'x'}, replace(new, due='x')),
            ('an emptied field', {'tags': ''}, replace(new, tags='')),
            ('every field', asdict(every), every),
            ('both to one value', {'due': '2026-09-01'}, new),
        ):
            with t.subTest(label):
                edit = changed(t.edit, **typed)

                ret = edit.over('b-list', a_task(new))

                expected = an_edit(texts, stored=new, list_name='b-list')
                t.assertEqual(ret, expected)
                t.assertEqual(ret.rewritten, tuple(asdict(new)))

        with t.subTest('a read of the same texts'):
            edit = replace(t.edit, due='x')
            ret = edit.over('a-list', a_task(STORED))
            t.assertEqual(ret, edit)
            t.assertEqual(ret.rewritten, ())

        with t.subTest('a second change by another writer'):
            edit = replace(t.edit, title='a', rewritten=('title',))
            ret = edit.over('a-list', a_task(replace(STORED, due='')))
            t.assertEqual(ret.rewritten, ('title', 'due'))

        with t.subTest('a subtask'):
            edit = replace(t.edit, is_subtask=True)
            ret = edit.over('a-list', a_task(STORED))
            t.assertEqual(ret, edit)

    def test_is_changed(t) -> None:
        with t.subTest('no change'):
            ret = t.edit.is_changed
            t.assertIs(ret, False)

        for typed in (
            {'title': 'A task '},
            {'due': ''},
            {'priority': '4'},
            {'tags': 'home,'},
            {'loe': '02'},
            {'repeat': '7D'},
            {'description': 'A line'},
        ):
            with t.subTest(typed):
                ret = changed(t.edit, **typed).is_changed
                t.assertIs(ret, True)

    def test_given(t) -> None:
        for name in asdict(STORED):
            for edit in (t.edit, t.bare):
                with t.subTest('no change', name=name, edit=edit):
                    ret = edit.given(name)
                    t.assertIsNone(ret)

            with t.subTest('a new text', name=name):
                edit = changed(t.edit, **{name: 'a text'})
                ret = edit.given(name)
                t.assertEqual(ret, 'a text')

            edit = changed(t.edit, **{name: ''})
            with t.subTest('no text: default parameters', name=name):
                ret = edit.given(name)
                t.assertEqual(ret, 'None')

            with t.subTest('no text: another word', name=name):
                ret = edit.given(name, empty='')
                t.assertEqual(ret, '')

    def test_kind(t) -> None:
        for is_subtask, expected in ((False, 'task'), (True, 'subtask')):
            with t.subTest(expected):
                ret = replace(t.edit, is_subtask=is_subtask).kind
                t.assertEqual(ret, expected)

    def test_refusal(t) -> None:
        with t.subTest('a task with an id'):
            ret = t.edit.refusal
            t.assertEqual(ret, '')

        with t.subTest('a task without an id'):
            ret = replace(t.edit, task_id='').refusal
            expected = (
                "'A task' takes no change here: it has no id. On the command "
                "line, a note gives it one: btodo task '<a part of its "
                "title>' note '<a note>'"
            )
            t.assertEqual(ret, expected)

    def test_has_title(t) -> None:
        for title, expected in (('A task', True), ('', False), (' ', False)):
            with t.subTest(title=title):
                ret = replace(t.edit, title=title).has_title
                t.assertIs(ret, expected)

    def test_progress(t) -> None:
        ret = replace(t.edit, title='A chore').progress
        expected = (
            "changing 'A task': a quit waits for the end of this write, and "
            'no other write starts before it'
        )
        t.assertEqual(ret, expected)

    @patch(f'{SRC}.refused_field', autospec=True, return_value='a field')
    @patch(f'{SRC}.refusal_text', autospec=True, return_value='a text')
    def test_after_refusal(t, text: Mock, field: Mock) -> None:
        error = OSError()

        ret = replace(t.edit, title='A chore').after_refusal(error)

        message = "'A task' is not changed: a text"
        t.assertEqual(
            ret, Outcome(False, 'a-list', (message,), field='a field')
        )
        text.assert_called_once_with(error)
        field.assert_called_once_with(error)

    def test_after_change(t) -> None:
        for label, edit, rewritten, held in (
            ('another field', replace(t.edit, title='A chore'), ('due',), ''),
            (
                'the same fields',
                replace(t.edit, title='A chore', due='', priority='4'),
                ('title', 'due', 'tags'),
                " Where you typed, it holds title 'A task', due '2026-08-31'.",
            ),
            (
                'a field that another writer cleared',
                replace(t.bare, due='2026-10-01'),
                ('due',),
                ' Where you typed, it holds no due.',
            ),
            (
                'the effort',
                replace(t.edit, loe='3'),
                ('loe',),
                " Where you typed, it holds effort '2'.",
            ),
            (
                'the repeat',
                replace(t.edit, repeat='1w'),
                ('repeat',),
                " Where you typed, it holds repeat '7d'.",
            ),
            (
                'each line of a description',
                replace(t.edit, description='A text'),
                ('description',),
                " Where you typed, it holds description 'A line / Another'.",
            ),
            (
                'the start and the end of a long description',
                an_edit(STORED, stored=replace(STORED, description=LONG)),
                ('description',),
                f" Where you typed, it holds description '{CUT}'.",
            ),
        ):
            with t.subTest(label):
                edit = replace(edit, rewritten=rewritten)

                ret = edit.after_change()

                message = (
                    "'A task' is not changed: another writer changed it."
                    f'{held} The fields that you did not change show the new '
                    'values. Save again to write yours'
                )
                t.assertEqual(
                    ret, Outcome(False, 'a-list', (message,), asks=edit)
                )

        with t.subTest('a long text in every field'):
            stored = _Texts(*(name * 100 for name in 'abcdefg'))
            names = tuple(asdict(stored))
            edit = replace(an_edit(STORED, stored=stored), rewritten=names)

            ret = edit.after_change()

            # A banner takes the middle out of a longer message.
            t.assertLessEqual(len(ret.messages[0]), 500)

    def test_after_failure(t) -> None:
        for error, reason in (
            (OSError('why'), 'why'),
            (KeyError(), 'KeyError'),
        ):
            with t.subTest(error=error):
                ret = t.edit.after_failure(error)
                message = (
                    f"'A task' can be changed or not: {reason}; look at the "
                    'task before you send the form again'
                )
                expected = Outcome(False, 'a-list', (message,), unsure=True)
                t.assertEqual(ret, expected)

    def test_after_write(t) -> None:
        for label, typed, written, summary in (
            (
                'each field, as the task holds it',
                _Texts(
                    ' A chore ', '20260912', '4', 'a,b', '5', '1W', 'a\nb\nc'
                ),
                _Texts('A chore', '2026-09-12', '4', 'a,b', '5', '1W', 'a\nb'),
                (
                    "'A task' is changed: title 'A chore', due '2026-09-12', "
                    "priority '4', tags 'a,b', effort '5', repeat '1W', "
                    "description 'a…'"
                ),
            ),
            (
                'a description of one line',
                replace(STORED, description='a'),
                replace(STORED, description='a'),
                "'A task' is changed: description 'a'",
            ),
            (
                'cleared fields',
                replace(BARE, priority='3', tags='None'),
                replace(BARE, priority='3'),
                (
                    "'A task' is changed: no due, no tags, no effort, no "
                    'repeat, no description'
                ),
            ),
            (
                'a field that another writer changed',
                replace(STORED, priority='4'),
                replace(STORED, priority='4', tags='garden'),
                "'A task' is changed: priority '4'",
            ),
        ):
            with t.subTest(label):
                edit = an_edit(typed, stored=STORED)

                ret = edit.after_write(a_receipt(a_task(written)))

                expected = Outcome(
                    True,
                    'a-list',
                    ('a', 'b'),
                    summary,
                    renewed=an_edit(written),
                )
                t.assertEqual(ret, expected)

        with t.subTest('a subtask'):
            edit = replace(t.edit, due='', is_subtask=True)
            written = replace(STORED, due='')

            ret = edit.after_write(a_receipt(a_task(written)))

            renewed = replace(an_edit(written), is_subtask=True)
            t.assertEqual(ret.renewed, renewed)

        with t.subTest('a task that btodo cannot read again'):
            ret = t.edit.after_write(a_receipt(None))
            summary = "'A task' is changed"
            t.assertEqual(ret, Outcome(True, 'a-list', ('a', 'b'), summary))


class TextsTests(TestCase):
    """Unit tests for battodo.tui.edit._Texts."""

    def test_of_task(t) -> None:
        for label, title, fields, description, expected in (
            (
                'raw texts',
                'A \x1btask',
                {
                    'P': '03',
                    'DUE': 'soon',
                    'TAGS': 'a,,b, c',
                    'LOE': 'some',
                    'REPEAT': 'often',
                },
                'A\x1b\nline',
                _Texts(
                    'A \x1btask',
                    *('soon', '03', 'a,,b, c', 'some', 'often'),
                    'A\x1b\nline',
                ),
            ),
            ('no field', 'A task', {}, None, BARE),
        ):
            with t.subTest(label):
                task = Mock(
                    spec=['title', 'fields', 'description'],
                    title=title,
                    fields=fields,
                    description=description,
                )

                ret = _Texts.of_task(task)

                t.assertEqual(ret, expected)

    def test_short(t) -> None:
        long = replace(STORED, title='a' * 28, tags='b' * 14 + 'c' * 15)
        ret = long.short
        t.assertEqual(ret, replace(long, tags='b' * 14 + '…' + 'c' * 14))


def an_edit(
    texts: _Texts, stored: _Texts | None = None, list_name: str = 'a-list'
) -> Edit:
    """An edit with `texts` in its fields, unchanged without `stored`."""
    return Edit(
        list_name,
        'ab12cd',
        stored or texts,
        **asdict(texts),
        is_subtask=False,
    )


def changed(edit: Edit, **texts: Any) -> Edit:
    """The edit with each of `texts` in the field that it names."""
    return replace(edit, **texts)


def a_task(texts: _Texts, task_id: str | None = 'ab12cd') -> Any:
    """A task whose lines hold `texts`."""
    fields = {
        'P': texts.priority,
        'DUE': texts.due,
        'TAGS': texts.tags,
        'LOE': texts.loe,
        'REPEAT': texts.repeat,
    }
    return Mock(
        spec=['task_id', 'title', 'fields', 'description'],
        task_id=task_id,
        title=texts.title,
        fields=fields,
        description=texts.description or None,
    )


def a_receipt(task: Any) -> TaskReceipt:
    """The receipt of an update, with two warnings."""
    return TaskReceipt(
        task, 'ab12cd', ('a line',), Path('a-list.md'), ('a', 'b')
    )
