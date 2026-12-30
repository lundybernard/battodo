"""Unit tests for battodo.tui.command_prompt."""

from unittest import TestCase
from unittest.mock import Mock, call, patch

from ..command_prompt import CommandPrompt, CommandView
from ..key_table import Command

SRC = 'battodo.tui.command_prompt'
TEXTS = {
    'a hint': 'type a command',
    'command_again': 'again',
    'unknown_command': 'unknown {typed}, see {command}',
    'command_not_here': 'not here: {typed}',
}
COMMANDS = {
    'free': Command(('f',), 'a command'),
    'guarded': Command(('g',), 'a command', is_guarded=True),
}
GUARDED = 'a_guarded_action'
ACTIONS = {'free': 'a_free_action', 'guarded': GUARDED}
HINT = 'said: type a command'


class CommandPromptTests(TestCase):
    """Unit tests for battodo.tui.command_prompt.CommandPrompt."""

    said: Mock
    names: Mock
    command_row: Mock
    quoted: Mock
    one_line: Mock

    def setUp(t) -> None:
        for name in ('said', 'names', 'command_row', 'quoted', 'one_line'):
            patcher = patch(f'{SRC}.{name}', autospec=True)
            setattr(t, name, patcher.start())
            t.addCleanup(patcher.stop)
        # The key of a row has the name of the row.
        t.names.side_effect = lambda *rows: rows
        t.said.side_effect = lambda text: f'said:{text}'
        # A command has the name of its row.
        t.command_row.side_effect = lambda typed: (
            typed if typed in COMMANDS else ''
        )
        t.quoted.side_effect = lambda text: f'<{text}>'
        t.one_line.side_effect = lambda text: f'one line of {text}'
        t.enterContext(patch(f'{SRC}.HEADINGS', TEXTS))
        t.enterContext(patch(f'{SRC}.COMMANDS', COMMANDS))
        t.view = Mock(spec=CommandView)
        t.say = Mock(spec=['__call__'])
        t.prompt = CommandPrompt(t.view, t.say)

    def test_open(t) -> None:
        t.prompt.typed = 'the last text'

        t.prompt.open('a hint')

        t.assertEqual((t.prompt.typed, t.prompt.is_open), ('', True))
        t.view.show.assert_called_once_with('', HINT)

    def test__open(t) -> None:
        t.prompt._is_moved = True
        t.prompt._question = 'the last question'

        t.prompt._open('text', 'a hint')

        t.assertEqual((t.prompt.typed, t.prompt.is_open), ('text', True))
        t.assertIs(t.prompt._is_moved, False)
        t.assertEqual(t.prompt._commands_hint, 'a hint')
        t.view.show.assert_called_once_with('text', '')

    def test__type(t) -> None:
        t.prompt._question = 'a question'
        t.prompt._is_moved = True

        t.prompt._type('text')

        t.assertEqual((t.prompt.typed, t.prompt._question), ('text', ''))
        t.assertIs(t.prompt._is_moved, True)
        t.view.show.assert_called_once_with('text', '')

    def test__hint(t) -> None:
        t.prompt._commands_hint = 'a hint'
        for label, typed, question, expected in (
            ('no text', '', '', HINT),
            ('a text', 'text', '', ''),
            ('a question', 'text', 'a question', ' a question'),
        ):
            with t.subTest(label):
                t.prompt.typed = typed
                t.prompt._question = question

                ret = t.prompt._hint

                t.assertEqual(ret, expected)

    def test_take_over(t) -> None:
        t.prompt.take_over('text', 'a hint')

        t.assertEqual((t.prompt.typed, t.prompt.is_open), ('text', True))
        t.assertIs(t.prompt._is_moved, True)
        t.assertEqual(t.prompt._commands_hint, 'a hint')
        t.view.show.assert_called_once_with('text', '')

    def test_ask(t) -> None:
        for label, line, hint in (
            ('a line', 'a line', ' a line'),
            ('no line', '', ' said:again'),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = 'text'
                t.prompt.is_open = False
                t.prompt._is_moved = True
                t.prompt._question = 'the last question'

                t.prompt.ask(line, 'a hint')

                t.assertEqual(t.prompt.typed, 'text')
                t.assertIs(t.prompt.is_open, True)
                t.assertIs(t.prompt._is_moved, False)
                t.assertEqual(t.prompt._commands_hint, 'a hint')
                t.view.show.assert_called_with('text', hint)

    def test__ask_again(t) -> None:
        for label, question, hint in (
            ('no question', '', ' said:again'),
            ('a question that shows already', 'a question', ' a question'),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = 'text'
                t.prompt._question = question

                t.prompt._ask_again()

                t.view.show.assert_called_once_with('text', hint)

    def test_take(t) -> None:
        with t.subTest('a key that ends no command'):
            t.prompt.is_open = True

            ret = t.prompt.take('g', 'g', ACTIONS, runs=True)

            t.assertEqual((ret, t.prompt.typed), ('', 'g'))
            t.assertIs(t.prompt.is_open, True)

        for label, typed, moved, runs, action in (
            ('a command', 'free', False, False, 'a_free_action'),
            ('a guard that lets it run', 'guarded', False, True, GUARDED),
            ('no text', '', False, True, ''),
            ('no text on another page', '', True, True, ''),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = typed
                t.prompt.is_open = True
                t.prompt._is_moved = moved

                ret = t.prompt.take('end_line', '\r', ACTIONS, runs=runs)

                t.assertEqual((ret, t.prompt.typed), (action, typed))
                t.assertIs(t.prompt.is_open, False)
                t.assertEqual(t.view.mock_calls, [call.hide()])

        for label, typed, moved, runs in (
            ('a guard', 'guarded', False, False),
            ('a text of another page', 'free', True, True),
            ('an unknown text of another page', 'text', True, True),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = typed
                t.prompt.is_open = True
                t.prompt._is_moved = moved
                t.prompt._question = ''

                ret = t.prompt.take('end_line', '\r', ACTIONS, runs=runs)

                t.assertEqual((ret, t.prompt._is_moved), ('', False))
                t.assertIs(t.prompt.is_open, True)
                t.view.show.assert_called_once_with(typed, ' said:again')

        for label, typed, name, character in (
            ('a letter on a closed line', 'text', 'a', 'a'),
            ('a command on a closed line', 'free', 'end_line', '\r'),
            ('a guard on a closed line', 'guarded', 'end_line', '\r'),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = typed
                t.prompt.is_open = False
                t.prompt._is_moved = False

                ret = t.prompt.take(name, character, ACTIONS, runs=True)

                t.assertEqual((ret, t.prompt.typed), ('', typed))
                t.assertIs(t.prompt.is_open, False)
                t.assertEqual(t.view.mock_calls, [])

        t.say.assert_not_called()

    def test__edit(t) -> None:
        t.prompt._commands_hint = 'a hint'
        for label, typed, name, character, expected in (
            ('a character', 'a', 'b', 'b', ('ab', '')),
            ('the last character', 'ab', 'backspace', '\x08', ('a', '')),
            ('the only one', 'a', 'backspace', None, ('', HINT)),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = typed
                t.prompt._question = 'a question'

                t.prompt._edit(name, character)

                t.assertEqual(t.prompt.typed, expected[0])
                t.view.show.assert_called_once_with(*expected)

        with t.subTest('a key without a character'):
            t.view.reset_mock()
            t.prompt.typed = 'text'
            t.prompt._question = 'a question'

            t.prompt._edit('down', None)

            t.assertEqual(t.prompt.typed, 'text')
            t.assertEqual(t.prompt._question, 'a question')
            t.assertEqual(t.view.mock_calls, [])

        for label, typed, name in (
            ('the key that ends an edit', 'text', 'end_edit'),
            ('a click', 'text', 'click'),
            ('no character to delete', '', 'backspace'),
        ):
            with t.subTest(label):
                t.view.reset_mock()
                t.prompt.typed = typed
                t.prompt.is_open = True

                t.prompt._edit(name, None)

                t.assertEqual(t.prompt.typed, typed)
                t.assertIs(t.prompt.is_open, False)
                t.view.hide.assert_called_once_with()

    def test_close(t) -> None:
        t.prompt.typed = 'text'
        t.prompt.is_open = True

        t.prompt.close()

        t.assertEqual((t.prompt.typed, t.prompt.is_open), ('text', False))
        t.view.hide.assert_called_once_with()

    def test__is_guarded(t) -> None:
        for typed, expected in (
            ('guarded', True),
            ('free', False),
            ('text', False),
        ):
            with t.subTest(typed):
                t.prompt.typed = typed

                ret = t.prompt._is_guarded

                t.assertIs(ret, expected)

    def test__row(t) -> None:
        t.prompt.typed = 'free'

        ret = t.prompt._row

        t.assertEqual(ret, 'free')
        t.command_row.assert_called_once_with('free')

    def test__action_of(t) -> None:
        with t.subTest('a command of the screen'):
            t.prompt.typed = 'free'

            ret = t.prompt._action_of(ACTIONS)

            t.assertEqual(ret, 'a_free_action')
            t.say.assert_not_called()

        with t.subTest('a command of another screen'):
            t.say.reset_mock()
            t.prompt.typed = 'free'

            ret = t.prompt._action_of({})

            t.assertEqual(ret, '')
            t.say.assert_called_once_with('not here: one line of <:free>')

        with t.subTest('no text'):
            t.say.reset_mock()
            t.prompt.typed = ''

            ret = t.prompt._action_of(ACTIONS)

            t.assertEqual(ret, '')
            t.say.assert_not_called()

    def test__refusal(t) -> None:
        for typed, expected in (
            ('free', 'not here: one line of <:free>'),
            ('text', 'unknown one line of <:text>, see said:{command}'),
        ):
            with t.subTest(typed):
                t.prompt.typed = typed

                ret = t.prompt._refusal

                t.assertEqual(ret, expected)
