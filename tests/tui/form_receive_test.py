"""Tests of a key that a form gets, without a running application."""

from asyncio import TimerHandle
from functools import partial
from math import inf
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, PropertyMock, call, create_autospec, patch

from textual.events import Key, Paste

from battodo.tui.form_event import KeyEvent, PasteEvent
from battodo.tui.form_field import FormRow
from battodo.tui.form_page import Field
from battodo.tui.forms import FormScreen
from battodo.tui.held_key import HeldKey
from battodo.tui.key_path import Role
from battodo.tui.tests.pinned_labels import pin_labels
from tests.pinned_keys import PINNED, pin_keys
from tests.tui.form_screen_test import (
    LOST,
    a_letter,
    form_field,
    mark,
    receiving_form,
    set_mark,
)


def held() -> Any:
    """The timer and the action of a key that waits."""
    return HeldKey(Mock(spec=TimerHandle), Mock(spec=['__call__']))


class ReceiveTests(TestCase):
    """Contract tests for battodo.tui.key_gate.KeyGate.receive."""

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

    def test_receive(t) -> None:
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

                mark(form, 'receive')(form_field(), event)

                t.assertEqual(list(mark(form, 'received')), received)
                t.assertEqual(mark(form, 'note').mock_calls, calls)

        with t.subTest('two keys that arrive together'):
            form, second = receiving_form(), a_letter()

            for event in (letter, second):
                mark(form, 'receive')(form_field(), event)

            t.assertEqual(set(mark(form, 'received')), {letter, second})
            t.assertEqual(len(mark(form, 'received')), 2)

        # The role depends on the name, the time and the field.
        for name, event, lines in (
            ('a', letter, False),
            ('a', letter, True),
            ('paste', paste, False),
        ):
            with t.subTest('role', name=name, lines=lines):
                form, field = receiving_form(), form_field()
                field.has_lines = lines

                mark(form, 'receive')(field, event)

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
                set_mark(form, 'asked', asked)
                form.copies.return_value = copied

                mark(form, 'receive')(form_field(), event)

                form._keys.role.assert_called_once_with(
                    event.key, event.time, edits=True, lines=False, once=once
                )

        # The place of the focus is the mode.
        for name, is_edited, used, unused in (
            ('in a field', True, 'edit', 'navigate'),
            ('on a line', False, 'navigate', 'edit'),
        ):
            for goes_on in (True, False):
                with t.subTest(name, goes_on=goes_on):
                    form = receiving_form()
                    form._rows[0].is_edited = is_edited
                    for method in (used, unused):
                        mode = create_autospec(mark(form, method))
                        mode.return_value = goes_on
                        set_mark(form, method, mode)

                    ret = mark(form, 'receive')(form_field(), letter)

                    t.assertIs(ret, goes_on)
                    t.assertEqual(mark(form, used).call_count, 1)
                    mark(form, unused).assert_not_called()

        with t.subTest('a letter that a line gets after its edit started'):
            form, field = receiving_form(), form_field()
            (line,) = form._rows
            line.is_edited = False
            start = Mock(spec=[], side_effect=lambda: started(line))
            timer = Mock(spec=TimerHandle)
            set_mark(form, 'held', HeldKey(timer, start))

            ret = mark(form, 'receive')(field, letter)

            t.assertIs(ret, True)
            t.assertEqual(form._message_row.line, '')
            # The row, and not the form, puts the letter in the field.
            field.put.assert_not_called()

        with t.subTest('a paste of a line, behind the edit of another one'):
            form, field = receiving_form(), form_field()
            field.is_edited = False

            ret = mark(form, 'receive')(field, paste)

            t.assertIs(ret, False)
            t.assertEqual(field.put.mock_calls, [])

        # Only a key that quits can copy.
        with t.subTest('a key that does not quit copies nothing'):
            form = receiving_form()

            mark(form, 'receive')(form_field(), letter)

            form.copies.assert_not_called()

        with t.subTest('a key that can copy'):
            form, field = receiving_form(), form_field()

            mark(form, 'receive')(field, ctrl_c)

            form.copies.assert_called_once_with('ctrl+c', field)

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
                set_mark(form, 'asked', 'quit')
                form.copies.return_value = copied
                form._rows[0].is_edited = edits

                mark(form, 'receive')(form_field(), event)

                t.assertEqual(mark(form, 'asked'), asked)

        # More text shows that the key of a held save was a line break.
        for role in (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE):
            for ends in (True, False):
                with t.subTest('a held save of a paste', role=role, ends=ends):
                    form, field = receiving_form(role), form_field()
                    pair = timer, action = held()
                    set_mark(form, 'held', pair)
                    set_mark(form, 'ends', ends)
                    set_mark(form, 'broken', (field, (1, 1)))

                    mark(form, 'receive')(field, letter)

                    timer.cancel.assert_called_once_with()
                    t.assertIsNone(mark(form, 'held'))
                    broken = (field, (3, 3)) if ends else None
                    t.assertEqual(mark(form, 'broken'), broken)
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
                pair = timer, action = held()
                set_mark(form, 'held', pair)

                mark(form, 'receive')(form_field(), letter)

                t.assertEqual(action.call_count, count)
                t.assertEqual(timer.cancel.call_count, count)
                left = None if count else pair
                t.assertIs(mark(form, 'held'), left)

        for role in Role:
            with t.subTest('no held save', role=role):
                form, field = receiving_form(role), form_field()
                set_mark(form, 'broken', (field, (1, 1)))

                mark(form, 'receive')(field, letter)

                t.assertIsNone(mark(form, 'held'))
                t.assertEqual(mark(form, 'broken'), (field, (1, 1)))

        # During a write, the form takes only a key that quits.
        for name, event, role, expected in (
            ('a letter during a write', letter, Role.PASS, False),
            ('a key that quits during a write', ctrl_c, Role.PASS, True),
            ('its repeat during a write', ctrl_c, Role.DROP, True),
        ):
            with t.subTest(name):
                form = receiving_form(role)
                form._session.writes = True

                ret = mark(form, 'receive')(form_field(), event)

                t.assertIs(ret, expected)
                mark(form, 'line_break').meet.assert_not_called()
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
                set_mark(form, 'asked', asked)
                form._message_row.say = Mock(spec=form._message_row.say)

                ret = mark(form, 'receive')(form_field(), event)

                t.assertIs(ret, False)
                t.assertEqual(form._message_row.say.mock_calls, said)
                mark(form, 'line_break').meet.assert_not_called()

        # A save key that is too early keeps only a line about another key.
        wait = 'Wait 1 second without a key, then press ctrl+s again.'
        for name, line, hint in (
            ('an empty row', '', wait),
            ('the line of an undo', 'undone', wait),
            ('another line', 'the last hint', 'the last hint'),
        ):
            with t.subTest('a dropped save', over=name):
                form = receiving_form(Role.DROP)
                form._rows.step_line = 'undone'
                form._message_row.say(line)

                mark(form, 'receive')(form_field(), save)

                t.assertEqual(form._message_row.line, hint)

        # A line break waits, and its space comes before the next text.
        for name, event, ends in (
            ('a key that can be a line break', enter, True),
            ('a key of `save`', Key('ctrl+s', '\x13'), False),
        ):
            with t.subTest(name):
                form, field = receiving_form(Role.BREAK), form_field()
                # The method of the class stands behind the mock.
                del mark(form, 'line_break').meet
                set_mark(form, 'ends', not ends)

                mark(form, 'receive')(field, event)

                broken = (field, (3, 3)) if ends else None
                t.assertIs(mark(form, 'ends'), ends)
                t.assertEqual(mark(form, 'broken'), broken)

        with t.subTest('a paste behind a line break'):
            form, field = receiving_form(), form_field()
            del mark(form, 'line_break').meet
            set_mark(form, 'broken', (field, (3, 3)))

            mark(form, 'receive')(field, paste)

            t.assertIsNone(mark(form, 'broken'))
            t.assertEqual(field.put.mock_calls, [call(' '), call('text')])

        with t.subTest('a key that ends an edit at once'):
            form = receiving_form()

            ret = mark(form, 'receive')(form_field(), escape)

            t.assertIs(ret, False)
            form._rows[0].rest.assert_called_once_with()
            form.action_leave.assert_not_called()
            t.assertEqual(form._message_row.line, '')

        # A key that quits keeps the hint, and the program does not get it.
        for gives_up in (True, False):
            with t.subTest('a key that quits', gives_up=gives_up):
                form = receiving_form()
                form._question.gives_up.return_value = gives_up
                set_mark(form, 'broken', (form_field(), (3, 3)))

                ret = mark(form, 'receive')(form_field(), ctrl_c)

                t.assertIs(ret, False)
                t.assertEqual(form.quit.call_count, int(gives_up))
                t.assertIsNone(mark(form, 'broken'))
                form._question.gives_up.assert_called_once_with(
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
                form.page.save_again.return_value = again

                mark(form, 'receive')(field, event)

                t.assertEqual(form._message_row.line, hint)
                t.assertEqual(form.page.save_again.mock_calls, calls)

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

                mark(form, 'receive')(field, event)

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
                form.copies.return_value = copied

                ret = mark(form, 'receive')(form_field(), event)

                t.assertIs(ret, expected)
                form._question.gives_up.assert_not_called()

        # A key for another screen, or older than the form, does nothing.
        for name, is_active, shown_at in (
            ('another screen is active', False, -inf),
            ('the key is older than the screen', True, inf),
        ):
            with t.subTest(name):
                t.is_active.return_value = is_active
                form = receiving_form()
                form._painted.time = shown_at

                ret = mark(form, 'receive')(form_field(), letter)

                t.assertIs(ret, False)
                t.assertEqual(list(mark(form, 'received')), [letter])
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
                form._painted.time = shown_at
                set_mark(form, 'to_stay', to_stay)

                mark(form, 'receive')(form_field(), letter)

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

                mark(form, 'receive')(form_field(), letter)

                t.assertEqual(
                    form._keys.note_stray.mock_calls, [call(letter.time)]
                )

        with t.subTest('a save soon after a text'):
            form, field = receiving_form(Role.AGAIN), form_field()

            ret = mark(form, 'receive')(field, save)

            t.assertIs(ret, False)
            t.assertEqual(
                form._message_row.line,
                'A text came just before. Press ctrl+s again to save.',
            )
            mark(form, 'line_break').meet.assert_called_once_with(
                field, 'ctrl+s', Role.AGAIN, is_text=False
            )
            form.drop_question.assert_called_once_with()

        # The question of a save goes when its key cannot answer it.
        for name, event, role, count in (
            ('a save in a paste', save, Role.BREAK, 1),
            ('an enter in a paste', enter, Role.BREAK, 0),
            ('a save that sends', save, Role.SEND, 0),
        ):
            with t.subTest('question', key=name):
                form = receiving_form(role)

                mark(form, 'receive')(form_field(), event)

                t.assertEqual(form.drop_question.call_count, count)

        with t.subTest('question', key='a save right after a missed key'):
            form = receiving_form(Role.BREAK)
            form._keys.follows_missed.return_value = True

            mark(form, 'receive')(form_field(), save)

            form.drop_question.assert_called_once_with()

        with t.subTest('a key that quits before the form shows'):
            form = receiving_form()
            form._painted.time = inf

            ret = mark(form, 'receive')(form_field(), ctrl_c)

            t.assertIs(ret, False)
            form.quit.assert_not_called()

        with t.subTest('a key that quits right after a lost one'):
            form = receiving_form()
            form._keys.follows_missed.return_value = True

            mark(form, 'receive')(form_field(), ctrl_c)

            form.quit.assert_called_once_with()

        # The key that waited acts first, and the form is gone or covered then.
        for name, event, shows, shown_at, quits in (
            ('a close, then a letter', letter, False, -inf, 0),
            ('a close, then a quit', ctrl_c, False, -inf, 1),
            ('rows that show later', letter, True, inf, 0),
        ):
            with t.subTest(name):
                t.is_active.return_value = True
                form = receiving_form()
                act = Mock(
                    spec=[],
                    side_effect=partial(
                        changed, form, t.is_active, shows, shown_at
                    ),
                )
                set_mark(form, 'held', HeldKey(Mock(spec=TimerHandle), act))

                ret = mark(form, 'receive')(form_field(), event)

                t.assertIs(ret, False)
                act.assert_called_once_with()
                t.assertEqual(form.quit.call_count, quits)
                form._question.gives_up.assert_not_called()

        with t.subTest('a paste in an open command line'):
            form = receiving_form()
            form._prompt.is_open = True
            form._prompt.close = create_autospec(form._prompt.close)

            ret = mark(form, 'receive')(form_field(), paste)

            t.assertIs(ret, False)
            form._prompt.close.assert_called_once_with()
            t.assertEqual(form._keys.note_stray.mock_calls, [call(paste.time)])

        # No action takes a tab, and `previous_field` keeps its shift+tab.
        pin_keys(t, {**PINNED, 'next_field': ('ctrl+n',)})

        # Textual would move the focus by a tab that starts no action.
        for key, expected in (
            (Key('tab', '\t'), False),
            (Key('shift+tab', None), True),
        ):
            with t.subTest('tab', key=key.key):
                form = receiving_form()

                ret = mark(form, 'receive')(form_field(), key)

                t.assertIs(ret, expected)

    def test_edit_of_another_line(t) -> None:
        # The event came to its line before a key, or a click, began the edit.
        letter, backspace = a_letter(), Key('backspace', '\x7f')
        space = Key('space', ' ')
        for name, event, role, by_key, calls in (
            ('a letter', letter, Role.PASS, True, [call('a')]),
            ('a space', space, Role.PASS, True, [call(' ')]),
            ('a role that ends a line', letter, Role.BREAK, True, []),
            ('a letter before a click', letter, Role.PASS, False, []),
            ('no letter', backspace, Role.PASS, True, []),
            ('a paste', Paste('text'), Role.PASS, True, []),
        ):
            with t.subTest(name, by_key=by_key):
                form, line = receiving_form(role), form_field()
                line.is_edited = False
                form._rows[0].takes_letters = by_key

                ret = mark(form, 'receive')(line, event)

                t.assertIs(ret, False)
                t.assertEqual(form._rows[0].put.mock_calls, calls)
                line.put.assert_not_called()
                t.assertEqual(
                    form._rows[0].refuse_letters.call_count,
                    name in ('no letter', 'a paste'),
                )

    def test__takes_alone(t) -> None:
        # A field that has the focus types the key of the command line.
        for name, is_edited, expected in (
            ('on a line', False, True),
            ('in a field', True, False),
        ):
            with t.subTest(name):
                form = receiving_form()
                form._rows[0].is_edited = is_edited

                ret = mark(form, 'takes_alone')(Key('colon', ':'))

                t.assertIs(ret, expected)


def changed(
    form: Any, is_active: PropertyMock, shows: bool, shown_at: float
) -> None:
    """Close or cover `form`, as the key that waited can do."""
    is_active.return_value = shows
    form._painted.time = shown_at


def started(line: Mock) -> None:
    """Put the focus in the field of `line`."""
    line.is_edited = True


class SettleTests(TestCase):
    """Contract tests for battodo.tui.key_path.KeyPath._settle."""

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
                    mark(form, 'receive')(field, event)
                    before = waits.call_count
                    is_held = mark(form, 'held') is not None
                    form._keys.role.return_value = next_role
                    form._session.writes = writes

                    mark(form, 'receive')(field, a_letter())

                    t.assertEqual((before, is_held), (0, True))
                    t.assertEqual(waits.call_count, count)


class WriteTests(TestCase):
    """Contract tests for a key that comes to a form during its write."""

    def setUp(t) -> None:
        pin_keys(t)
        pin_labels(t)

    @patch('battodo.tui.forms.FormScreen.is_active', True)
    def test_quit(t) -> None:
        # No key waits before the quit, so the program ends after the write.
        form, ctrl_c = receiving_form(), Key('ctrl+c', '\x03')
        form._session.writes = True
        mark(form, 'kept').start('a line')

        ret = mark(form, 'receive')(form_field(), ctrl_c)

        t.assertIs(ret, True)
        t.assertIs(mark(form, 'kept').is_open, False)

    def test_cut(t) -> None:
        # The form says at once that the keys are lost.
        form = receiving_form()
        first, second = a_letter(), Key('b', 'b')
        first.time, second.time = 8.0, 8.0
        mark(form, 'kept').start('a line')

        for event in (first, second):
            mark(form, 'receive')(form_field(), event)

        t.assertIs(mark(form, 'kept').is_open, False)
        t.assertEqual(form._message_row.line, LOST)

    @patch('battodo.tui.forms.FormScreen.focused', 'another line')
    def test_focus(t) -> None:
        form = receiving_form()
        form._rows._rows = []
        mark(form, 'kept').start('a line')
        mark(form, 'kept').add(a_letter())

        form.watch_focused()

        t.assertIs(mark(form, 'kept').is_open, False)
        t.assertEqual(form._message_row.line, LOST)

    @patch('battodo.tui.forms.FormScreen.is_active', True)
    def test_end_of_wait(t) -> None:
        # A paste and a quit do what waits later, on the path of the key.
        letter = a_letter()
        for label, event, asked in (
            ('a letter', letter, [call(letter.time)]),
            ('a paste', Paste('text'), []),
            ('a key that quits', Key('ctrl+c', '\x03'), []),
        ):
            with t.subTest(label):
                form = receiving_form()

                mark(form, 'receive')(form_field(), event)

                t.assertEqual(form._keys.ends_wait.mock_calls, asked)


class AloneTests(TestCase):
    """Contract tests for an event that no row of a form got."""

    def setUp(t) -> None:
        pin_keys(t)
        pin_labels(t)

    def test_on_key(t) -> None:
        for label, shown_at, count in (
            ('the form shows', -inf, 1),
            ('the key is older than the form', inf, 0),
        ):
            with t.subTest('a letter without a focus', key=label):
                form = receiving_form()
                form._painted.time = shown_at
                next_field = create_autospec(form.action_next_field)
                form.action_next_field = next_field

                form.on_key(a_letter())

                t.assertEqual(next_field.call_count, count)

    def test_on_paste(t) -> None:
        for is_open, count in ((True, 1), (False, 0)):
            with t.subTest('a command line', is_open=is_open):
                form = receiving_form()
                form._prompt.is_open = is_open

                form.on_paste(Paste('text'))

                t.assertEqual(form._rows[0].takes.call_count, count)


class EventTests(TestCase):
    """Contract tests for the protocols of battodo.tui.form_event."""

    def test_protocols(t) -> None:
        # Each guard of a form asks for one of the two.
        for event, expected in (
            (a_letter(), (True, False)),
            (Paste('text'), (False, True)),
        ):
            with t.subTest(type(event).__name__):
                ret = tuple(
                    isinstance(event, kind) for kind in (KeyEvent, PasteEvent)
                )

                t.assertEqual(ret, expected)


class RowTests(TestCase):
    """Unit tests for battodo.tui.form_field.FormRow."""

    def test_takes_letters(t) -> None:
        screen = Mock(spec=['set_focus'])
        t.enterContext(
            patch.object(
                FormRow,
                'screen',
                new_callable=PropertyMock,
                return_value=screen,
            )
        )
        # The text of a field needs an application.
        t.enterContext(patch.object(FormRow, 'put', autospec=True))
        for name, keys, moves, expected in (
            ('a key starts the edit', (), False, True),
            ('a letter comes after it', (a_letter(),), False, True),
            ('another key comes after it', (Key('left', None),), False, False),
            ('the focus moves', (), True, False),
        ):
            with t.subTest(name):
                row = FormRow(Field('title', 'Title', '', ''), receive)
                row.edit()
                for key in keys:
                    row._takes_on_line(key)
                if moves:
                    row.note_focus()

                ret = row.takes_letters

                t.assertIs(ret, expected)

        with t.subTest('a key before the letter did nothing'):
            row = FormRow(Field('title', 'Title', '', ''), receive)
            row.edit()

            row.refuse_letters()

            t.assertIs(row.takes_letters, False)

        with t.subTest('no key started an edit'):
            row = FormRow(Field('title', 'Title', '', ''), receive)

            ret = row.takes_letters

            t.assertIs(ret, False)


def receive(row: FormRow, event: Key | Paste) -> bool:
    """Let each key go on, as the form does for a letter."""
    return True
