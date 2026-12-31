"""Unit tests for a key on a line and in a field, in battodo.tui.key_path."""

from functools import partial
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, call, create_autospec

from ..key_path import LineKey, Role
from .key_paths import a_row, key_path, pin_tables
from .typed_events import Pasted, TypedKey

LETTER, PASTE = TypedKey('a', 'a'), Pasted('text')
SAVE, ENTER = TypedKey('save', '\x13'), TypedKey('end_line', '\r')


class KeyPathLineTests(TestCase):
    """Unit tests for battodo.tui.key_path.KeyPath, behind its checks."""

    def setUp(t) -> None:
        pin_tables(t)
        t.row = a_row()
        t.path = key_path()

    def test_note_stray(t) -> None:
        # Only a form that can close a task asks again.
        for closes, calls in ((True, [call(7.0)]), (False, [])):
            with t.subTest(closes=closes):
                t.path._keys.reset_mock()
                t.path._view.page.closes = closes

                t.path.note_stray(7.0)

                t.assertEqual(t.path._keys.note_stray.mock_calls, calls)

    def test_keep_stray(t) -> None:
        for label, event, calls in (
            ('a letter', LETTER, [call(8.0)]),
            ('a paste', PASTE, [call(8.0)]),
            ('a control key', SAVE, []),
        ):
            with t.subTest(label):
                t.path._keys.reset_mock()

                t.path.keep_stray(event)

                t.assertEqual(t.path._keys.note_stray.mock_calls, calls)

    def test__settle(t) -> None:
        for is_paste, count in ((True, 1), (False, 0)):
            with t.subTest(is_paste=is_paste):
                path = key_path()
                path._key_wait.settle.return_value = is_paste

                path._settle(t.row, Role.BREAK)

                path._key_wait.settle.assert_called_once_with(Role.BREAK)
                t.assertEqual(path._view.drop_question.call_count, count)
                waits = [call(t.row)] * count
                t.assertEqual(path._line_break.wait.mock_calls, waits)

    def test__act(t) -> None:
        modes = ('_navigate', '_edit', '_type_behind')
        for name in modes:
            setattr(t.path, name, create_autospec(getattr(t.path, name)))
        on_line = call(LETTER, Role.PASS)
        in_field = call(t.row, LETTER, Role.PASS)
        for label, edited, is_edited, goes_on, taken, expected in (
            ('a line', None, False, True, ([on_line], [], []), True),
            ('a used key', None, False, False, ([on_line], [], []), False),
            ('a field', t.row, True, True, ([], [in_field], []), True),
            ('its used key', t.row, True, False, ([], [in_field], []), False),
            ('behind', a_row(), False, True, ([], [], [on_line]), False),
        ):
            with t.subTest(label):
                for name in modes:
                    getattr(t.path, name).reset_mock()
                    getattr(t.path, name).return_value = goes_on
                t.path._rows.edited, t.row.is_edited = edited, is_edited

                ret = t.path._act(t.row, LETTER, Role.PASS)

                t.assertIs(ret, expected)
                calls = [getattr(t.path, name).mock_calls for name in modes]
                t.assertEqual(calls, list(taken))

    def test__navigate(t) -> None:
        down, up = TypedKey('down'), TypedKey('pageup')
        moves = TypedKey('down', 'j')
        opens = TypedKey('help', '?')
        for label, event, role, runs, said, is_stray, expected in (
            ('a move', down, Role.PASS, ['next_field'], '', False, False),
            ('its letter', moves, Role.PASS, ['next_field'], '', False, False),
            ('a save', SAVE, Role.SEND, ['send'], '', False, False),
            ('the help', opens, Role.PASS, ['help'], '', True, False),
            (
                'a letter',
                LETTER,
                Role.PASS,
                [],
                'said:edit_first',
                True,
                False,
            ),
            ('a key that scrolls', up, Role.PASS, [], '', False, True),
        ):
            with t.subTest(label):
                path = key_path()
                order = Mock(spec=['start', 'drop', 'say', 'stray', 'run'])
                order.attach_mock(path._keys.start_command, 'start')
                order.attach_mock(path._line_break.drop, 'drop')
                order.attach_mock(path._line.say, 'say')
                order.attach_mock(path._keys.note_stray, 'stray')
                order.attach_mock(path._view.run, 'run')

                ret = path._navigate(event, role)

                t.assertIs(ret, expected)
                # An action can open the command line, or say a line.
                steps = [call.start(8.0), call.drop(), call.say(said)]
                steps += [call.stray(8.0)] if is_stray else []
                steps += [call.run(action) for action in runs]
                t.assertEqual(order.mock_calls, steps)

    def test__line_key(t) -> None:
        for event, has_choice, expected in (
            (LETTER, True, LineKey('a', Role.PASS, True, False, True)),
            (SAVE, False, LineKey('save', Role.PASS, False, False, False)),
            (PASTE, False, LineKey('paste', Role.PASS, True, True, False)),
        ):
            with t.subTest(expected.name):
                t.path._rows.has_choice = has_choice

                ret = t.path._line_key(event, Role.PASS)

                t.assertEqual(ret, expected)

    def test__line_hint(t) -> None:
        # The line of an undo stays behind a letter that does nothing.
        first, cut = 'said:edit_first', 'said:command_cut'
        for label, event, role, is_cut, expected in (
            ('a letter', LETTER, Role.PASS, False, 'undone'),
            ('a key that stops a command', LETTER, Role.PASS, True, cut),
            (
                'a save in a paste',
                SAVE,
                Role.BREAK,
                False,
                'again:said:{save}',
            ),
            ('an Enter in a paste', ENTER, Role.BREAK, False, 'undone'),
            ('a paste', PASTE, Role.PASS, False, 'said:paste_refused'),
            ('a save', SAVE, Role.SEND, False, ''),
        ):
            with t.subTest(label):
                t.path._line.line = t.path._rows.step_line = 'undone'
                t.path._key_wait.is_cut = is_cut
                key = t.path._line_key(event, role)

                ret = t.path._line_hint(key)

                t.assertEqual(ret, expected)

        t.path._key_wait.is_cut = False
        with t.subTest('another line shows'):
            t.path._line.line = 'a line'

            ret = t.path._line_hint(t.path._line_key(LETTER, Role.PASS))

            t.assertEqual(ret, first)

        with t.subTest('a key that edits, on a line with a choice'):
            t.path._line.line = 'undone'
            t.path._rows.has_choice = True

            ret = t.path._line_hint(t.path._line_key(LETTER, Role.START))

            t.assertEqual(ret, 'said:choose')

        with t.subTest('a save in a paste, behind a write'):
            t.path._view.page = next_page()
            key = LineKey('save', Role.BREAK, False, False, False)

            ret = t.path._line_hint(key)

            t.assertEqual(ret, 'next:said:{save}')

    def test__shown_line(t) -> None:
        t.path._rows.step_line = 'undone'
        for line, expected in (
            ('undone', 'undone'),
            ('said:command_cut', 'said:command_cut'),
            ('a line', ''),
        ):
            with t.subTest(line):
                t.path._line.line = line

                ret = t.path._shown_line

                t.assertEqual(ret, expected)

    def test__edit(t) -> None:
        ends = TypedKey('end_edit', '\x1b')
        again, saves = 'said:end_again', 'again:said:{save}'
        for label, event, role, hint, runs, puts, expected in (
            ('a letter', LETTER, Role.PASS, '', [], [], True),
            ('a paste', PASTE, Role.PASS, '', [], ['text'], True),
            ('a key that rests', ends, Role.PASS, '', ['end_edit'], [], False),
            ('a save', SAVE, Role.SEND, '', ['send'], [], False),
            ('an end', ENTER, Role.END, '', ['end_after_wait'], [], False),
            ('a new line', ENTER, Role.LINE, '', [], ['\n'], False),
            ('a line break', ENTER, Role.BREAK, again, [], [], False),
            ('a save in a paste', SAVE, Role.BREAK, saves, [], [], False),
        ):
            with t.subTest(label):
                path, row = key_path(), a_row()
                # `meet` reads the mark, so the mark comes first.
                marks: list[bool] = []
                path._line_break.meet.side_effect = partial(
                    note_mark, path._line_break, marks
                )
                order = Mock(spec=['say', 'run'])
                order.attach_mock(path._line.say, 'say')
                order.attach_mock(path._view.run, 'run')

                ret = path._edit(row, event, role)

                name = getattr(event, 'key', 'paste')
                t.assertIs(ret, expected)
                t.assertEqual(marks, [event is not SAVE])
                path._line_break.meet.assert_called_once_with(
                    row, name, role, is_text=event in (LETTER, PASTE)
                )
                actions = [call.run(action) for action in runs]
                t.assertEqual(order.mock_calls, [call.say(hint), *actions])
                t.assertEqual(row.put.mock_calls, [call(put) for put in puts])

    def test__edit_hint(t) -> None:
        for name, role, expected in (
            ('a', Role.PASS, ''),
            ('save', Role.BREAK, 'again:said:{save}'),
            ('end_line', Role.BREAK, 'said:end_again'),
        ):
            with t.subTest(name):
                ret = t.path._edit_hint(name, role)
                t.assertEqual(ret, expected)

        with t.subTest('save, behind a write'):
            t.path._view.page = next_page()

            ret = t.path._edit_hint('save', Role.BREAK)

            t.assertEqual(ret, 'next:said:{save}')

    def test__type_behind(t) -> None:
        # A letter with no text shows that the field gets nothing else.
        empty = TypedKey('a', '')
        for label, event, takes, goes_on, edits, puts, refusals in (
            ('a letter', LETTER, True, True, 1, [call('a')], 0),
            ('a letter without a text', empty, True, True, 1, [call('')], 0),
            ('a line break', LETTER, True, False, 1, [], 0),
            ('a control key', SAVE, True, True, 0, [], 1),
            ('a paste', PASTE, True, True, 0, [], 1),
            ('a field that a click opened', LETTER, False, True, 0, [], 0),
        ):
            with t.subTest(label):
                path, row = key_path(), a_row()
                path._rows.edited, row.takes_letters = row, takes
                path._edit = create_autospec(path._edit)
                path._edit.return_value = goes_on

                path._type_behind(event, Role.PASS)

                calls = [call(row, event, Role.PASS)] * edits
                t.assertEqual(path._edit.mock_calls, calls)
                t.assertEqual(row.put.mock_calls, puts)
                t.assertEqual(row.refuse_letters.call_count, refusals)

        with t.subTest('the edit is over'):
            path = key_path()
            path._edit = create_autospec(path._edit)

            path._type_behind(LETTER, Role.PASS)

            path._edit.assert_not_called()


def next_page() -> Mock:
    """The page of a form after a write: the form has another one before."""
    page = Mock(spec=['save_again'])
    page.save_again.side_effect = 'next:{}'.format
    return page


def note_mark(line_break: Any, marks: list[bool], *_: Any, **__: Any) -> None:
    """Add to `marks` whether a line break is possible at this call."""
    marks.append(line_break.is_possible)
