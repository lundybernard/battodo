"""Tests of the methods of a form, without a running application."""

from asyncio import TimerHandle
from math import inf
from typing import Any
from unittest import TestCase
from unittest.mock import (
    Mock,
    PropertyMock,
    call,
    create_autospec,
    patch,
    sentinel,
)

from textual.app import App
from textual.events import Key, Paste
from textual.geometry import Region
from textual.widget import Widget

from battodo.tui.form_box import FormBox, FormScroll
from battodo.tui.form_field import Field, FormField
from battodo.tui.forms import (
    FormKeys,
    FormPage,
    FormScreen,
    HeldKey,
    Role,
    Session,
)
from battodo.tui.tests.pinned_labels import pin_labels
from tests.pinned_keys import PINNED, pin_keys


def form_screen() -> FormScreen:
    """A form that no application shows. Its page has no field."""
    target = Mock(spec=['title', 'entries'], title='', entries=())
    return FormScreen(
        Mock(spec=FormPage, target=target, fields=(), replaced=''),
        session=sentinel.session,
        below=sentinel.below,
        note=sentinel.note,
    )


def form_field() -> Mock:
    """The edited row of one line, with the cursor behind three characters."""
    return Mock(
        spec=[
            'has_lines',
            'has_choices',
            'selection',
            'put',
            'is_edited',
            'rest',
        ],
        has_lines=False,
        has_choices=False,
        selection=(3, 3),
        is_edited=True,
    )


def a_letter() -> Key:
    """A key that a field types."""
    return Key('a', 'a')


class EndLineTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._end_line."""

    def setUp(t) -> None:
        t.form: Any = form_screen()
        t.field = form_field()
        t.here = (t.field, (3, 3))

    def test__end_line(t) -> None:
        # A text puts a space for the line break in front of the cursor.
        moved = (t.field, (2, 2))
        elsewhere = (form_field(), (3, 3))
        space = [call(' ')]
        for name, event, has_lines, broken, calls, expected in (
            ('a letter', a_letter(), False, t.here, space, None),
            ('a paste', Paste('text'), False, t.here, space, None),
            ('no line break waits', a_letter(), False, None, [], None),
            ('the cursor moved', a_letter(), False, moved, [], None),
            ('another field', a_letter(), False, elsewhere, [], None),
            ('a field with several lines', a_letter(), True, t.here, [], None),
            ('no text', Key('left', None), False, t.here, [], None),
            ('a tab', Key('tab', '\t'), False, t.here, [], t.here),
        ):
            with t.subTest(name):
                t.field.reset_mock()
                t.field.has_lines = has_lines
                t.form._ends = True
                t.form._broken = broken

                t.form._end_line(t.field, event, Role.PASS)

                t.assertEqual(t.field.put.mock_calls, calls)
                t.assertEqual(t.form._broken, expected)

        # A line break waits for a text.
        for name, ends, expected in (
            ('a key that can be a line break', True, t.here),
            ('a key of `save`', False, None),
        ):
            with t.subTest(name):
                t.form._ends = ends
                t.form._broken = None

                t.form._end_line(t.field, Key('enter', '\r'), Role.BREAK)

                t.assertEqual(t.form._broken, expected)


class TakeBackTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._take_back."""

    @patch('battodo.tui.forms.FormScreen._say', autospec=True)
    def test__take_back(t, say: Mock) -> None:
        form = form_screen()
        no_hint = [call(form, '')]
        for name, asked, calls in (
            ('a question', 'quit', no_hint),
            ('no question', '', []),
        ):
            with t.subTest(name):
                say.reset_mock()
                form._asked = asked

                form._take_back()

                t.assertEqual(form._asked, '')
                t.assertEqual(say.mock_calls, calls)


def receiving_form(role: Role = Role.PASS) -> Any:
    """A form that shows a hint, and whose next key has this role.

    Mocks stand for the methods that need an application, and for
    `_drop_question` and `_end_line`.
    """
    form: Any = form_screen()
    # The form shows before every key.
    form._shown_at = -inf
    form._rows._rows = [form_field()]
    form._message_row.say('the last hint')
    form._note = Mock(spec=['__call__'])
    form._page = Mock(spec=FormPage)
    form._session = Mock(spec=Session, writes=False)
    form._keys = Mock(spec=FormKeys)
    form._keys.role.return_value = role
    for name in (
        'show',
        '_copy',
        '_send',
        '_drop_question',
        '_end_line',
        '_gives_up',
        '_quit',
        'action_leave',
        'action_send',
        'action_end_after_wait',
    ):
        setattr(form, name, create_autospec(getattr(form, name)))
    form._copy.return_value = False
    form._keys.follows_missed.return_value = False
    return form


def held() -> Any:
    """The timer and the action of a key that waits."""
    return HeldKey(Mock(spec=TimerHandle), Mock(spec=['__call__']))


class ReceiveTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._receive."""

    def setUp(t) -> None:
        pin_keys(t)
        pin_labels(t)
        t.is_active = t.enterContext(
            patch.object(
                FormScreen,
                'is_active',
                new_callable=PropertyMock,
                return_value=True,
            )
        )

    def test__receive(t) -> None:
        letter, paste = a_letter(), Paste('text')
        enter, escape = Key('enter', '\r'), Key('escape', '\x1b')
        save = Key('ctrl+s', '\x13')
        # This key quits, and copies a selected text first.
        ctrl_c = Key('ctrl+c', '\x03')

        # The program notes each key.
        for name, event, received, calls in (
            ('a key', letter, [letter], [call(letter)]),
            ('a paste is no key', paste, [paste], []),
        ):
            with t.subTest(name):
                form = receiving_form()

                form._receive(form_field(), event)

                t.assertEqual(list(form._received), received)
                t.assertEqual(form._note.mock_calls, calls)

        with t.subTest('two keys that arrive together'):
            form, second = receiving_form(), a_letter()

            for event in (letter, second):
                form._receive(form_field(), event)

            t.assertEqual(set(form._received), {letter, second})

        # The role depends on the name, the time and the field.
        for name, event, lines in (
            ('a', letter, False),
            ('a', letter, True),
            ('paste', paste, False),
        ):
            with t.subTest('role', name=name, lines=lines):
                form, field = receiving_form(), form_field()
                field.has_lines = lines

                form._receive(field, event)

                form._keys.role.assert_called_once_with(
                    name, event.time, edits=True, lines=lines, once=False
                )

        # Only the answer to a question counts once.
        for name, event, asked, copied, once in (
            ('a second key that quits', ctrl_c, 'quit', False, True),
            ('a first key that quits', ctrl_c, '', False, False),
            ('a quit after a key that leaves', ctrl_c, 'leave', False, False),
            ('a second key that copies', ctrl_c, 'quit', True, False),
            ('a letter after a question', letter, 'quit', False, False),
        ):
            with t.subTest(name):
                form = receiving_form()
                form._asked = asked
                form._copy.return_value = copied

                form._receive(form_field(), event)

                form._keys.role.assert_called_once_with(
                    event.key, event.time, edits=True, lines=False, once=once
                )

        # The place of the focus is the mode.
        for name, is_edited, used, unused in (
            ('in a field', True, '_edit', '_navigate'),
            ('on a line', False, '_navigate', '_edit'),
        ):
            for goes_on in (True, False):
                with t.subTest(name, goes_on=goes_on):
                    form = receiving_form()
                    form._rows[0].is_edited = is_edited
                    for method in (used, unused):
                        mode = create_autospec(getattr(form, method))
                        mode.return_value = goes_on
                        setattr(form, method, mode)

                    ret = form._receive(form_field(), letter)

                    t.assertIs(ret, goes_on)
                    t.assertEqual(getattr(form, used).call_count, 1)
                    getattr(form, unused).assert_not_called()

        with t.subTest('a letter that a line gets after its edit started'):
            form, field = receiving_form(), form_field()
            (line,) = form._rows
            line.is_edited = False
            start = Mock(spec=[], side_effect=lambda: started(line))
            form._held = HeldKey(Mock(spec=TimerHandle), start)

            ret = form._receive(field, letter)

            t.assertIs(ret, True)
            t.assertEqual(form._message_row.line, '')
            # A line types nothing, so the letter is dropped.
            field.put.assert_not_called()

        with t.subTest('a paste of a line, behind the edit of another one'):
            form, field = receiving_form(), form_field()
            field.is_edited = False

            ret = form._receive(field, paste)

            t.assertIs(ret, False)
            t.assertEqual(field.put.mock_calls, [])

        # Only a key that quits can copy.
        with t.subTest('a key that does not quit copies nothing'):
            form = receiving_form()

            form._receive(form_field(), letter)

            form._copy.assert_not_called()

        with t.subTest('a key that can copy'):
            form, field = receiving_form(), form_field()

            form._receive(field, ctrl_c)

            form._copy.assert_called_once_with('ctrl+c', field)

        # A key that is no answer takes the question back.
        for name, event, edits, copied, asked in (
            ('a letter is no answer', letter, True, False, ''),
            ('a paste is no answer', paste, True, False, ''),
            ('a key that copies is no answer', ctrl_c, True, True, ''),
            ('a key that quits is an answer', ctrl_c, True, False, 'quit'),
            ('the end of an edit is no answer', escape, True, False, ''),
            ('a key that goes back keeps it', escape, False, False, 'quit'),
        ):
            with t.subTest(name):
                form = receiving_form()
                form._asked = 'quit'
                form._copy.return_value = copied
                form._rows[0].is_edited = edits

                form._receive(form_field(), event)

                t.assertEqual(form._asked, asked)

        # More text shows that the key of a held save was a line break.
        for role in (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE):
            for ends in (True, False):
                with t.subTest('a held save of a paste', role=role, ends=ends):
                    form, field = receiving_form(role), form_field()
                    form._held = timer, action = held()
                    form._ends = ends
                    form._broken = (field, (1, 1))

                    form._receive(field, letter)

                    timer.cancel.assert_called_once_with()
                    t.assertIsNone(form._held)
                    t.assertEqual(
                        form._broken, (field, (3, 3)) if ends else None
                    )
                    action.assert_not_called()

        # Another key does what waits at once, also while a write runs.
        for role, writes, count in (
            (Role.PASS, False, 1),
            (Role.SEND, False, 1),
            (Role.PASS, True, 1),
            (Role.DROP, False, 0),
        ):
            with t.subTest('a held save', role=role, writes=writes):
                form = receiving_form(role)
                form._session.writes = writes
                form._held = pair = timer, action = held()

                form._receive(form_field(), letter)

                t.assertEqual(action.call_count, count)
                t.assertEqual(timer.cancel.call_count, count)
                t.assertIs(form._held, None if count else pair)

        for role in Role:
            with t.subTest('no held save', role=role):
                form, field = receiving_form(role), form_field()
                form._broken = (field, (1, 1))

                form._receive(field, letter)

                t.assertIsNone(form._held)
                t.assertEqual(form._broken, (field, (1, 1)))

        # During a write, the form takes only a key that quits.
        for name, event, role, expected in (
            ('a letter during a write', letter, Role.PASS, False),
            ('a key that quits during a write', ctrl_c, Role.PASS, True),
            ('its repeat during a write', ctrl_c, Role.DROP, True),
        ):
            with t.subTest(name):
                form = receiving_form(role)
                form._session.writes = True

                ret = form._receive(form_field(), event)

                t.assertIs(ret, expected)
                form._end_line.assert_not_called()
                t.assertEqual(form._message_row.line, 'the last hint')

        # A dropped key does nothing, but some of them give a hint.
        wait = 'Wait 1 second without a key, then press escape again.'
        for name, event, asked, said in (
            ('a dropped key', enter, '', []),
            ('a dropped key that goes back', escape, '', [call(wait)]),
            ('the same after a question', escape, 'leave', [call(wait)]),
        ):
            with t.subTest(name):
                form = receiving_form(Role.DROP)
                form._rows[0].is_edited = False
                form._asked = asked
                form._say = Mock(spec=form._say)

                ret = form._receive(form_field(), event)

                t.assertIs(ret, False)
                t.assertEqual(form._say.mock_calls, said)
                form._end_line.assert_not_called()

        # A save key that is too early keeps only a line about another key.
        wait = 'Wait 1 second without a key, then press ctrl+s again.'
        for name, line, hint in (
            ('an empty row', '', wait),
            ('the line of an undo', 'undone', wait),
            ('another line', 'the last hint', 'the last hint'),
        ):
            with t.subTest('a dropped save', over=name):
                form = receiving_form(Role.DROP)
                form._step_line = 'undone'
                form._message_row.say(line)

                form._receive(form_field(), save)

                t.assertEqual(form._message_row.line, hint)

        # A line break waits, and its space comes before the next text.
        for name, event, ends in (
            ('a key that can be a line break', enter, True),
            ('a key of `save`', Key('ctrl+s', '\x13'), False),
        ):
            with t.subTest(name):
                form, field = receiving_form(Role.BREAK), form_field()
                # The method of the class stands behind the mock.
                del form._end_line
                form._ends = not ends

                form._receive(field, event)

                t.assertIs(form._ends, ends)
                t.assertEqual(form._broken, (field, (3, 3)) if ends else None)

        with t.subTest('a paste behind a line break'):
            form, field = receiving_form(), form_field()
            del form._end_line
            form._broken = (field, (3, 3))

            form._receive(field, paste)

            t.assertIsNone(form._broken)
            t.assertEqual(field.put.mock_calls, [call(' '), call('text')])

        with t.subTest('a key that ends an edit at once'):
            form = receiving_form()

            ret = form._receive(form_field(), escape)

            t.assertIs(ret, False)
            form._rows[0].rest.assert_called_once_with()
            form.action_leave.assert_not_called()
            t.assertEqual(form._message_row.line, '')

        # A key that quits keeps the hint, and the program does not get it.
        for gives_up in (True, False):
            with t.subTest('a key that quits', gives_up=gives_up):
                form = receiving_form()
                form._gives_up.return_value = gives_up
                form._broken = (form_field(), (3, 3))

                ret = form._receive(form_field(), ctrl_c)

                t.assertIs(ret, False)
                t.assertEqual(form._quit.call_count, int(gives_up))
                t.assertIsNone(form._broken)
                form._gives_up.assert_called_once_with(
                    'quit',
                    'a change is not saved: press ctrl+c again to quit '
                    'without it',
                )
                t.assertEqual(form._message_row.line, 'the last hint')

        # Every other key ends the hint, and a line break shows a new one.
        again = 'the hint of the page'
        end_again = 'Press enter again to end the edit.'
        for name, event, role, hint, calls in (
            ('a letter', letter, Role.PASS, '', []),
            ('an enter', enter, Role.BREAK, end_again, []),
            ('a save', save, Role.BREAK, again, [call('ctrl+s')]),
        ):
            with t.subTest('hint', key=name):
                form, field = receiving_form(role), form_field()
                form._page.save_again.return_value = again

                form._receive(field, event)

                t.assertEqual(form._message_row.line, hint)
                t.assertEqual(form._page.save_again.mock_calls, calls)

        # The form sends, or puts a text that the field does not type.
        pasted, new_line = [call('text')], [call('\n')]
        for name, event, role, count, calls in (
            ('a key that sends', save, Role.SEND, 1, []),
            ('a letter', letter, Role.PASS, 0, []),
            ('a paste', paste, Role.PASS, 0, pasted),
            ('a new line', enter, Role.LINE, 0, new_line),
        ):
            with t.subTest(name):
                form, field = receiving_form(role), form_field()

                form._receive(field, event)

                t.assertEqual(form.action_send.call_count, count)
                t.assertEqual(field.put.mock_calls, calls)

        # The field goes on with a key that the form did not use up.
        after_break = Role.PASS_AFTER_BREAK
        for name, event, role, copied, expected in (
            ('a letter', letter, Role.PASS, False, True),
            ('a letter of `quit`', Key('q', 'q'), Role.PASS, False, True),
            ('a letter after a break', letter, after_break, False, True),
            ('a line break', letter, Role.BREAK, False, False),
            ('a new line', letter, Role.LINE, False, False),
            ('a key that sends', save, Role.SEND, False, False),
            ('a key that copies', ctrl_c, Role.PASS, True, False),
        ):
            with t.subTest('answer', key=name):
                form = receiving_form(role)
                form._copy.return_value = copied

                ret = form._receive(form_field(), event)

                t.assertIs(ret, expected)
                form._gives_up.assert_not_called()

        # A key for another screen, or older than the form, does nothing.
        for name, is_active, shown_at in (
            ('another screen is active', False, -inf),
            ('the key is older than the screen', True, inf),
        ):
            with t.subTest(name):
                t.is_active.return_value = is_active
                form = receiving_form()
                form._shown_at = shown_at

                ret = form._receive(form_field(), letter)

                t.assertIs(ret, False)
                t.assertEqual(list(form._received), [letter])
                form._keys.role.assert_not_called()
        t.is_active.return_value = True

        # Only a form that was to stay keeps the time of a key that it did not
        # take, also after a refused write.
        noted = [call(letter.time)]
        for name, writes, shown_at, to_stay, calls in (
            ('a write, and the form is to stay', True, -inf, True, noted),
            ('another write', True, -inf, False, []),
            ('a form that was to stay, not shown', False, inf, True, noted),
            ('another form, before it shows', False, inf, False, []),
        ):
            with t.subTest(name):
                form = receiving_form()
                form._session.writes = writes
                form._shown_at, form._sent_to_stay = shown_at, to_stay

                form._receive(form_field(), letter)

                t.assertEqual(form._keys.note_missed.mock_calls, calls)

        # A letter that a write drops counts as a letter that did nothing.
        for name, writes, follows in (
            ('a letter during a write', True, False),
            ('a letter right after such a key', False, True),
        ):
            with t.subTest('stray', key=name):
                form = receiving_form()
                form._session.writes = writes
                form._keys.follows_missed.return_value = follows

                form._receive(form_field(), letter)

                t.assertEqual(
                    form._keys.note_stray.mock_calls, [call(letter.time)]
                )

        with t.subTest('a save soon after a text'):
            form, field = receiving_form(Role.AGAIN), form_field()

            ret = form._receive(field, save)

            t.assertIs(ret, False)
            t.assertEqual(
                form._message_row.line,
                'A text came just before. Press ctrl+s again to save.',
            )
            form._end_line.assert_called_once_with(field, save, Role.AGAIN)
            form._drop_question.assert_called_once_with()

        # The question of a save goes when its key cannot answer it.
        for name, event, role, count in (
            ('a save in a paste', save, Role.BREAK, 1),
            ('an enter in a paste', enter, Role.BREAK, 0),
            ('a save that sends', save, Role.SEND, 0),
        ):
            with t.subTest('question', key=name):
                form = receiving_form(role)

                form._receive(form_field(), event)

                t.assertEqual(form._drop_question.call_count, count)

        with t.subTest('question', key='a save right after a missed key'):
            form = receiving_form(Role.BREAK)
            form._keys.follows_missed.return_value = True

            form._receive(form_field(), save)

            form._drop_question.assert_called_once_with()

        # No action takes a tab, and `previous_field` keeps its shift+tab.
        pin_keys(t, {**PINNED, 'next_field': ('ctrl+n',)})

        # Textual would move the focus by a tab that starts no action.
        for key, expected in (
            (Key('tab', '\t'), False),
            (Key('shift+tab', None), True),
        ):
            with t.subTest('tab', key=key.key):
                form = receiving_form()

                ret = form._receive(form_field(), key)

                t.assertIs(ret, expected)


class SendTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._send."""

    def test__send(t) -> None:
        # The mark follows the last send, also a save after a `:w`.
        for name, stays in (('to stay', True), ('to leave', False)):
            with t.subTest(name):
                form = receiving_form()
                form._rows._rows = []
                form._page.filled.return_value = Mock(
                    spec=['lack', 'change', 'write'], lack=None
                )
                form.post_message = create_autospec(form.post_message)
                form._sent_to_stay = not stays

                FormScreen._send(form, stays=stays)

                t.assertIs(form._sent_to_stay, stays)
                form.post_message.assert_called_once()


class SendByCommandTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._send_by_command."""

    def test__send_by_command(t) -> None:
        # The question starts no write, so the form then misses no key of one.
        for name, saves, sent, painted, to_stay in (
            ('a save', True, [call(stays=True)], [], True),
            ('a question', False, [], [call()], False),
        ):
            with t.subTest(name):
                form = receiving_form()
                form._rows._rows = []
                form._keys.saves.return_value = saves
                for method in ('_ask_command', '_wait_for_paint'):
                    mock = create_autospec(getattr(form, method))
                    setattr(form, method, mock)
                form._sent_to_stay = True

                form._send_by_command(stays=True)

                t.assertEqual(form.action_send.mock_calls, sent)
                t.assertEqual(form._wait_for_paint.mock_calls, painted)
                t.assertIs(form._sent_to_stay, to_stay)


class DismissTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen.dismiss."""

    @patch('battodo.tui.forms.CommandScreen.dismiss', autospec=True)
    def test_dismiss(t, dismiss: Mock) -> None:
        for name, asks_save, dropped in (
            ('the last write asked for one more save', True, [call()]),
            ('it did not', False, []),
        ):
            with t.subTest(name):
                dismiss.reset_mock()
                form = receiving_form()
                form._asks_save = asks_save

                ret = form.dismiss()

                t.assertIs(ret, dismiss.return_value)
                dismiss.assert_called_once_with(form, None)
                t.assertEqual(form._session.drop_messages.mock_calls, dropped)


class WaitForPaintTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._wait_for_paint."""

    def test__wait_for_paint(t) -> None:
        # Only the wait for the rows below the help counts a key as missed.
        form = receiving_form()
        form.call_after_refresh = create_autospec(form.call_after_refresh)
        form._uncovers = True

        form._wait_for_paint()

        t.assertIs(form._uncovers, False)
        form.call_after_refresh.assert_called_once()


def started(line: Mock) -> None:
    """Put the focus in the field of `line`."""
    line.is_edited = True


EDIT_FIRST = 'Press enter to edit this line.'
# What a key can do on a line.
ACTIONS = (
    'action_next_field',
    'action_previous_field',
    'action_first_line',
    'action_last_line',
    'action_leave',
    'action_leave_unchanged',
    'action_undo',
    'action_redo',
    'action_edit_line',
    'action_send',
)


class LineTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen, for a key on a line."""

    def setUp(t) -> None:
        pin_keys(t)
        pin_labels(t)

    def test__navigate(t) -> None:
        for name, character, role, action in (
            ('j', 'j', Role.PASS, 'action_next_field'),
            ('down', None, Role.PASS, 'action_next_field'),
            ('tab', '\t', Role.PASS, 'action_next_field'),
            ('k', 'k', Role.PASS, 'action_previous_field'),
            ('up', None, Role.PASS, 'action_previous_field'),
            ('shift+tab', None, Role.PASS, 'action_previous_field'),
            ('g', 'g', Role.PASS, 'action_first_line'),
            ('home', None, Role.PASS, 'action_first_line'),
            ('G', 'G', Role.PASS, 'action_last_line'),
            ('end', None, Role.PASS, 'action_last_line'),
            ('escape', '\x1b', Role.PASS, 'action_leave'),
            ('q', 'q', Role.PASS, 'action_leave_unchanged'),
            ('u', 'u', Role.PASS, 'action_undo'),
            ('ctrl+r', '\x12', Role.PASS, 'action_redo'),
            ('enter', '\r', Role.START, 'action_edit_line'),
            ('e', 'e', Role.START, 'action_edit_line'),
            ('ctrl+s', '\x13', Role.SEND, 'action_send'),
        ):
            with t.subTest('a key with an action', key=name):
                form = line_form()

                ret = form._navigate(Key(name, character), role)

                t.assertIs(ret, False)
                t.assertEqual(used(form), [action])
                t.assertIsNone(form._broken)

        for label, event, role, goes_on in (
            ('a letter', a_letter(), Role.PASS, False),
            ('a paste', Paste('text'), Role.PASS, False),
            ('an Enter in a paste', Key('enter', '\r'), Role.BREAK, False),
            ('a key of undo in a text', Key('u', 'u'), Role.BREAK, False),
            ('a key that scrolls', Key('pageup', None), Role.PASS, True),
            ('a control key', Key('ctrl+up', None), Role.PASS, True),
        ):
            with t.subTest('no action', event=label):
                form = line_form()

                ret = form._navigate(event, role)

                t.assertIs(ret, goes_on)
                t.assertEqual(used(form), [])

        # The form shows the hint of the key, and notes a text that did nothing.
        save, again = Key('ctrl+s', '\x13'), 'save again: ctrl+s'
        for label, event, role, hint, is_noted in (
            ('a letter', a_letter(), Role.PASS, EDIT_FIRST, True),
            ('undo in a text', Key('u', 'u'), Role.BREAK, EDIT_FIRST, True),
            ('a save in a text', save, Role.BREAK, again, False),
            ('a move', Key('j', 'j'), Role.PASS, '', False),
        ):
            with t.subTest('hint', event=label):
                form = line_form()
                form._message_row.say('the last hint')
                form.note_stray = create_autospec(form.note_stray)

                form._navigate(event, role)

                t.assertEqual(form._message_row.line, hint)
                noted = [call(event.time)] if is_noted else []
                t.assertEqual(form.note_stray.mock_calls, noted)

    def test__line_hint(t) -> None:
        enter, save = Key('enter', '\r'), Key('ctrl+s', '\x13')
        refused = 'Nothing is pasted. Press enter to edit this line first.'
        for label, event, role, expected in (
            ('a letter', a_letter(), Role.PASS, EDIT_FIRST),
            ('a letter in a paste', Key('e', 'e'), Role.BREAK, EDIT_FIRST),
            ('an Enter in a paste', enter, Role.BREAK, EDIT_FIRST),
            ('a marked paste', Paste('text'), Role.PASS, refused),
            ('a save in a paste', save, Role.BREAK, 'save again: ctrl+s'),
            ('a key that scrolls', Key('pageup', None), Role.PASS, ''),
            ('a move', Key('j', 'j'), Role.PASS, ''),
            ('a letter that starts an edit', Key('e', 'e'), Role.START, ''),
            ('a save', save, Role.SEND, ''),
        ):
            with t.subTest(label):
                form = line_form()

                ret = form._line_hint(event, role)

                t.assertEqual(ret, expected)


def line_form() -> Any:
    """A form on a line, with mocks for what a key can do there."""
    form: Any = form_screen()
    form._broken = (form_field(), (3, 3))
    form._page.save_again.side_effect = 'save again: {}'.format
    for name in ACTIONS:
        setattr(form, name, create_autospec(getattr(form, name)))
    return form


class SettleTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._settle."""

    def setUp(t) -> None:
        pin_keys(t)
        pin_labels(t)
        t.enterContext(
            patch.object(
                FormScreen,
                'is_active',
                new_callable=PropertyMock,
                return_value=True,
            )
        )
        t.enterContext(
            patch('battodo.tui.held_key.get_running_loop', autospec=True)
        )

    def test__settle(t) -> None:
        enter, save = Key('enter', '\r'), Key('ctrl+s', '\x13')
        after_break = Role.PASS_AFTER_BREAK
        for action, event, role, is_edited in (
            ('action_end_edit', enter, Role.END, True),
            ('edit', enter, Role.START, False),
            ('_send', save, Role.SEND, True),
            ('_send', save, Role.SEND, False),
        ):
            for next_role, writes, count in (
                (Role.PASS, False, 1),
                (Role.PASS, True, 1),
                (Role.DROP, False, 0),
                (after_break, False, 0),
                (Role.BREAK, False, 0),
            ):
                with t.subTest(
                    action, edits=is_edited, role=next_role, writes=writes
                ):
                    form, field = receiving_form(role), form_field()
                    # The methods of the class stand behind the mocks.
                    del form.action_send, form.action_end_after_wait
                    if action == '_send':
                        del form._send
                    form._rows[0].is_edited = is_edited
                    owner = form._rows if action == 'edit' else form
                    waits = create_autospec(getattr(owner, action))
                    setattr(owner, action, waits)
                    # This key waits, and the next one settles it.
                    form._receive(field, event)
                    before, is_held = waits.call_count, bool(form._held)
                    form._keys.role.return_value = next_role
                    form._session.writes = writes

                    form._receive(field, a_letter())

                    t.assertEqual((before, is_held), (0, True))
                    t.assertEqual(waits.call_count, count)


def used(form: Any) -> list[str]:
    """The name of each action that a key started."""
    return [name for name in ACTIONS if getattr(form, name).mock_calls]


class FormFieldTests(TestCase):
    """Unit tests for battodo.tui.form_field.FormField."""

    # A field asks its application for a style and for the selected text.
    @patch.object(FormField, 'app', Mock(spec=App))
    def test__cursor_cell(t) -> None:
        text = 'a\N{CJK UNIFIED IDEOGRAPH-4E00}b'
        field = FormField(Field('a field', '', '', text), sentinel.receive)
        for name, position, cells in (
            ('the start', 0, 0),
            ('behind a character of two cells', 2, 3),
            ('the end', 3, 4),
        ):
            with t.subTest(name):
                field.cursor_position = position

                ret = field._cursor_cell

                t.assertEqual(ret, Region(cells, 0, width=1, height=1))


class FormScrollTests(TestCase):
    """Unit tests for battodo.tui.form_box.FormScroll."""

    @patch.object(FormScroll, 'scrollable_content_region', Region(1, 3, 38, 5))
    @patch.object(FormScroll, 'scroll_to_region', autospec=True)
    @patch.object(FormScroll, 'query', autospec=True)
    def test_on_resize(t, query: Mock, scroll_to_region: Mock) -> None:
        box = Mock(spec=['reveal_cursor'])
        row = Mock(spec=['virtual_region'])
        line = Mock(spec=Widget)
        line.query_ancestor.return_value = row
        shown = {FormBox: [box], 'LineLabel:focus': [line]}
        query.side_effect = lambda _, selector: shown[selector]
        scroll = FormScroll()
        for label, height, expected in (
            ('a row that fits', 3, 3),
            ('a row higher than the form', 6, 5),
        ):
            with t.subTest(label):
                box.reveal_cursor.reset_mock()
                scroll_to_region.reset_mock()
                row.virtual_region = Region(0, 9, 38, height)

                scroll.on_resize()

                box.reveal_cursor.assert_called_once_with()
                scroll_to_region.assert_called_once_with(
                    scroll, Region(0, 9, 38, expected), animate=False
                )
