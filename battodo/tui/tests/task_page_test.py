from datetime import date
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch

from ..task_page import (
    Answer,
    Block,
    Closing,
    Entry,
    Note,
    OutlineLine,
    Reopening,
    TaskKey,
    TaskPage,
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


def titled(blocks: list[Block]) -> list[tuple[str, tuple[Entry, ...]]]:
    """The title and the entries of each block."""
    return [(block.title, block.entries) for block in blocks]


def a_closing(
    title: str, task_id: str, above: tuple[str, ...], **values: Any
) -> Closing:
    """The close of a subtask in the list of `TaskPageTests`."""
    return Closing('a\tlist', task_id, title, False, above=above, **values)


def a_task(**values: Any) -> Mock:
    """An open task with no field, but for `values`."""
    task = BARE | values
    return Mock(spec=list(task), **task)
