from dataclasses import replace
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from ..closing import LastSubtaskError
from ..key_table import Act
from ..managing import Closing, Edit, End, Managing, Outcome, TaskReceipt
from ..outcome import RefusalError
from .pinned_labels import pin_labels

TODAY = '2026-08-05'


def task(**changed: Any) -> Mock:
    """An open task of a list, as one read holds it."""
    values = {
        'task_id': 'ab12cd',
        'title': 'A task',
        'fields': {'DUE': '2026-08-01', 'REPEAT': '7d'},
        'description': None,
        'open_subtasks': ['a step'],
        'added': '2026-07-01',
    }
    return Mock(spec=list(values), **{**values, **changed})


class ManagingTests(TestCase):
    """Unit tests for battodo.tui.managing.Managing."""

    maxDiff = None

    def setUp(t) -> None:
        pin_labels(t)
        rows = {'save': Act(('ctrl+s',), 'Save', '')}
        t.enterContext(patch.dict('battodo.tui.key_table.TABLE', rows))
        t.edit = Edit.of_task('a-list', task())
        t.done = Managing(t.edit, 1, '2026-07-01', TODAY, 'done', TODAY)
        t.scratched = replace(t.done, outcome='scratched')
        t.open = replace(t.done, outcome='open')
        t.receipt = Mock(
            spec=TaskReceipt, entries=['one'], task=None, warnings=('why',)
        )

    def test_of_task(t) -> None:
        ret = Managing.of_task('a-list', task(), 'done', TODAY)
        t.assertEqual(ret, t.done)

    def test_over(t) -> None:
        typed = t.done.filled({'due': '2026-08-09', 'note': 'A note'})
        with t.subTest('the same task'):
            ret = typed.over('a-list', task())
            t.assertEqual(ret, typed)

        for label, list_name, changed in (
            ('a list', 'b-list', {}),
            ('a title', 'a-list', {'title': 'Another'}),
            ('a due date', 'a-list', {'fields': {'REPEAT': '7d'}}),
            ('a repeat', 'a-list', {'fields': {'DUE': '2026-08-01'}}),
            ('a subtask', 'a-list', {'open_subtasks': []}),
            ('the day of its entry', 'a-list', {'added': TODAY}),
            ('a description', 'a-list', {'description': 'A line'}),
        ):
            with t.subTest('another value', label=label):
                ret = typed.over(list_name, task(**changed))

                t.assertNotEqual(ret, typed)
                # The texts of the user stay.
                texts = (ret.text('due'), ret.text('note'))
                t.assertEqual(texts, ('2026-08-09', 'A note'))

    def test_filled(t) -> None:
        texts = {
            'outcome': 'open',
            'date': 'a',
            'note': 'b',
            'attrs': 'c',
            'due': 'd',
            'repeat': 'e',
            'tags': 'f',
        }

        filled = t.done.filled(texts)
        ret = {name: filled.text(name) for name in texts}
        stored = {name: filled.stored_text(name) for name in texts}

        t.assertEqual(ret, texts)
        t.assertEqual(
            stored,
            {
                # The task is open, also where the form opens at a close.
                'outcome': 'open',
                'date': TODAY,
                'note': '',
                'attrs': '',
                'due': '2026-08-01',
                'repeat': '7d',
                'tags': '',
            },
        )

    def test_end(t) -> None:
        for change, expected in (
            (t.done, End('Complete')),
            (t.scratched, End('scratched', scratch=True)),
            (t.open, End('Open', closes=False)),
        ):
            with t.subTest(change.outcome):
                ret = change.end
                t.assertEqual(ret, expected)

    def test_closing(t) -> None:
        for change, scratch in ((t.done, False), (t.scratched, True)):
            with t.subTest(change.outcome):
                ret = change.closing
                expected = Closing(
                    'a-list', 'ab12cd', 'A task', scratch, subtasks=1
                )
                t.assertEqual(ret, expected)

    def test_close_refusal(t) -> None:
        subtask = replace(t.edit, is_subtask=True)
        refusal = "'A task' has 1 open subtask: tick it first"
        for label, change, edit, expected in (
            ('a top-level task', t.done, t.edit, ''),
            ('a subtask, as done', t.done, subtask, refusal),
            ('a subtask, as scratched', t.scratched, subtask, ''),
        ):
            with t.subTest(label):
                ret = replace(change, edit=edit).close_refusal
                t.assertEqual(ret, expected)

    def test_refusal(t) -> None:
        no_id = (
            "'A task' takes no change here: it has no id. On the command "
            "line, a note gives it one: btodo task '<a part of its title>' "
            "note '<a note>'"
        )
        for task_id, expected in (('ab12cd', ''), (None, no_id)):
            with t.subTest(task_id=task_id):
                change = Managing.of_task(
                    'a-list', task(task_id=task_id), 'done', TODAY
                )

                ret = change.refusal

                t.assertEqual(ret, expected)

    def test_given(t) -> None:
        for text, expected in (
            ('', None),
            (' \t', None),
            (' a b ', ' a b '),
        ):
            with t.subTest(text=text):
                change = replace(t.done, note=text, attrs=text)
                ret = (change.given_note, change.given_attrs)
                t.assertEqual(ret, (expected, expected))

    def test_has_change(t) -> None:
        for texts, expected in (
            ({}, False),
            ({'note': ' '}, False),
            ({'note': 'a'}, True),
            ({'attrs': 'a=b'}, True),
            ({'due': ''}, True),
            ({'date': '2026-08-02'}, False),
        ):
            with t.subTest(texts=texts):
                ret = t.open.filled(texts).has_change
                t.assertIs(ret, expected)

    def test_names(t) -> None:
        change = t.done
        ret = (change.kind, change.list_name, change.task_id, change.title)
        t.assertEqual(ret, ('task', 'a-list', 'ab12cd', 'A task'))

    def test_progress(t) -> None:
        for change, start in (
            (t.done, "closing 'A task': "),
            (t.open, "changing 'A task': "),
        ):
            with t.subTest(change.outcome):
                ret = change.progress
                t.assertEqual(ret[: len(start)], start)

    def test_after_refusal(t) -> None:
        for change, field, start, expected in (
            (t.done, 'date', 'closed: date: why', 'date'),
            (t.scratched, 'attrs', 'closed: details: why', 'attrs'),
            (t.open, 'selector', 'changed: id: why', 'selector'),
            # A call that writes a note alone has another name for it.
            (t.open, 'text', 'changed: note: why', 'note'),
            (t.open, None, 'changed: why', None),
        ):
            with t.subTest(change.outcome, field=field):
                error = RefusalError('why', field=field)

                ret = change.after_refusal(error)

                message = f"'A task' is not {start}"
                t.assertEqual(
                    ret, Outcome(False, 'a-list', (message,), field=expected)
                )

        with t.subTest('a task that is the last subtask of another one'):
            last = LastSubtaskError(
                'A parent', 'ta01ab', repeats=False, subtask_count=1
            )

            ret = t.done.after_refusal(last)

            message = (
                "'A task' is not closed: its close also completes the "
                "parent task 'A parent'. Press ctrl+s again to close both"
            )
            t.assertEqual(ret.messages, (message,))

    def test_after_change(t) -> None:
        again = 'Press ctrl+s again to save this form'
        fields = {'DUE': '2026-08-09'}
        others = {'title': 'B', 'open_subtasks': [], 'fields': fields}
        for label, change, list_name, changed, reason in (
            (
                'each value that differs',
                *(t.done, 'b-list', others),
                (
                    "closed: another writer changed it: title 'A task' is now "
                    "'B'; list 'a-list' is now 'b-list'; due '2026-08-01' is "
                    "now '2026-08-09'; repeat '7d' is now none; subtasks "
                    "'1 open' is now '0 open'"
                ),
            ),
            (
                'another field alone',
                *(t.open, 'a-list', {'description': 'A line'}),
                (
                    'changed: another writer changed it, but not its title, '
                    'list, due date, repeat or count of open subtasks'
                ),
            ),
        ):
            with t.subTest(label):
                found = change.over(list_name, task(**changed))

                ret = found.after_change()

                message = f"'{found.title}' is not {reason}. {again}"
                t.assertEqual(ret.messages, (message,))
                t.assertEqual(
                    (ret.written, ret.list_name, ret.asks),
                    (False, list_name, found),
                )

        with t.subTest('a banner shows the longest message whole'):
            old, new = 'a' * 90, 'b' * 90
            first = task(title=old, fields={'DUE': old, 'REPEAT': old})
            other = task(title=new, fields={'DUE': new, 'REPEAT': new})
            shown = Managing.of_task(old, first, 'open', TODAY)

            ret = shown.over(new, other).after_change()

            message = '; '.join(ret.messages)
            t.assertIn("; repeat '", message)
            t.assertLessEqual(len(message), 500)
            t.assertEqual(message[-len(again) :], again)

    def test_after_failure(t) -> None:
        step = replace(t.open, edit=replace(t.open.edit, is_subtask=True))
        for change, message, row in (
            (
                t.done,
                (
                    "'A task' can be closed or not: why; look at the task "
                    'before you repeat the change'
                ),
                'unsure',
            ),
            (
                t.open.filled({'due': 'x'}),
                (
                    "'A task' can be changed or not: why; look at the task "
                    'before you send the form again'
                ),
                'unsure',
            ),
            (
                replace(t.open, note='A note'),
                (
                    "the note on 'A task' can be in the journal or not: why; "
                    'look at the task before you send the form again'
                ),
                'unsure',
            ),
            (
                replace(t.open, attrs='a=1'),
                (
                    "the details on 'A task' can be in the journal or not: "
                    'why; look at the task before you send the form again'
                ),
                'unsure',
            ),
            (
                replace(t.open, note='A note', attrs='a=1'),
                (
                    "the note and the details on 'A task' can be in the "
                    'journal or not: why; look at the task before you send '
                    'the form again'
                ),
                'unsure',
            ),
            (
                replace(step, note='A note'),
                (
                    "the note on 'A task' can be in the journal or not: why; "
                    'look at the history of the subtask before you send the '
                    'form again'
                ),
                'unsure_history',
            ),
        ):
            with t.subTest(message):
                ret = change.after_failure(RuntimeError('why'))

                expected = Outcome(
                    False, 'a-list', (message,), unsure=True, leave_row=row
                )
                t.assertEqual(ret, expected)

    def test_after_write(t) -> None:
        noted = replace(t.open, note='A note')
        detailed = replace(t.open, attrs='a=1')
        for label, change, summary in (
            ('done', t.done, "'A task' is completed"),
            ('scratched', t.scratched, "'A task' is scratched"),
            (
                'today, in another form',
                replace(t.done, date='20260805'),
                "'A task' is completed",
            ),
            (
                'the day before, on which the form opened',
                replace(t.done, date='2026-08-04', today='2026-08-04'),
                "'A task' is completed for 2026-08-04",
            ),
            (
                'today, in a form that opened the day before',
                replace(t.done, today='2026-08-04'),
                "'A task' is completed",
            ),
            (
                'an earlier day',
                replace(t.scratched, date='2026-08-02'),
                "'A task' is scratched for 2026-08-02",
            ),
            (
                'a later day, as a week date',
                replace(t.done, date='2026-W51-5'),
                (
                    "'A task' is completed for 2026-12-18, a day that lies "
                    'ahead'
                ),
            ),
            (
                'a new due date',
                t.open.filled({'due': 'x'}),
                "'A task' is changed",
            ),
            (
                'a new due date and a note',
                noted.filled({'due': 'x'}),
                "'A task' is changed, and a note is added",
            ),
            (
                'a new due date and details',
                detailed.filled({'due': 'x'}),
                "'A task' is changed, and details are added",
            ),
            ('a note alone', noted, "a note is added to 'A task'"),
            ('details alone', detailed, "details are added to 'A task'"),
            (
                'a note and details',
                replace(noted, attrs='a=1'),
                "a note and details are added to 'A task'",
            ),
            (
                'details for an earlier day',
                replace(detailed, date='2026-08-02'),
                "details are added to 'A task', recorded for 2026-08-02",
            ),
            (
                'a new due date and a note for a later day',
                noted.filled({'due': 'x', 'date': '2026-W51-5'}),
                (
                    "'A task' is changed, and a note is added, recorded for "
                    '2026-12-18, a day that lies ahead'
                ),
            ),
        ):
            with t.subTest(label):
                ret = change.after_write(t.receipt, TODAY)
                expected = Outcome(True, 'a-list', ('why',), summary)
                t.assertEqual(ret, expected)

        t.receipt.task = Mock(spec=['due'], due='2026-08-12')
        for label, fields, old in (
            ('an old due date', {'DUE': '2026-08-01'}, '2026-08-01'),
            ('no old due date', {}, ''),
        ):
            with t.subTest('a repeating task', label=label):
                edit = Edit.of_task('a-list', task(fields=fields))
                ret = replace(t.done, edit=edit).after_write(t.receipt, TODAY)

                was = f' (it was due {old})' if old else ''
                again = (
                    "'A task' repeats: it is open again, and due "
                    f'2026-08-12{was}'
                )
                t.assertEqual(ret.messages, ('why', again))
