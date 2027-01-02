"""Unit tests for the checks of a key in battodo.tui.key_path."""

from functools import partial
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, call, create_autospec, patch, sentinel

from .. import key_table
from ..form_mode import FormMode
from ..form_page import LeaveLines
from ..key_path import KeyPath, Role
from ..labels import HEADINGS
from .key_paths import a_row, key_path, pin_tables
from .typed_events import Pasted, TypedKey

LETTER, PASTE = TypedKey('a', 'a'), Pasted('text')
QUIT, SAVE = TypedKey('quit', '\x03'), TypedKey('save', '\x13')
LEAVE, ENTER = TypedKey('leave', '\x1b'), TypedKey('end_line', '\r')
# The steps behind the checks of `KeyPath.take`.
STEPS = (
    'lose',
    'keep_stray',
    'note_stray',
    '_type_command',
    '_drop_command',
    '_take_in_help',
    '_quit_or_ask',
    '_settle',
)


def checking_path(role: Role = Role.PASS) -> Any:
    """A path with a mock for each step, and whose next key has this role."""
    path = key_path()
    path._keys.role.return_value = role
    for name in STEPS:
        setattr(path, name, create_autospec(getattr(path, name)))
    path._mode.take.return_value = True
    return path


def stepped(path: Any) -> list[str]:
    """The name of each step that a key took, but for `_settle`."""
    steps = {name: getattr(path, name) for name in STEPS}
    steps['_mode.take'] = path._mode.take
    return [
        name
        for name, step in steps.items()
            if name != '_settle' and step.mock_calls
    ]  # fmt: skip


class TakeTests(TestCase):
    """Unit tests for battodo.tui.key_path.KeyPath.take."""

    def setUp(t) -> None:
        pin_tables(t)
        t.row = a_row()

    def test_take(t) -> None:
        event: Any
        for label, event, calls in (
            ('a key', LETTER, [call(LETTER)]),
            ('a paste', PASTE, []),
        ):
            with t.subTest('the note', key=label):
                path = checking_path()

                path.take(t.row, event)

                t.assertEqual(path._note.mock_calls, calls)

        for label, event, is_active, is_fresh, ends in (
            ('another screen is active', LETTER, False, True, []),
            ('a letter before the form shows', LETTER, True, False, []),
            ('a quit behind a closed form', QUIT, False, True, [call()]),
            ('a quit before the form shows', QUIT, True, False, []),
        ):
            with t.subTest('an unseen key', key=label):
                path = checking_path()
                path._view.is_active = is_active
                path._view.is_fresh.return_value = is_fresh
                path._prompt.is_open = True

                ret = path.take(t.row, event)

                t.assertIs(ret, False)
                path._note.assert_called_once_with(event)
                path.lose.assert_called_once_with(event)
                t.assertEqual(stepped(path), ['lose'])
                path._lost.note_unseen.assert_called_once_with(8.0)
                t.assertEqual(path._view.quit.mock_calls, ends)
                path._keys.role.assert_not_called()

        with t.subTest('the view gets the event'):
            path = checking_path()

            path.take(t.row, LETTER)

            t.assertEqual(path._view.is_fresh.mock_calls, [call(LETTER)] * 2)

        # The command line stands over the help, so it takes the key first.
        for is_open in (True, False):
            with t.subTest('a key of the command', help=is_open):
                path = checking_path()
                path._prompt.is_open, path._help.is_open = True, is_open

                ret = path.take(t.row, LETTER)

                t.assertIs(ret, False)
                path._type_command.assert_called_once_with(LETTER)
                t.assertEqual(stepped(path), ['_type_command'])

        for label, event in (('a save', SAVE), ('a quit', QUIT)):
            with t.subTest('an open command line', key=label):
                path = checking_path()
                path._prompt.is_open = True
                order = Mock(spec=['drop', 'role'])
                order.attach_mock(path._drop_command, 'drop')
                order.attach_mock(path._keys.role, 'role')

                path.take(t.row, event)

                path._type_command.assert_not_called()
                # The role of a save reads the mark of the closed line.
                steps = [name for name, _, _ in order.mock_calls]
                t.assertEqual(steps, ['drop', 'role'])

        with t.subTest('an open help'):
            path = checking_path()
            path._help.is_open = True

            ret = path.take(t.row, LETTER)

            t.assertIs(ret, False)
            path._take_in_help.assert_called_once_with(t.row, LETTER)
            t.assertEqual(stepped(path), ['_take_in_help'])
            path._keys.role.assert_not_called()

        for label, event, calls in (
            ('a key that quits', QUIT, [call('quit', t.row)]),
            ('a letter', LETTER, []),
        ):
            with t.subTest('a copy', key=label):
                path = checking_path()

                path.take(t.row, event)

                t.assertEqual(path._view.copies.mock_calls, calls)

        for label, event, edits, lines, copied, asks, once in (
            ('a letter on a line', LETTER, False, False, False, True, False),
            ('a letter in a field', LETTER, True, True, False, True, False),
            ('a first quit', QUIT, False, False, False, False, False),
            ('a second quit', QUIT, False, False, False, True, True),
            ('a second copy', QUIT, False, False, True, True, False),
        ):
            with t.subTest('the role', key=label):
                path = checking_path()
                path._mode.is_edit, t.row.has_lines = edits, lines
                path._view.copies.return_value = copied
                path._question.asks.side_effect = {'quit': asks}.__getitem__

                path.take(t.row, event)

                path._keys.role.assert_called_once_with(
                    event.key,
                    8.0,
                    edits=edits,
                    lines=lines,
                    once=once,
                )

        # A key that is no answer takes the question back.
        for label, event, edits, copied, calls in (
            ('a letter', LETTER, False, False, [call()]),
            ('a paste', PASTE, False, False, [call()]),
            ('a quit', QUIT, False, False, []),
            ('a key that copies', QUIT, False, True, [call()]),
            ('a leave', LEAVE, False, False, []),
            ('the same key in a field', LEAVE, True, False, [call()]),
        ):
            with t.subTest('the question', key=label):
                path = checking_path()
                path._mode.is_edit = edits
                path._view.copies.return_value = copied

                path.take(t.row, event)

                t.assertEqual(path._question.take_back.mock_calls, calls)

        for is_cut in (True, False):
            with t.subTest('the cut of a command', is_cut=is_cut):
                path = checking_path(Role.START)
                path._key_wait.is_cut = is_cut

                path.take(t.row, LETTER)

                path._settle.assert_called_once_with(t.row, Role.START)
                calls = [call(8.0)] if is_cut else []
                t.assertEqual(path.note_stray.mock_calls, calls)

        # The key that waited changes what the checks behind it read.
        for label, event, owner, changes, count, steps in (
            ('a write', LETTER, '_session', {'writes': True}, 0, ['lose']),
            ('a close', LETTER, '_view', {'is_active': False}, 0, []),
            ('a close, a quit', QUIT, '_view', {'is_active': False}, 1, []),
            (
                'a cut',
                LETTER,
                '_key_wait',
                {'is_cut': True},
                0,
                ['note_stray', '_mode.take'],
            ),
            (
                'a missed key',
                LETTER,
                '_keys',
                {'follows_missed.return_value': True},
                0,
                ['keep_stray'],
            ),
        ):
            with t.subTest('the key before starts', step=label):
                path = checking_path()
                path._settle.side_effect = partial(
                    change, path, owner, changes
                )

                path.take(t.row, event)

                t.assertEqual(stepped(path), steps)
                t.assertEqual(path._view.quit.call_count, count)

        with t.subTest('the key before starts an edit of the same row'):
            path = checking_path()
            path._settle.side_effect = partial(
                change, path, '_mode', {'is_edit': True}
            )
            path._mode.take.side_effect = lambda *args: path._mode.is_edit

            ret = path.take(t.row, LETTER)

            t.assertIs(ret, True)

        with t.subTest('the key before gives the focus to a left line'):
            path = checking_path(Role.START)
            path._rows.is_left.return_value = True
            path._settle.side_effect = partial(
                change, path, '_rows', {'is_left.return_value': False}
            )

            path.take(t.row, LETTER)

            t.assertEqual(stepped(path), ['_mode.take'])

        with t.subTest('the key before opens another page'):
            path = checking_path()
            path._view.is_fresh.side_effect = [True, False]

            ret = path.take(t.row, LETTER)

            t.assertEqual((ret, stepped(path)), (False, []))

        for label, event, role, copied, counts, expected in (
            ('a letter', LETTER, Role.PASS, False, True, False),
            ('a quit', QUIT, Role.PASS, False, True, True),
            ('a repeat', LETTER, Role.DROP, False, False, False),
            ('a key that copies', QUIT, Role.PASS, True, False, False),
        ):
            with t.subTest('during a write', key=label):
                path = checking_path(role)
                path._session.writes = True
                path._view.copies.return_value = copied

                ret = path.take(t.row, event)

                t.assertIs(ret, expected)
                path.lose.assert_called_once_with(event)
                t.assertEqual(stepped(path), ['lose'])
                path._lost.note_written.assert_called_once_with(
                    8.0, counts=counts
                )

        for label, event, line, is_open, count in (
            ('a letter', LETTER, '', False, 0),
            ('an answer to a question', QUIT, 'a line', True, 1),
            ('a leave', LEAVE, 'a line', False, 1),
            ('a save, no line', SAVE, '', False, 1),
            ('a save, the line of an undo', SAVE, 'undone', False, 1),
            ('a save, another line', SAVE, 'a line', False, 0),
        ):
            with t.subTest('a dropped key', key=label):
                path = checking_path(Role.DROP)
                path._line.line, path._rows.step_line = line, 'undone'
                path._question.is_open = is_open

                ret = path.take(t.row, event)

                t.assertEqual((ret, stepped(path)), (False, []))
                calls = [call(event.key)] * count
                t.assertEqual(path._view.refuse_key.mock_calls, calls)

        for label, event, role, count in (
            ('a save soon after a text', SAVE, Role.AGAIN, 1),
            ('a save in a paste', SAVE, Role.BREAK, 1),
            ('a save that sends', SAVE, Role.SEND, 0),
            ('an Enter in a paste', ENTER, Role.BREAK, 0),
        ):
            with t.subTest('the question of a save', key=label):
                path = checking_path(role)

                path.take(t.row, event)

                t.assertEqual(path._view.drop_question.call_count, count)

        for in_write, said in (
            (True, 'said:key_in_write'),
            (False, 'said:key_too_soon'),
        ):
            with t.subTest('a missed key', in_write=in_write):
                path = checking_path()
                path._keys.follows_missed.return_value = True
                path._lost.is_in_write = in_write

                ret = path.take(t.row, LETTER)

                t.assertIs(ret, False)
                path._keys.follows_missed.assert_called_once_with(8.0)
                path.keep_stray.assert_called_once_with(LETTER)
                t.assertEqual(stepped(path), ['keep_stray'])
                path._line.say.assert_called_once_with(said)

        for role, count, says in (
            (Role.BREAK, 1, [call('said:key_too_soon')]),
            (Role.DROP, 0, []),
        ):
            with t.subTest('a missed key', key='a save', role=role):
                path = checking_path(role)
                path._keys.follows_missed.return_value = True

                path.take(t.row, SAVE)

                t.assertEqual(path._view.drop_question.call_count, count)
                t.assertEqual(path._line.say.mock_calls, says)

        with t.subTest('a missed key', key='a save soon after a text'):
            path = checking_path(Role.AGAIN)
            path._keys.follows_missed.return_value = True
            path._lost.is_in_write = False

            path.take(t.row, SAVE)

            path._line.say.assert_called_once_with('said:key_too_soon')
            path._line_break.meet.assert_not_called()

        with t.subTest('a missed key', key='a quit'):
            path = checking_path()
            path._keys.follows_missed.return_value = True

            path.take(t.row, QUIT)

            t.assertEqual(stepped(path), ['_quit_or_ask'])

        with t.subTest('a save soon after a text'):
            path = checking_path(Role.AGAIN)

            ret = path.take(t.row, SAVE)

            t.assertEqual((ret, stepped(path)), (False, []))
            path._line_break.meet.assert_called_once_with(
                t.row, 'save', Role.AGAIN, is_text=False
            )
            path._line.say.assert_called_once_with('said:save_after_text')

        with t.subTest('a quit'):
            path = checking_path()

            ret = path.take(t.row, QUIT)

            t.assertIs(ret, False)
            path._line_break.drop.assert_called_once_with()
            path._quit_or_ask.assert_called_once_with('quit')
            t.assertEqual(stepped(path), ['_quit_or_ask'])

        acts = [call(t.row, LETTER, Role.PASS)]
        starts = [call(t.row, LETTER, Role.START)]
        for label, role, left, calls, expected in (
            ('a left line', Role.START, True, [], False),
            ('its move', Role.PASS, True, acts, True),
            ('an edit', Role.START, False, starts, True),
        ):
            with t.subTest('the place', key=label):
                path = checking_path(role)
                path._rows.is_left.side_effect = {t.row: left}.__getitem__

                ret = path.take(t.row, LETTER)

                t.assertIs(ret, expected)
                path._rows.is_left.assert_called_once_with(t.row)
                t.assertEqual(path._mode.take.mock_calls, calls)

        # Textual would move the focus by a tab that starts no action.
        tab, bound = TypedKey('tab', '\t'), TypedKey('next_field')
        for label, event, edits, copied, goes_on, expected in (
            ('a letter', LETTER, False, False, True, True),
            ('a used letter', LETTER, False, False, False, False),
            ('a key that copies', QUIT, False, True, True, False),
            ('the same key in a field', QUIT, True, True, True, False),
            ('a tab of no action', tab, False, False, True, False),
            ('the same tab in a field', tab, True, False, True, False),
            ('a key of an action', bound, False, False, True, True),
        ):
            with t.subTest('the answer', key=label):
                path = checking_path()
                path._mode.is_edit = edits
                path._view.copies.return_value = copied
                path._mode.take.return_value = goes_on

                ret = path.take(t.row, event)

                t.assertIs(ret, expected)


def change(path: Any, owner: str, changes: Any, *args: object) -> None:
    """Change a part of the form, as the key that waited can do."""
    getattr(path, owner).configure_mock(**changes)


class WaitTests(TestCase):
    """Unit tests for battodo.tui.key_path.KeyPath, with a real `FormMode`."""

    def setUp(t) -> None:
        pin_tables(t)
        t.path = key_path()
        t.path._keys.role.return_value = Role.PASS
        t.path._settle = create_autospec(t.path._settle)
        t.path._rows.edited, t.path._rows.has_choice = None, False
        t.path._mode = FormMode(
            view=t.path._view,
            keys=t.path._keys,
            rows=t.path._rows,
            line=t.path._line,
            key_wait=t.path._key_wait,
            line_break=t.path._line_break,
            keep_stray=t.path.keep_stray,
        )

    def test_take(t) -> None:
        with t.subTest('the key before starts an edit'):
            row = Mock(
                spec=['is_edited', 'has_lines', 'put'],
                is_edited=True,
                has_lines=False,
            )
            t.path._settle.side_effect = partial(
                change, t.path, '_rows', {'edited': row}
            )

            t.path.take(row, PASTE)

            row.put.assert_called_once_with('text')

        with t.subTest('the key before is cut'):
            t.path._line.reset_mock()
            t.path._rows.edited = None
            t.path._settle.side_effect = partial(
                change, t.path, '_key_wait', {'is_cut': True}
            )

            t.path.take(a_row(), LETTER)

            hint = key_table.said(HEADINGS['command_cut'])
            t.path._line.say.assert_called_once_with(hint)


class PageTests(TestCase):
    """Unit tests for the page that battodo.tui.key_path.KeyPath reads."""

    def setUp(t) -> None:
        pin_tables(t)

    def test_other_page(t) -> None:
        # A write gives the form another page.
        path = key_path()
        path._view.page = Mock(spec=['closes'], closes=False)

        path.note_stray(8.0)

        path._keys.note_stray.assert_not_called()


class KeyPathTests(TestCase):
    """Unit tests for battodo.tui.key_path.KeyPath, but for `take`."""

    def setUp(t) -> None:
        pin_tables(t)
        t.row = a_row()
        t.path = key_path()

    @patch('battodo.tui.key_path.FormMode', autospec=True)
    @patch('battodo.tui.key_path.LineBreak', autospec=True)
    def test___init__(t, line_break: Mock, form_mode: Mock) -> None:
        parts: Any = {
            name: getattr(sentinel, name)
            for name in (
                'view',
                'keys',
                'rows',
                'line',
                'help',
                'prompt',
                'session',
                'key_wait',
                'lost',
                'question',
                'note',
                'drop',
            )
        }

        path = KeyPath(**parts)

        form_mode.assert_called_once_with(
            view=sentinel.view,
            keys=sentinel.keys,
            rows=sentinel.rows,
            line=sentinel.line,
            key_wait=sentinel.key_wait,
            line_break=line_break.return_value,
            keep_stray=path.keep_stray,
        )
        t.assertIs(path._mode, form_mode.return_value)
        # The path and the mode hold the same one.
        t.assertIs(path._line_break, line_break.return_value)
        line_break.assert_called_once_with()

    def test_lose(t) -> None:
        for label, event, stray, dropped in (
            ('a letter', LETTER, [call(8.0)], [call(LETTER)]),
            ('a control key', SAVE, [], [call(SAVE)]),
            ('a paste', PASTE, [call(8.0)], []),
        ):
            with t.subTest(label):
                t.path._keys.reset_mock()
                t.path._drop.reset_mock()

                t.path.lose(event)

                t.assertEqual(t.path._keys.note_stray.mock_calls, stray)
                t.assertEqual(t.path._drop.mock_calls, dropped)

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

    def test__type_command(t) -> None:
        with t.subTest('a paste'):
            t.path._type_command(PASTE)

            t.path._keys.note_command.assert_called_once_with(
                'paste', 8.0, types=True
            )
            t.path._prompt.close.assert_called_once_with()
            t.path._prompt.take.assert_not_called()
            t.path._keys.note_stray.assert_called_once_with(8.0)
            t.path._line.say.assert_called_once_with('said:command_paste')

        # A command that does nothing here needs no guard.
        for event, types, character, runs, has_action, expected in (
            (LETTER, True, 'a', True, True, True),
            (LETTER, True, 'a', False, True, False),
            (LETTER, True, 'a', False, False, True),
            (ENTER, False, None, True, True, True),
        ):
            with t.subTest(event.key, runs=runs, has_action=has_action):
                path = key_path()
                path._keys.note_command.return_value = runs
                path._prompt.has_action = has_action
                path._prompt.take.return_value = ''

                path._type_command(event)

                path._keys.note_command.assert_called_once_with(
                    event.key, 8.0, types=types
                )
                path._prompt.take.assert_called_once_with(
                    event.key, character, runs=expected
                )
                path._key_wait.run_command.assert_not_called()

        noted, ended = [call(8.0)], [call('end_line')]
        for label, event, before, after, is_open, stray, ends, count in (
            ('an Enter that closes', ENTER, '', '', False, noted, ended, 0),
            ('an Enter that asks', ENTER, '', '', True, noted, [], 1),
            ('the first letter', LETTER, '', 'a', True, noted, [], 0),
            ('the last one goes', LETTER, 'a', '', True, noted, [], 0),
            ('a key without a text', LETTER, '', '', False, [], [], 0),
        ):
            with t.subTest(label):
                path = key_path()
                path._prompt.typed, path._prompt.is_open = before, is_open
                path._prompt.take.side_effect = partial(typed, path, after)

                path._type_command(event)

                t.assertEqual(path._keys.note_stray.mock_calls, stray)
                t.assertEqual(path._keys.end_command.mock_calls, ends)
                t.assertEqual(path._view.drop_question.call_count, count)

        with t.subTest('a command'):
            path = key_path()
            path._prompt.take.return_value = 'an_action'
            path._key_wait.run_command.side_effect = lambda action: action()

            path._type_command(ENTER)

            path._key_wait.run_command.assert_called_once()
            path._view.run.assert_called_once_with('an_action')

    def test__drop_command(t) -> None:
        t.path._keys.last_time = 7.0

        t.path._drop_command()

        t.path._prompt.close.assert_called_once_with()
        t.path._keys.note_stray.assert_called_once_with(7.0)

    def test__take_in_help(t) -> None:
        command = TypedKey('command', ':')
        for label, event, closes, copied, is_open, line, asked, shown in (
            ('a letter', LETTER, False, False, False, 'the help', 0, 0),
            ('a key that closes', LEAVE, True, False, False, '', 0, 1),
            ('a quit', QUIT, False, False, False, 'the help', 1, 0),
            ('a quit that asks', QUIT, False, False, True, 'the help', 1, 1),
            ('a key that copies', QUIT, False, True, False, 'the help', 0, 0),
            ('a command', command, False, False, False, 'the help', 0, 0),
        ):
            with t.subTest(label):
                path = key_path()
                path._help.take.return_value = closes
                path._help.line = 'the help'
                path._view.copies.return_value = copied
                path._quit_or_ask = create_autospec(path._quit_or_ask)
                path._quit_or_ask.side_effect = partial(
                    change, path, '_question', {'is_open': is_open}
                )

                path._take_in_help(t.row, event)

                path._help.take.assert_called_once_with(event)
                path._line.say.assert_called_once_with(line)
                copies = [call('quit', t.row)] if event is QUIT else []
                t.assertEqual(path._view.copies.mock_calls, copies)
                stray = [call(8.0)] if event in (LETTER, command) else []
                t.assertEqual(path._keys.note_stray.mock_calls, stray)
                started = event is command
                opened = [call(8.0)] if started else []
                t.assertEqual(path._keys.start_command.mock_calls, opened)
                runs = [call('command')] if started else []
                t.assertEqual(path._view.run.mock_calls, runs)
                quits = [call('quit')] * asked
                t.assertEqual(path._quit_or_ask.mock_calls, quits)
                t.assertEqual(path._view.show_rows.call_count, shown)

    def test__quit_or_ask(t) -> None:
        with t.subTest('a line of the page'):
            t.path._view.page.leave = LeaveLines('', '', quit='a line')
            t.path._question.gives_up.return_value = False

            t.path._quit_or_ask('quit')

            t.path._question.gives_up.assert_called_once_with('quit', 'a line')
            t.path._view.quit.assert_not_called()

        t.path._view.page.leave = LeaveLines('', '')
        for gives_up in (True, False):
            with t.subTest(gives_up=gives_up):
                t.path._question.reset_mock()
                t.path._view.reset_mock()
                t.path._question.gives_up.return_value = gives_up

                t.path._quit_or_ask('quit')

                t.path._question.gives_up.assert_called_once_with(
                    'quit',
                    'a change is not saved: press <quit> again to quit '
                    'without it',
                )
                t.assertEqual(t.path._view.quit.call_count, int(gives_up))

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

    def test_takes_all(t) -> None:
        for commands, helps, expected in (
            (True, False, True),
            (False, True, True),
            (False, False, False),
        ):
            with t.subTest(commands=commands, helps=helps):
                t.path._prompt.is_open = commands
                t.path._help.is_open = helps

                ret = t.path.takes_all

                t.assertIs(ret, expected)

    def test_takes_command(t) -> None:
        opens = TypedKey('command', ':')
        for label, key, edits, is_open, waits, expected in (
            ('a letter', LETTER, False, False, False, False),
            ('the key of a command', opens, False, False, False, True),
            ('the same key in a field', opens, True, False, False, False),
            ('an open line', LETTER, False, True, False, True),
            ('a command that waits', LETTER, False, False, True, True),
        ):
            with t.subTest(label):
                t.path._mode.is_edit = edits
                t.path._prompt.is_open = is_open
                t.path._key_wait.is_command = waits

                ret = t.path.takes_command(key)

                t.assertIs(ret, expected)


def typed(path: Any, text: str, *args: object, runs: bool) -> str:
    """Leave `text` on the command line of `path`, and run nothing."""
    path._prompt.typed = text
    return ''
