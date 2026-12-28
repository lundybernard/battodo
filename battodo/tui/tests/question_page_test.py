from unittest import TestCase

from ..question_page import Closing, Entry, LastSubtaskError, QuestionPage
from .pinned_labels import pin_labels


class QuestionPageTests(TestCase):
    """Unit tests for battodo.tui.question_page.QuestionPage."""

    def setUp(t) -> None:
        pin_labels(t)
        closing = Closing('a\tlist', 'ab\x1b', 'A \ntask', scratch=False)
        t.page = QuestionPage(closing, 'agent')

    def test_heading(t) -> None:
        for scratch, expected in (
            (False, 'Complete this task?'),
            (True, 'Scratch this task? It then closes without a completion.'),
        ):
            with t.subTest(scratch=scratch):
                closing = Closing('a-list', 'ab12cd', 'A task', scratch)
                t.page._closing = closing
                ret = t.page.heading
                t.assertEqual(ret, expected)

        last = (
            'This is the last open subtask. Tick it and complete the parent '
            'task?'
        )
        also = 'Tick this subtask and complete the parent task?'
        one = f'{also} 1 open subtask below a ticked one is removed too.'
        two = f'{also} 2 open subtasks below ticked ones are removed too.'
        again = 'The parent task opens again with its next due date, and its'
        for others, repeats, count, expected in (
            (0, False, 3, last),
            (0, True, 1, f'{last} {again} 1 subtask is removed.'),
            (0, True, 2, f'{last} {again} 2 subtasks are removed.'),
            (1, False, 3, one),
            (2, True, 4, f'{two} {again} 4 subtasks are removed.'),
        ):
            with t.subTest(others=others, repeats=repeats, count=count):
                t.page._closing = a_last_closing(
                    'A task', repeats=repeats, count=count, others=others
                )
                ret = t.page.heading
                t.assertEqual(ret, expected)

        with t.subTest('a question that comes back'):
            t.page._closing = a_last_closing('A task', again=True)

            ret = t.page.heading

            changed = 'The task changed: read this question again.'
            t.assertEqual(ret, f'{changed}\n{last}')

    def test_entries(t) -> None:
        label = 'The name is a label that the writing program supplied.'
        worth = 'It does not prove who wrote the record.'
        for due, subtasks, shown in (
            (None, 0, ('-', '0 open')),
            ('2026-08-\x1b05', 2, ('2026-08-\ufffd05', '2 open')),
        ):
            with t.subTest(due=due):
                t.page._closing = Closing(
                    'a\tlist', 'ab\x1b', 'A \ntask', False, due, subtasks
                )

                ret = t.page.entries

                t.assertEqual(
                    ret,
                    (
                        Entry('List         ', 'a\ufffdlist'),
                        Entry('ID           ', 'ab\ufffd'),
                        Entry('Title        ', 'A \ufffdtask'),
                        Entry('Due          ', shown[0]),
                        Entry('Subtasks     ', shown[1]),
                        Entry('Recorded as  ', 'agent'),
                        Entry('             ', label),
                        Entry('             ', worth),
                    ),
                )

        for title, task_id, shown in (
            ('A \x1btask', 'ab\x1b', ('A \ufffdtask', 'ab\ufffd')),
            (None, None, ('-', '-')),
        ):
            with t.subTest('a last subtask', title=title):
                t.page._closing = a_last_closing(title, task_id=task_id)

                ret = t.page.entries

                t.assertEqual(
                    ret[:3],
                    (
                        Entry('Parent       ', shown[0]),
                        Entry('Parent ID    ', shown[1]),
                        Entry('List         ', 'a-list'),
                    ),
                )


def a_last_closing(
    title: str | None,
    *,
    task_id: str | None = 'ab12cd',
    repeats: bool = False,
    count: int = 1,
    others: int = 0,
    again: bool = False,
) -> Closing:
    """The close of a last subtask, with these facts of its parent task."""
    last = LastSubtaskError(
        title, task_id, repeats=repeats, subtask_count=count
    )
    return Closing(
        'a-list',
        'st01ab',
        'A step',
        scratch=False,
        others=others,
        last=last,
        again=again,
    )
