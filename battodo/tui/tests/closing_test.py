from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import Mock

from ..closing import (
    Closing,
    LastSubtaskError,
    Outcome,
    RefusalError,
    TaskReceipt,
)


class ClosingTests(TestCase):
    """Unit tests for battodo.tui.closing.Closing."""

    def setUp(t) -> None:
        t.closing = Closing('a-list', 'ab12cd', 'A task', scratch=False)

    def test_of_task(t) -> None:
        task = Mock(
            spec=['task_id', 'title', 'due', 'open_subtasks', 'added'],
            task_id='ab12cd',
            title='A task',
            due='2026-08-05',
            open_subtasks=['a step', 'another step'],
            added='2026-08-01',
        )
        for task_id, expected in (('ab12cd', 'ab12cd'), (None, '')):
            with t.subTest(task_id=task_id):
                task.task_id = task_id

                ret = Closing.of_task('a-list', task)

                t.assertEqual(
                    ret,
                    Closing(
                        'a-list',
                        expected,
                        'A task',
                        scratch=False,
                        due='2026-08-05',
                        subtasks=2,
                        added='2026-08-01',
                    ),
                )

        with t.subTest('a subtask'):
            ret = Closing.of_task('a-list', task, above=('A group', 'A task'))
            t.assertEqual(ret.above, ('A group', 'A task'))

    def test_require_id(t) -> None:
        with t.subTest('a task with an id'):
            t.closing.require_id()

        with t.subTest('a task without an id'):
            closing = Closing('a-list', '', 'A task', scratch=False)

            with t.assertRaises(RefusalError) as caught:
                closing.require_id()

            t.assertEqual(
                str(caught.exception),
                'it has no id. On the command line, a note gives it one: '
                "btodo task '<a part of its title>' note '<a note>'",
            )

    def test_below(t) -> None:
        with t.subTest('a top-level task'):
            ret = t.closing.below([])
            t.assertEqual((ret.above, ret.others), ((), 0))

        task = Mock(spec=['title', 'open_subtasks'], title='A task')
        ticked = Mock(
            spec=['title', 'done'], title='A ticked group', done=True
        )
        group = Mock(spec=['title', 'done'], title='A group', done=False)
        for label, groups, open_subtasks, expected in (
            ('the last one', [], ['the step'], 0),
            ('two more', [], ['the step', 'a step', 'another step'], 2),
            ('below an open group', [group], ['A group', 'the step'], 0),
            ('below a ticked group', [ticked], ['the step', 'a step'], 1),
            (
                'below both',
                *([ticked, group], ['A group', 'the step'], 0),
            ),
        ):
            with t.subTest(label):
                task.open_subtasks = open_subtasks

                ret = t.closing.below([task, *groups])

                above = (*(each.title for each in groups[::-1]), 'A task')
                t.assertEqual(ret, t.closing)
                t.assertEqual((ret.above, ret.others), (above, expected))

        with t.subTest('a group with an open subtask of its own'):
            task.open_subtasks = ['the step', 'its own step', 'a step']
            ret = replace(t.closing, subtasks=1).below([task])
            t.assertEqual(ret.others, 1)

    def test_confirms(t) -> None:
        shown: dict[str, Any] = {
            'title': 'A task',
            'task_id': 'ab12cd',
            'repeats': False,
            'subtask_count': 2,
        }
        last = LastSubtaskError(**shown)
        for label, facts, others, expected in (
            ('the same question', {}, 1, True),
            ('another task', {'task_id': 'ef56ab'}, 1, False),
            ('another title', {'title': 'Renamed'}, 1, False),
            ('a task that repeats', {'repeats': True}, 1, False),
            # The question shows this count only for a task that repeats.
            ('another count', {'subtask_count': 3}, 1, True),
            ('another open subtask', {}, 2, False),
        ):
            with t.subTest(label):
                asked = replace(t.closing, last=last, others=1)
                found = replace(t.closing, others=others)
                refusal = LastSubtaskError(**(shown | facts))

                ret = asked.confirms(found, refusal)

                t.assertIs(ret, expected)

        for count, expected in ((2, True), (3, False)):
            with t.subTest('the count of a task that repeats', count=count):
                repeating = LastSubtaskError(
                    'A task', 'ab12cd', repeats=True, subtask_count=2
                )
                asked = replace(t.closing, last=repeating)
                refusal = LastSubtaskError(
                    'A task', 'ab12cd', repeats=True, subtask_count=count
                )

                ret = asked.confirms(t.closing, refusal)

                t.assertIs(ret, expected)

        for title, expected in (('A group', True), ('B', False)):
            with t.subTest('the task between the two', title=title):
                asked = replace(
                    t.closing, last=last, above=('A group', 'A task')
                )
                found = replace(t.closing, above=(title, 'A task'))

                ret = asked.confirms(found, last)

                t.assertIs(ret, expected)

        with t.subTest('no question before'):
            ret = t.closing.confirms(t.closing, last)
            t.assertIs(ret, False)

    def test_progress(t) -> None:
        for label, title, name in (
            ('a short title', 'A task', "'A task'"),
            ('a long title', 'x' * 99 + 'y' * 99, f"'{'x' * 30}…{'y' * 30}'"),
        ):
            with t.subTest(label):
                closing = Closing('a-list', 'ab12cd', title, scratch=False)
                ret = closing.progress
                t.assertEqual(
                    ret,
                    f'closing {name}: a quit waits for the end of this write, '
                    'and no other write starts before it',
                )

    def test_after_change(t) -> None:
        ret = t.closing.after_change('b-list')
        message = (
            "'A task' is not closed: its title, its list, a date or the count "
            'of open subtasks changed after the UI last read the task'
        )
        t.assertEqual(ret, Outcome(False, 'b-list', (message,)))

    def test_after_refusal(t) -> None:
        with t.subTest('a refusal'):
            ret = t.closing.after_refusal(RefusalError('why', field='actor'))
            message = "'A task' is not closed: actor: why"
            t.assertEqual(ret, Outcome(False, 'a-list', (message,)))

        cases: tuple[tuple[str, dict[str, bool], bool], ...] = (
            ('default parameters', {}, False),
            ('after another question', {'again': True}, True),
        )
        for label, options, again in cases:
            with t.subTest(label):
                closing = Closing('a-list', 'st01ab', 'A step', scratch=False)
                error = LastSubtaskError(
                    'A task', 'ab12cd', repeats=False, subtask_count=2
                )

                ret = closing.after_refusal(error, **options)

                message = (
                    "'A step' is not closed: its close also completes 'A task'"
                )
                t.assertEqual(
                    ret, Outcome(False, 'a-list', (message,), asks=closing)
                )
                assert isinstance(ret.asks, Closing)
                t.assertIs(ret.asks.last, error)
                t.assertIs(ret.asks.again, again)

    def test_after_failure(t) -> None:
        for label, error, reason in (
            ('an error with a text', OSError('why'), 'why'),
            ('an error without a text', KeyError(), 'KeyError'),
        ):
            with t.subTest(label):
                ret = t.closing.after_failure(error)
                message = (
                    f"'A task' can be closed or not: {reason}; look at the "
                    'task before you repeat the change'
                )
                expected = Outcome(False, 'a-list', (message,), unsure=True)
                t.assertEqual(ret, expected)

    def test_after_write(t) -> None:
        for label, due, warnings, messages in (
            ('a plain close', None, (), ()),
            ('a warning', None, ('a', 'b'), ('a', 'b')),
            (
                'a repeating task',
                '2026-08-12',
                ('a',),
                (
                    'a',
                    "'A task' repeats: it is open again, and due 2026-08-12",
                ),
            ),
        ):
            with t.subTest(label):
                task = Mock(spec=['due'], due=due) if due else None
                receipt = TaskReceipt(
                    task, 'ab12cd', ('a line',), Path('a-list.md'), warnings
                )

                ret = t.closing.after_write(receipt)

                summary = "'A task' is completed"
                t.assertEqual(ret, Outcome(True, 'a-list', messages, summary))

        with t.subTest('a scratch'):
            closing = Closing('a-list', 'ab12cd', 'A task', scratch=True)
            ret = closing.after_write(receipt)
            t.assertEqual(ret.summary, "'A task' is scratched")

        closing = Closing(
            'a-list', 'st01ab', 'A step', False, above=('A group', 'A task')
        )
        again = "'A task' repeats: it is open again, and due 2026-08-12"
        reopened = Mock(spec=['due'], due='2026-08-12')
        group = ", and with it 'A group'"
        both = f"{group}, 'A task'"
        for label, closed, task, stays, said, more in (
            ('a subtask', 1, None, True, [], ''),
            ('a subtask of an open task', 1, reopened, True, [], ''),
            ('its group too', 2, reopened, True, [], group),
            ('a last subtask', 3, None, False, [], both),
            ('of a repeating task', 3, reopened, False, [again], both),
        ):
            with t.subTest(label):
                receipt = TaskReceipt(
                    None,
                    'st01ab',
                    ('a line',) * closed,
                    Path('a-list.md'),
                    ('a warning',),
                )

                ret = closing.after_write(receipt, task)

                t.assertEqual(
                    ret,
                    Outcome(
                        True,
                        'a-list',
                        ('a warning', *said),
                        f"'A step' is completed{more}",
                        stays=stays,
                    ),
                )
