from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from ..task_page import Closing, Entry, OutlineLine, cursor_position

SRC = 'battodo.tui.task_page'

STEP = Closing('a-list', 'st01ab', 'A step', scratch=False)
EDIT = Mock(spec=['refusal'], refusal='why')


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

    def test_description(t) -> None:
        for label, stored, expected in (
            ('no description', '', ''),
            ('two lines', 'One\nAnother \x1bline', 'One\nAnother \ufffdline'),
        ):
            with t.subTest(label):
                edit = Mock(spec=['description'], description=stored)
                line = OutlineLine(None, 'A step', 0, True, STEP, edit, None)

                ret = line.description

                t.assertEqual(ret, expected)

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


def outline(ids: str) -> list[OutlineLine]:
    """An open line for each letter of `ids`. A `-` stands for no id."""
    return [
        OutlineLine(
            None if name == '-' else name, 'A step', 0, True, STEP, EDIT, None
        )
        for name in ids
    ]
