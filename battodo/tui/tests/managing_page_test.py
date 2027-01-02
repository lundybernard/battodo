from unittest import TestCase
from unittest.mock import Mock, sentinel

from ..managing_page import (
    Block,
    Entry,
    Field,
    Lack,
    LeaveLines,
    ManagingPage,
)
from .form_page_test import use_keys
from .pinned_labels import pin_labels


class ManagingPageTests(TestCase):
    """Unit tests for battodo.tui.managing_page.ManagingPage."""

    maxDiff = None

    def setUp(t) -> None:
        use_keys(t)
        use_keys(t, 'managing_page')
        pin_labels(t)
        t.texts = {
            'outcome': 'done',
            'date': '2026-08-05',
            'note': 'A\x1b',
            'attrs': 'b',
            'due': 'c',
            'repeat': 'd',
        }
        t.stored = {**t.texts, 'note': '', 'attrs': ''}
        t.change = Mock(
            spec=[
                'text',
                'stored_text',
                'filled',
                'end',
                'date',
                'today',
                'has_change',
                'kind',
                'list_name',
                'title',
                'subtasks',
                'above',
                'unsure',
            ],
            text=t.texts.__getitem__,
            stored_text=t.stored.__getitem__,
            end=Mock(
                spec=['closes', 'scratch', 'word'],
                closes=True,
                scratch=False,
                word='done',
            ),
            date='2026-08-05',
            today='2026-08-05',
            has_change=True,
            kind='task',
            list_name='a\tlist',
            title='A\x1btask',
            subtasks=2,
            above=(),
            unsure=False,
        )
        t.page = ManagingPage(t.change, 'agent', sentinel.write)

    def test_fields(t) -> None:
        choices = (
            ('done', 'done'),
            ('scratched', 'scratched'),
            ('open', 'stays open'),
        )
        due, details = 'such as 2026-08-31', 'such as order=12, cost=4.50'
        day = f'{due}, the day of the record'

        ret = t.page.fields

        t.assertEqual(
            ret,
            (
                Field('outcome', 'Outcome', '', 'done', 'done', choices),
                Field('date', 'Date', day, '2026-08-05', '2026-08-05'),
                Field('note', 'Note', 'none', 'A\x1b'),
                Field('attrs', 'Details', details, 'b'),
                Field('due', 'Due', due, 'c', 'c'),
                Field('repeat', 'Repeat', 'such as 7d or weekly:mon', *'dd'),
            ),
        )

    def test_filled(t) -> None:
        # No line of the form is a description, but a row of `FORMS` can add it.
        t.stored['description'] = 'Old'
        t.texts['description'] = 'Old'

        ret = t.page.filled({'note': ' New', 'description': ' a\n\n\tb '})

        t.change.filled.assert_called_once_with(
            {'note': ' New', 'description': 'a\nb'}
        )
        t.assertIs(ret.change, t.change.filled.return_value)

    def test_target(t) -> None:
        entries = (
            Entry('Task         ', 'A\ufffdtask', is_cut=True),
            Entry('List         ', 'a\ufffdlist'),
            Entry('Subtasks     ', '2 open'),
        )

        ret = t.page.target

        t.assertEqual(ret, Block('Manage task', entries))

    def test_starts_in_edit(t) -> None:
        ret = t.page.starts_in_edit
        t.assertIs(ret, False)

    def test_closes(t) -> None:
        ret = t.page.closes
        t.assertIs(ret, True)

    def test_is_bare_scratch(t) -> None:
        for label, scratch, changed, expected in (
            ('a scratch', True, {}, True),
            ('a scratch by the outcome', True, {'outcome': 'scratched'}, True),
            ('a scratch with a day', True, {'date': 'x'}, False),
            ('another outcome', False, {}, False),
        ):
            with t.subTest(label):
                texts = {**t.stored, **changed}
                t.change.end.scratch = scratch
                t.change.text = texts.__getitem__

                ret = t.page.is_bare_scratch

                t.assertIs(ret, expected)

    def test_save_question(t) -> None:
        ret = t.page.save_question
        t.assertEqual(ret, "done? enter saves. Task: 'A\ufffdtask'")

    def test_leave(t) -> None:
        close = LeaveLines(
            'The close is not saved. ctrl+s saves it, escape again goes back.',
            'The close is not saved. ctrl+s saves it, escape goes back.',
            'The close is not saved.',
        )
        change = LeaveLines(
            'press escape again to drop what you typed',
            'A change is not saved. ctrl+s saves it, escape goes back.',
        )
        unknown = LeaveLines(
            'The result of a save is not known. Look at the task. escape '
            'again goes back.',
            'The result of a save is not known. Look at the task. escape '
            'goes back.',
            quit=(
                'The result of a save is not known. Look at the task. :q! '
                'quits.'
            ),
        )
        opened, noted = {'outcome': 'open'}, {'note': ''}
        for label, closes, unsure, stored, expected in (
            ('a close', True, False, opened, close),
            ('a close and a note', True, False, {**opened, **noted}, change),
            (
                'a close on another day',
                True,
                False,
                {**opened, 'date': '2026-08-04'},
                change,
            ),
            ('a task that stays open', False, False, noted, change),
            ('a close that can be done or not', True, True, opened, unknown),
            (
                'the same with a note',
                True,
                True,
                {**opened, **noted},
                unknown,
            ),
            ('a note after such a close', False, True, noted, unknown),
        ):
            with t.subTest(label):
                t.stored.update({**t.texts, **stored})
                t.change.end.closes = closes
                t.change.unsure = unsure

                ret = t.page.leave

                t.assertEqual(ret, expected)

    def test_save_again(t) -> None:
        ret = t.page.save_again('a key')
        t.assertEqual(ret, 'press a key again to save the task')

    def test_lack(t) -> None:
        only_open = '{} changes only a task that stays open'.format
        day_alone = (
            'Date alone is no change: change another field, or press escape '
            'to go back'
        )
        no_change = (
            'no change to save: change a field, or press escape to go back'
        )
        for label, closes, changed, has_change, expected in (
            ('a close', True, {}, False, None),
            ('a close, by its own lines', True, {'date': 'x'}, True, None),
            (
                'a close with another due date',
                True,
                {'due': ''},
                True,
                Lack('due', only_open('Due')),
            ),
            (
                'a close with another repeat',
                True,
                {'repeat': 'x'},
                True,
                Lack('repeat', only_open('Repeat')),
            ),
            ('a change', False, {'due': 'x'}, True, None),
            ('no change', False, {}, False, Lack(None, no_change)),
            ('a day of a change', False, {'date': 'x'}, True, None),
            ('a day alone', False, {'date': ''}, False, Lack(None, day_alone)),
        ):
            with t.subTest(label):
                t.change.end.closes = closes
                t.change.has_change = has_change
                texts = {**t.texts, **changed}
                t.change.text = texts.__getitem__
                t.change.date = texts['date']

                ret = t.page.lack

                t.assertEqual(ret, expected)
