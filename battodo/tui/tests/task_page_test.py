from datetime import date
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch

from ..task_page import (
    Answer,
    Block,
    Closing,
    Entry,
    LastSubtaskError,
    Note,
    OutlineLine,
    QuestionPage,
    Reopening,
    TaskKey,
    TaskPage,
    cursor_position,
)
from .pinned_labels import pin_labels

SRC = 'battodo.tui.task_page'

BARE = {
    'title': 'A task',
    'done': False,
    'loe': None,
    'due': None,
    'repeat': None,
    'tags': [],
    'added': None,
    'task_id': None,
    'description': None,
    'children': [],
    'open_subtasks': [],
}
STEP = Closing('a-list', 'st01ab', 'A step', scratch=False)
EDIT = Mock(spec=['refusal'], refusal='why')


class TaskPageTests(TestCase):
    """Unit tests for battodo.tui.task_page.TaskPage."""

    def setUp(t) -> None:
        pin_labels(t)
        t.task = a_task(title='A \x1btask')
        t.row = Mock(
            spec=['task', 'rank', 'priority', 'due_below'],
            task=t.task,
            rank=6.0,
            priority=3.0,
            due_below=False,
        )
        t.category = Mock(spec=['name', 'rows'], rows=[t.row])
        t.category.name = 'a\tlist'
        selection = Mock(spec=['every_category'], every_category=[t.category])
        t.key = TaskKey('a\tlist', None, 'A \x1btask', 0)
        t.view: Answer[Any] = Answer(selection, ('of the journal', 'of\na'))
        t.page = TaskPage(t.view, t.key, Answer(()))

    def test_banner(t) -> None:
        warned = 'of the journal\nof\ufffda'
        gone = 'this task is not open in the list any more'
        with t.subTest('each warning once'):
            t.page._notes = Answer((), ('of the journal',))
            ret = t.page.banner
            t.assertEqual(ret, warned)

        with t.subTest('refused notes'):
            t.page._notes = Answer(None, (), 'no\nnotes')
            ret = t.page.banner
            t.assertEqual(ret, f'no\ufffdnotes\n{warned}')

        t.page._notes = Answer(())
        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.banner
            t.assertEqual(ret, f'{gone}\n{warned}')

        with t.subTest('no such list'):
            t.category.name = 'other'
            ret = t.page.banner
            t.assertEqual(ret, f'{gone}\n{warned}')

        with t.subTest('a refusal'):
            t.page._view = Answer(None, (), 'why')
            ret = t.page.banner
            t.assertEqual(ret, 'why')

    def test_heading(t) -> None:
        with t.subTest('the title'):
            ret = t.page.heading
            t.assertEqual(ret, 'A \ufffdtask')

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.heading
            t.assertEqual(ret, '')

    def test__row(t) -> None:
        second = Mock(spec=['task'], task=a_task(title='A \x1btask'))
        t.category.rows = [t.row, second]
        for place, expected in ((0, t.row), (1, second), (2, None)):
            with t.subTest(place):
                t.page._key = TaskKey('a\tlist', None, 'A \x1btask', place)
                ret = t.page._row
                t.assertIs(ret, expected)

    def test_blocks(t) -> None:
        bare = (
            'Fields',
            (
                Entry('List      ', 'a\ufffdlist'),
                Entry('ID        ', '-'),
                Entry('Rank      ', '6.0'),
                Entry('Priority  ', '3.0'),
            ),
        )
        with t.subTest('a bare task'):
            ret = titled(t.page.blocks)
            t.assertEqual(ret, [bare])

        with t.subTest('a description'):
            t.task.description = 'One\tline\nAnother \x1bline'

            ret = titled(t.page.blocks)

            description = (
                Entry('  ', 'One\tline'),
                Entry('  ', 'Another \ufffdline'),
            )
            t.assertEqual(ret, [bare, ('Description', description)])

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = titled(t.page.blocks)
            t.assertEqual(ret, [])

    @patch(f'{SRC}.Edit', autospec=True)
    def test_outline(t, Edit: MagicMock) -> None:
        edit = Edit.of_task.return_value
        with t.subTest('a task without a subtask'):
            ret = t.page.outline
            t.assertEqual(ret, ())

        with t.subTest('subtasks on two levels'):
            part = a_task(title='A part', loe=2, tags=['a', 'b'])
            step = a_task(
                title='A \nstep',
                task_id='st01\x1b',
                done=True,
                children=[part],
                open_subtasks=[part],
            )
            another = a_task(title='Another', due='2026-08-05', repeat='7d')
            t.task.children = [step, another]

            ret = t.page.outline

            above = ('A \x1btask',)
            t.assertEqual(
                ret,
                (
                    OutlineLine(
                        'st01\x1b',
                        'A \ufffdstep',
                        0,
                        False,
                        a_closing('A \nstep', 'st01\x1b', above, subtasks=1),
                        edit,
                        Reopening('a\tlist', 'st01\x1b', 'A \nstep'),
                    ),
                    OutlineLine(
                        None,
                        'A part [LOE:2] [TAGS:a,b]',
                        1,
                        True,
                        a_closing('A part', '', ('A \nstep', *above)),
                        edit,
                        None,
                    ),
                    OutlineLine(
                        None,
                        'Another [DUE:2026-08-05] [REPEAT:7d]',
                        0,
                        True,
                        a_closing('Another', '', above, due='2026-08-05'),
                        edit,
                        None,
                    ),
                ),
            )
            t.assertEqual(
                Edit.of_task.call_args_list,
                [
                    call('a\tlist', task, is_subtask=True)
                    for task in (step, part, another)
                ],
            )
            # The comparison of two closes leaves these titles out.
            titles = [line.closing.above for line in ret]
            t.assertEqual(titles, [above, ('A \nstep', *above), above])

        with t.subTest('a ticked subtask below a ticked one'):
            part.done = True

            _, line, _ = t.page.outline

            t.assertEqual(
                line.reopening,
                Reopening('a\tlist', '', 'A part', ('A \nstep',)),
            )

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.outline
            t.assertEqual(ret, ())

    @patch(f'{SRC}.Addition', autospec=True)
    def test_addition(t, Addition: MagicMock) -> None:
        below = Addition.return_value.below
        with t.subTest('an open task'):
            ret = t.page.addition

            t.assertIs(ret, below.return_value)
            Addition.assert_called_once_with('a\tlist')
            below.assert_called_once_with('a\tlist', t.task)

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.addition
            t.assertIsNone(ret)

    @patch(f'{SRC}.Edit', autospec=True)
    def test_edit(t, Edit: MagicMock) -> None:
        with t.subTest('an open task'):
            ret = t.page.edit
            t.assertIs(ret, Edit.of_task.return_value)
            Edit.of_task.assert_called_once_with('a\tlist', t.task)

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.edit
            t.assertIsNone(ret)

    @patch(f'{SRC}.Annotation', autospec=True)
    def test_annotation(t, Annotation: MagicMock) -> None:
        with t.subTest('an open task'):
            ret = t.page.annotation
            t.assertIs(ret, Annotation.of_task.return_value)
            Annotation.of_task.assert_called_once_with('a\tlist', t.task)

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.annotation
            t.assertIsNone(ret)

    def test_notes(t) -> None:
        with t.subTest('the lines of each note'):
            t.page._notes = Answer(
                (
                    Note(date(2026, 8, 9), 'A later\n\x1bnote'),
                    Note(date(2026, 8, 7), 'A note'),
                )
            )

            ret = t.page.notes

            t.assertEqual(
                ret,
                (
                    Entry('2026-08-09  ', 'A later'),
                    Entry('            ', '\ufffdnote'),
                    Entry('2026-08-07  ', 'A note'),
                ),
            )

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.notes
            t.assertEqual(ret, ())

        with t.subTest('refused notes'):
            t.category.rows = [t.row]
            t.page._notes = Answer(None, (), 'why')
            ret = t.page.notes
            t.assertEqual(ret, ())

    def test_fields(t) -> None:
        t.row.task = a_task(
            loe=8,
            due='2026-08-20',
            repeat='7\nd',
            tags=['yard', 'a\x1btag'],
            added='2026-07-06',
            task_id='ab12cd',
            earliest_due='2026-08-12',
        )
        t.row.due_below = True
        t.page._key = TaskKey('a\tlist', 'ab12cd', None, 0)

        ((_, ret),) = titled(t.page.blocks)

        t.assertEqual(
            ret,
            (
                Entry('List         ', 'a\ufffdlist'),
                Entry('ID           ', 'ab12cd'),
                Entry('Rank         ', '6.0'),
                Entry('Priority     ', '3.0'),
                Entry('Effort       ', '8'),
                Entry('Due          ', '2026-08-20'),
                Entry('Subtask due  ', '2026-08-12'),
                Entry('Repeat       ', '7\ufffdd'),
                Entry('Tags         ', 'yard, a\ufffdtag'),
                Entry('Added        ', '2026-07-06'),
            ),
        )

    def test_closing(t) -> None:
        for label, task_id, expected in (
            ('a task with an id', 'ab12cd', 'ab12cd'),
            ('a task without an id', None, ''),
        ):
            with t.subTest(label):
                t.task.task_id = task_id
                t.task.due = '2026-08-\x1b05'
                t.task.added = '2026-08-01'
                t.task.open_subtasks = ['a step', 'another step']
                title = None if task_id else 'A \x1btask'
                t.page._key = TaskKey('a\tlist', task_id, title, 0)

                ret = t.page.closing(scratch=True)

                t.assertEqual(
                    ret,
                    Closing(
                        'a\tlist',
                        expected,
                        'A \x1btask',
                        scratch=True,
                        due='2026-08-\x1b05',
                        subtasks=2,
                        added='2026-08-01',
                    ),
                )

        with t.subTest('a closed task'):
            t.category.rows = []
            ret = t.page.closing(scratch=True)
            t.assertIsNone(ret)


class OutlineLineTests(TestCase):
    """Unit tests for battodo.tui.task_page.OutlineLine."""

    def test_entry(t) -> None:
        for depth, is_open, mark in (
            (0, True, '[ ] '),
            (0, False, '[x] '),
            (2, True, '    [ ] '),
        ):
            with t.subTest(mark):
                line = OutlineLine(
                    None, 'A step', depth, is_open, STEP, EDIT, None
                )
                ret = line.entry
                t.assertEqual(ret, Entry(mark, 'A step'))

    def test_refusal(t) -> None:
        for label, subtasks, expected in (
            ('no open subtask', 0, ''),
            (
                'one open subtask',
                1,
                "'A step' has 1 open subtask: tick it first",
            ),
            (
                'two open subtasks',
                2,
                "'A step' has 2 open subtasks: tick them first",
            ),
        ):
            with t.subTest(label):
                closing = Closing(
                    'a-list', '', 'A step', False, subtasks=subtasks
                )
                line = OutlineLine(
                    None, 'A step', 0, True, closing, EDIT, None
                )

                ret = line.refusal

                t.assertEqual(ret, expected)

    def test_edit_refusal(t) -> None:
        ticked = "'A step' is ticked already: this page does not edit it"
        for label, is_open, expected in (
            ('an open line', True, 'why'),
            ('a ticked line', False, ticked),
        ):
            with t.subTest(label):
                line = OutlineLine(
                    None, 'A step', 0, is_open, STEP, EDIT, None
                )
                ret = line.edit_refusal
                t.assertEqual(ret, expected)

    @patch(f'{SRC}.Annotation', autospec=True)
    def test_note_refusal(t, Annotation: MagicMock) -> None:
        Annotation.return_value.refusal = 'why'
        ticked = "'A step' is ticked already: this page adds no note to it"
        for label, is_open, expected in (
            ('an open line', True, 'why'),
            ('a ticked line', False, ticked),
        ):
            with t.subTest(label):
                line = OutlineLine(
                    None, 'A step', 0, is_open, STEP, EDIT, None
                )
                ret = line.note_refusal
                t.assertEqual(ret, expected)

    @patch(f'{SRC}.Annotation', autospec=True)
    def test_annotation(t, Annotation: MagicMock) -> None:
        line = OutlineLine(None, 'A step', 0, True, STEP, EDIT, None)

        ret = line.annotation

        t.assertIs(ret, Annotation.return_value)
        Annotation.assert_called_once_with(
            'a-list', 'st01ab', 'A step', is_subtask=True
        )


class CursorPositionTests(TestCase):
    """Unit tests for battodo.tui.task_page.cursor_position."""

    def test_start(t) -> None:
        for states, expected in (((False, True, True), 1), ((False,) * 2, 0)):
            with t.subTest(states):
                lines = [
                    OutlineLine(
                        'st01ab', 'A step', 0, is_open, STEP, EDIT, None
                    )
                    for is_open in states
                ]

                ret = cursor_position(lines, (), 5)

                t.assertEqual(ret, expected)

    def test_new_read(t) -> None:
        for label, before, position, ids, expected in (
            ('the line moved', 'abc', 1, 'cab', 2),
            ('the first line stays', 'abc', 0, 'abc', 0),
            ('the next line is left', 'abcd', 1, 'xacd', 2),
            ('a later line is left', 'abcd', 1, 'xad', 2),
            ('only lines before are left', 'abcd', 2, 'xab', 2),
            ('no line is left', 'abcd', 2, 'xyzw', 2),
            ('no line is left in a shorter outline', 'abcd', 2, 'x', 0),
            ('a line without an id', 'a-c', 1, 'xa-c', 1),
            ('a line without an id after the last one', '---', 2, '--', 1),
            ('the next line has no id', 'a-c', 0, '-c', 0),
            ('an empty outline', 'ab', 1, '', -1),
        ):
            with t.subTest(label):
                ret = cursor_position(outline(ids), outline(before), position)
                t.assertEqual(ret, expected)


class QuestionPageTests(TestCase):
    """Unit tests for battodo.tui.task_page.QuestionPage."""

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


def titled(blocks: list[Block]) -> list[tuple[str, tuple[Entry, ...]]]:
    """The title and the entries of each block."""
    return [(block.title, block.entries) for block in blocks]


def outline(ids: str) -> list[OutlineLine]:
    """An open line for each letter of `ids`. A `-` stands for no id."""
    return [
        OutlineLine(
            None if name == '-' else name, 'A step', 0, True, STEP, EDIT, None
        )
        for name in ids
    ]


def a_closing(
    title: str, task_id: str, above: tuple[str, ...], **values: Any
) -> Closing:
    """The close of a subtask in the list of `TaskPageTests`."""
    return Closing('a\tlist', task_id, title, False, above=above, **values)


def a_task(**values: Any) -> Mock:
    """An open task with no field, but for `values`."""
    task = BARE | values
    return Mock(spec=list(task), **task)
