"""Tests of the methods of a form, without a running application."""

from collections.abc import Iterable
from functools import partial
from itertools import chain
from math import inf
from operator import attrgetter
from typing import Any
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, call, create_autospec, patch, sentinel

from textual.actions import parse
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
    Session,
)
from battodo.tui.key_path import SCREEN_ACTIONS, Role
from battodo.tui.line_key import _CHOICE_MOVES, _MOVES, _WAITING
from battodo.tui.tests.pinned_labels import pin_labels
from tests.pinned_keys import PINNED, pin_keys

# What the row says of keys that did nothing.
LOST = (
    'A key came during a write. Wait a moment, then type the last keys again.'
)
# The place in a form of each mark, and of each part of the path of a key, that
# a test sets or reads.
_MARKS = {
    'act_kept': '_gate._act_kept',
    'asked': '_question._action',
    'broken': '_key_path._line_break._place',
    'edit': '_key_path._mode._edit',
    'ends': '_key_path._line_break.is_possible',
    'follow_kept': '_gate.follow',
    'held': '_key_wait._held',
    'is_cut': '_key_wait.is_cut',
    'kept': '_gate._kept',
    'line_break': '_key_path._line_break',
    'line_hint': '_key_path._mode._line_hint',
    'line_key': '_key_path._mode._line_key',
    'navigate': '_key_path._mode._navigate',
    'note': '_gate._note',
    'note_stray': '_key_path.note_stray',
    'prompt': '_gate._prompt',
    'receive': '_gate.receive',
    'received': '_gate._received',
    'take': '_key_path.take',
    'takes_alone': '_gate._takes_alone',
    'to_stay': '_lost.is_in_write',
    'uncovers': '_lost._uncovers',
}


def form_screen(**parts: Any) -> FormScreen:
    """A form that no application shows. Its page has no field.

    Each of `parts` replaces an argument of the form.
    """
    block = Mock(spec=['title', 'entries'], title='', entries=())
    page = Mock(
        spec=FormPage, target=block, writer=block, fields=(), replaced=''
    )
    others = {
        name: getattr(sentinel, name)
        for name in ('session', 'below', 'note', 'drop')
    }
    return FormScreen(page, **others | parts)


def form_field() -> Mock:
    """The edited row of one line, with the cursor behind three characters."""
    return Mock(
        spec=[
            'has_lines',
            'has_choices',
            'selection',
            'put',
            'is_edited',
            'has_focus_within',
            'rest',
            'takes_letters',
            'refuse_letters',
            'takes',
        ],
        has_lines=False,
        has_choices=False,
        selection=(3, 3),
        is_edited=True,
        has_focus_within=True,
        takes_letters=False,
    )


def a_letter() -> Key:
    """A key that a field types."""
    return Key('a', 'a')


def mark(form: Any, name: str) -> Any:
    """The mark of `form` with this name in `_MARKS`."""
    return attrgetter(_MARKS[name])(form)


def set_mark(form: Any, name: str, value: object) -> None:
    """Set a mark of `form`. A mark that the form lacks raises an error."""
    mark(form, name)
    *owner, attribute = _MARKS[name].split('.')
    for part in owner:
        form = getattr(form, part)
    setattr(form, attribute, value)


class ActionTests(TestCase):
    """Contract tests for the actions of battodo.tui.forms.FormScreen.

    A key or a command finds its action by a text, so no type checker sees a
    wrong one.
    """

    def test_actions(t) -> None:
        table: Iterable[str]
        for label, table in (
            ('a key on a line', _MOVES.values()),
            ('a key on a choice', _CHOICE_MOVES.values()),
            ('a key that waits', chain.from_iterable(_WAITING.values())),
            ('a command', FormScreen._commands.values()),
            ('a binding', SCREEN_ACTIONS.values()),
            ('a key that no line got', ('next_field',)),
        ):
            for action in table:
                with t.subTest(label, action=action):
                    _, name, _ = parse(action)
                    method = getattr(FormScreen, f'action_{name}', None)

                    ret = callable(method)

                    t.assertIs(ret, True)


class PartsTests(TestCase):
    """Contract tests for the objects that a form shares with its key objects.

    An object of its own in one of them holds marks that the others never see.
    """

    def test__key_path(t) -> None:
        form: Any = form_screen()
        path = form._key_path
        for name, held, expected in (
            ('the screen', path._view, form),
            ('the keys', path._keys, form._keys),
            ('the keys of the lost ones', form._lost._keys, form._keys),
            (
                'the keys of the one that waits',
                form._key_wait._keys,
                form._keys,
            ),
            ('the keys of the help', form._help._keys, form._keys),
            ('the rows', path._rows, form._rows),
            ('the rows of the question', form._question._rows, form._rows),
            ('the last row', path._line, form._message_row),
            ('that of the question', form._question._line, form._message_row),
            ('the help', path._help, form._help),
            ('the command line', path._prompt, form._prompt),
            ('the session', path._session, form._session),
            ('the key that waits', path._key_wait, form._key_wait),
            ('the lost keys', path._lost, form._lost),
            ('the question of a leave', path._question, form._question),
        ):
            with t.subTest(name):
                t.assertIs(held, expected)

    def test__mode(t) -> None:
        form: Any = form_screen()
        path = form._key_path
        mode = path._mode
        for name, held, expected in (
            ('the screen', mode._view, form),
            ('the keys', mode._keys, form._keys),
            ('the rows', mode._rows, form._rows),
            ('the last row', mode._line, form._message_row),
            ('the key that waits', mode._key_wait, form._key_wait),
            ('the line break', mode._line_break, path._line_break),
        ):
            with t.subTest(name):
                t.assertIs(held, expected)

        with t.subTest('the call that keeps a stray key'):
            t.assertEqual(mode._keep_stray, path.keep_stray)

    def test__gate(t) -> None:
        form: Any = form_screen()
        gate = form._gate
        for name, held, expected in (
            ('the screen', gate._view, form),
            ('the path', gate._path, form._key_path),
            ('the keys', gate._keys, form._keys),
            ('the rows', gate._rows, form._rows),
            ('the last row', gate._line, form._message_row),
            ('the command line', gate._prompt, form._prompt),
            ('the session', gate._session, form._session),
            ('the key that waits', gate._key_wait, form._key_wait),
            ('the lost keys', gate._lost, form._lost),
            ('the question of a leave', gate._question, form._question),
            ('the call that keeps a key', gate._note, sentinel.note),
        ):
            with t.subTest(name):
                t.assertIs(held, expected)


def receiving_form(role: Role = Role.PASS) -> Any:
    """A form that shows a hint, and whose next key has this role.

    Mocks stand for the methods that need an application, and for
    `drop_question` and `LineBreak.meet`.
    """
    keys = Mock(spec=FormKeys, wait=0.05)
    keys.role.return_value = role
    keys.ends_wait.return_value = False
    keys.follows_missed.return_value = False
    # Each object of the form gets the same keys.
    with patch('battodo.tui.forms.FormKeys', autospec=True, return_value=keys):
        form: Any = form_screen(
            session=Mock(spec=Session, writes=False),
            note=Mock(spec=['__call__']),
            drop=Mock(spec=['__call__']),
        )
    # The form shows before every key.
    form._painted.time = -inf
    form._rows._rows = [form_field()]
    form._message_row.say('the last hint')
    for name in (
        'show',
        'copies',
        '_send',
        'drop_question',
        'quit',
        'action_leave',
        'action_send',
        'action_end_after_wait',
    ):
        setattr(form, name, create_autospec(getattr(form, name)))
    line_break = mark(form, 'line_break')
    line_break.meet = create_autospec(line_break.meet)
    form._question.gives_up = create_autospec(form._question.gives_up)
    form.copies.return_value = False
    # The page has no line of its own for a quit.
    form.page.leave.quit = ''
    return form


class SendTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._send."""

    def test__send(t) -> None:
        # The mark follows the last send, also a save after a `:w`.
        for name, stays in (('to stay', True), ('to leave', False)):
            with t.subTest(name):
                form = receiving_form()
                form._rows._rows = []
                form.page.filled.return_value = Mock(
                    spec=['lack', 'change', 'write'], lack=None
                )
                form.post_message = create_autospec(form.post_message)
                before: list[object] = []
                form.post_message.side_effect = partial(
                    note_marks, form, before
                )
                set_mark(form, 'to_stay', not stays)
                mark(form, 'kept').start('a line')

                FormScreen._send(form, stays=stays)

                t.assertIs(mark(form, 'to_stay'), stays)
                # No key acts behind a save that closes the form.
                t.assertIs(mark(form, 'kept').is_cut, not stays)
                # The marks stand before the program can begin the write.
                t.assertEqual(before, [(stays, not stays)])

        with t.subTest('no write begins'):
            # The keys that the last write lost still count.
            form = receiving_form()
            form._rows._rows = []
            form.page.filled.return_value = Mock(
                spec=['lack', 'change', 'write'], lack=None
            )
            form._session.begin.return_value = False
            set_mark(form, 'to_stay', True)
            form._lost.is_any = True

            FormScreen._send(form, stays=False)

            t.assertIs(mark(form, 'to_stay'), True)
            t.assertIs(form._lost.is_any, True)


def note_marks(form: Any, noted: list[object], *args: object) -> None:
    """Keep the marks of a write, as they stand at the message of it."""
    noted.append((mark(form, 'to_stay'), mark(form, 'kept').is_cut))


class ActKeptTests(IsolatedAsyncioTestCase):
    """Contract tests for battodo.tui.key_gate.KeyGate._act_kept."""

    @patch('battodo.tui.forms.FormScreen.is_active', True)
    async def test__act_kept(t) -> None:
        pin_keys(t)
        pin_labels(t)
        enter, letter = Key('enter', '\r'), a_letter()
        for name, event, asked, line_open, is_cut in (
            ('a letter', letter, '', False, False),
            ('a letter of a command', letter, '', True, False),
            ('an enter that runs a command', enter, '', False, False),
            ('an enter that asks for one more', enter, '', True, True),
            ('a key that asks', letter, 'leave', False, True),
        ):
            with t.subTest(name):
                form = receiving_form()
                take = create_autospec(mark(form, 'take'), return_value=False)
                set_mark(form, 'take', take)
                prompt = Mock(spec=mark(form, 'prompt'), is_open=line_open)
                set_mark(form, 'prompt', prompt)
                set_mark(form, 'asked', asked)
                mark(form, 'kept').start('a line')

                ret = await mark(form, 'act_kept')(event)

                t.assertIs(ret, True)
                take.assert_called_once_with(form._rows[0], event)
                t.assertEqual(
                    (mark(form, 'kept').is_cut, mark(form, 'asked')),
                    (is_cut, ''),
                )
                t.assertEqual(prompt.close.call_count, int(is_cut))
                said = LOST if is_cut else 'the last hint'
                t.assertEqual(form._message_row.line, said)

        with t.subTest('a write of a key before it'):
            form = receiving_form()
            take = create_autospec(mark(form, 'take'))
            set_mark(form, 'take', take)
            form._session.writes = True
            mark(form, 'kept').start('a line')

            ret = await mark(form, 'act_kept')(a_letter())

            t.assertIs(ret, False)
            take.assert_not_called()
            t.assertIs(mark(form, 'kept').is_cut, False)
            t.assertEqual(
                form._message_row.line,
                'A write runs. Your keys act after it, if the form stays open.',
            )


class FollowKeptTests(TestCase):
    """Contract tests for battodo.tui.key_gate.KeyGate.follow."""

    def test_follow(t) -> None:
        for name, to_stay, is_any, said in (
            ('a lost key, and the form was to stay', True, True, LOST),
            ('no lost key', True, False, 'the last hint'),
            ('a save that closes the form', False, True, 'the last hint'),
        ):
            with t.subTest(name):
                form = receiving_form()
                set_mark(form, 'to_stay', to_stay)
                form._lost.is_any = is_any

                mark(form, 'follow_kept')(acts=False)

                t.assertEqual(form._message_row.line, said)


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
                set_mark(form, 'to_stay', True)

                form._send_by_command(stays=True)

                t.assertEqual(form.action_send.mock_calls, sent)
                t.assertEqual(form._wait_for_paint.mock_calls, painted)
                t.assertIs(mark(form, 'to_stay'), to_stay)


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
        set_mark(form, 'uncovers', True)

        form._wait_for_paint()

        t.assertIs(mark(form, 'uncovers'), False)
        form.call_after_refresh.assert_called_once()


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
    'action_command',
    'action_help',
    'action_next_choice',
    'action_previous_choice',
)


class LineTests(TestCase):
    """Contract tests for battodo.tui.form_mode.FormMode, a key on a line."""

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
            ('colon', ':', Role.PASS, 'action_command'),
            ('question_mark', '?', Role.PASS, 'action_help'),
        ):
            with t.subTest('a key with an action', key=name):
                form = line_form()

                ret = mark(form, 'navigate')(Key(name, character), role)

                t.assertIs(ret, False)
                t.assertEqual(used(form), [action])
                t.assertIsNone(mark(form, 'broken'))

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

                ret = mark(form, 'navigate')(event, role)

                t.assertIs(ret, goes_on)
                t.assertEqual(used(form), [])

        # Only a line with a choice takes the keys of a choice.
        for name, character, action in (
            ('right', None, 'action_next_choice'),
            ('l', 'l', 'action_next_choice'),
            ('left', None, 'action_previous_choice'),
            ('h', 'h', 'action_previous_choice'),
        ):
            for has_choice, actions, goes_on in (
                (True, [action], False),
                (False, [], character is None),
            ):
                with t.subTest('a choice', key=name, has_choice=has_choice):
                    form = line_form(has_choice=has_choice)

                    ret = mark(form, 'navigate')(
                        Key(name, character), Role.PASS
                    )

                    t.assertIs(ret, goes_on)
                    t.assertEqual(used(form), actions)

        # The form shows the hint of the key, and notes a text that did nothing.
        save, again = Key('ctrl+s', '\x13'), 'save again: ctrl+s'
        for label, event, role, hint, is_noted in (
            ('a letter', a_letter(), Role.PASS, EDIT_FIRST, True),
            ('undo in a text', Key('u', 'u'), Role.BREAK, EDIT_FIRST, True),
            ('a save in a text', save, Role.BREAK, again, False),
            ('a move', Key('j', 'j'), Role.PASS, '', False),
            ('the help', Key('question_mark', '?'), Role.PASS, '', True),
        ):
            with t.subTest('hint', event=label):
                form = line_form()
                form._message_row.say('the last hint')
                note_stray = create_autospec(mark(form, 'note_stray'))
                set_mark(form, 'note_stray', note_stray)

                mark(form, 'navigate')(event, role)

                t.assertEqual(form._message_row.line, hint)
                noted = [call(event.time)] if is_noted else []
                t.assertEqual(note_stray.mock_calls, noted)

        # A key in two rows of the table starts both actions, in this order.
        save_and_last = ['action_send', 'action_last_line']
        for keys, event, role, expected in (
            (
                {'down': ('l',)},
                Key('l', 'l'),
                Role.PASS,
                ['action_next_field', 'action_next_choice'],
            ),
            ({'last': ('ctrl+s',)}, save, Role.SEND, save_and_last),
        ):
            with t.subTest('a key of two actions', keys=keys):
                pin_keys(t, {**PINNED, **keys})
                form = line_form(has_choice=True)
                order: list[str] = []
                for action in expected:
                    started = partial(order.append, action)
                    getattr(form, action).side_effect = started

                mark(form, 'navigate')(event, role)

                t.assertEqual(order, expected)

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

                ret = line_hint(form, event, role)

                t.assertEqual(ret, expected)

        choose = 'Press right or left to choose. ctrl+s saves.'
        for label, event, role, expected in (
            ('a letter', a_letter(), Role.PASS, choose),
            ('a letter in a paste', Key('u', 'u'), Role.BREAK, choose),
            ('a key that edits a line', Key('e', 'e'), Role.START, choose),
            ('a marked paste', Paste('text'), Role.PASS, choose),
            ('a key that chooses', Key('l', 'l'), Role.PASS, ''),
        ):
            with t.subTest('a line with a choice', event=label):
                form = line_form(has_choice=True)

                ret = line_hint(form, event, role)

                t.assertEqual(ret, expected)

        cut = (
            'The command did not run: a key came too soon. Press : to type it '
            'again.'
        )
        with t.subTest('a key that stops a command'):
            form = line_form()
            set_mark(form, 'is_cut', True)

            ret = line_hint(form, Key('j', 'j'), Role.PASS)

            t.assertEqual(ret, cut)

        # A letter that does nothing leaves two lines on the last row.
        edits = Key('e', 'e')
        for label, shown, event, role, expected in (
            ('a letter, an undo', 'undone', a_letter(), Role.PASS, 'undone'),
            ('a letter, a cut command', cut, a_letter(), Role.PASS, cut),
            ('a letter, a hint', 'a hint', a_letter(), Role.PASS, choose),
            ('a paste, an undo', 'undone', Paste('text'), Role.PASS, choose),
            ('an edit, an undo', 'undone', edits, Role.START, choose),
        ):
            with t.subTest('a line that shows', event=label):
                form = line_form(has_choice=True)
                form._rows.step_line = 'undone'
                form._message_row.say(shown)

                ret = line_hint(form, event, role)

                t.assertEqual(ret, expected)


def line_form(*, has_choice: bool = False) -> Any:
    """A form on a line, with mocks for what a key can do there."""
    form: Any = form_screen()
    if has_choice:
        row = Mock(spec=['has_choices', 'has_focus_within'])
        form._rows._rows = [row]
    set_mark(form, 'broken', (form_field(), (3, 3)))
    form.page.save_again.side_effect = 'save again: {}'.format
    for name in ACTIONS:
        setattr(form, name, create_autospec(getattr(form, name)))
    return form


def line_hint(form: Any, event: Key | Paste, role: Role) -> str:
    """What the form says of a key or a paste on a line."""
    key = mark(form, 'line_key')(event, role)
    return str(mark(form, 'line_hint')(key))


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
