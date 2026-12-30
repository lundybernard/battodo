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
    _ACTIONS,
    FormKeys,
    FormPage,
    FormScreen,
    Role,
    Session,
)
from battodo.tui.line_key import _CHOICE_MOVES, _MOVES, _WAITING
from battodo.tui.tests.pinned_labels import pin_labels
from tests.pinned_keys import PINNED, pin_keys

# What the row says of keys that did nothing.
LOST = (
    'A key came during a write. Wait a moment, then type the last keys again.'
)
# The place in a form of each mark that a test sets or reads.
_MARKS = {
    'asked': '_asked',
    'broken': '_broken',
    'ends': '_ends',
    'to_stay': '_sent_to_stay',
    'uncovers': '_uncovers',
}


def form_screen() -> FormScreen:
    """A form that no application shows. Its page has no field."""
    block = Mock(spec=['title', 'entries'], title='', entries=())
    return FormScreen(
        Mock(
            spec=FormPage, target=block, writer=block, fields=(), replaced=''
        ),
        session=sentinel.session,
        below=sentinel.below,
        note=sentinel.note,
        drop=sentinel.drop,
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
            'has_focus_within',
            'rest',
            'takes_letters',
            'refuse_letters',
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
            ('a binding', _ACTIONS.values()),
        ):
            for action in table:
                with t.subTest(label, action=action):
                    _, name, _ = parse(action)
                    method = getattr(FormScreen, f'action_{name}', None)

                    ret = callable(method)

                    t.assertIs(ret, True)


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
    form._painted.time = -inf
    form._rows._rows = [form_field()]
    form._message_row.say('the last hint')
    form._note = Mock(spec=['__call__'])
    form._drop = Mock(spec=['__call__'])
    form._page = Mock(spec=FormPage)
    form._session = Mock(spec=Session, writes=False)
    form._keys = Mock(spec=FormKeys)
    form._keys.role.return_value = role
    form._keys.ends_wait.return_value = False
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
                set_mark(form, 'to_stay', not stays)
                form._kept.start('a line')

                FormScreen._send(form, stays=stays)

                t.assertIs(mark(form, 'to_stay'), stays)
                # No key acts behind a save that closes the form.
                t.assertIs(form._kept.is_cut, not stays)
                form.post_message.assert_called_once()


class ActKeptTests(IsolatedAsyncioTestCase):
    """Unit tests for battodo.tui.forms.FormScreen._act_kept."""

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
                form._take = create_autospec(form._take, return_value=False)
                form._prompt = Mock(spec=form._prompt, is_open=line_open)
                set_mark(form, 'asked', asked)
                form._kept.start('a line')

                ret = await form._act_kept(event)

                t.assertIs(ret, True)
                form._take.assert_called_once_with(form._rows[0], event)
                t.assertEqual(
                    (form._kept.is_cut, mark(form, 'asked')), (is_cut, '')
                )
                t.assertEqual(form._prompt.close.call_count, int(is_cut))
                said = LOST if is_cut else 'the last hint'
                t.assertEqual(form._message_row.line, said)

        with t.subTest('a write of a key before it'):
            form = receiving_form()
            form._take = create_autospec(form._take)
            form._session.writes = True
            form._kept.start('a line')

            ret = await form._act_kept(a_letter())

            t.assertIs(ret, False)
            form._take.assert_not_called()
            t.assertIs(form._kept.is_cut, False)
            t.assertEqual(
                form._message_row.line,
                'A write runs. Your keys act after it, if the form stays open.',
            )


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
            ('colon', ':', Role.PASS, 'action_command'),
            ('question_mark', '?', Role.PASS, 'action_help'),
        ):
            with t.subTest('a key with an action', key=name):
                form = line_form()

                ret = form._navigate(Key(name, character), role)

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

                ret = form._navigate(event, role)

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

                    ret = form._navigate(Key(name, character), Role.PASS)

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
                form.note_stray = create_autospec(form.note_stray)

                form._navigate(event, role)

                t.assertEqual(form._message_row.line, hint)
                noted = [call(event.time)] if is_noted else []
                t.assertEqual(form.note_stray.mock_calls, noted)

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

                form._navigate(event, role)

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

                ret = form._line_hint(form._line_key(event, role))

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

                ret = form._line_hint(form._line_key(event, role))

                t.assertEqual(ret, expected)

        cut = (
            'The command did not run: a key came too soon. Press : to type it '
            'again.'
        )
        with t.subTest('a key that stops a command'):
            form = line_form()
            form._key_wait.is_cut = True
            key = form._line_key(Key('j', 'j'), Role.PASS)

            ret = form._line_hint(key)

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

                ret = form._line_hint(form._line_key(event, role))

                t.assertEqual(ret, expected)


def line_form(*, has_choice: bool = False) -> Any:
    """A form on a line, with mocks for what a key can do there."""
    form: Any = form_screen()
    if has_choice:
        row = Mock(spec=['has_choices', 'has_focus_within'])
        form._rows._rows = [row]
    set_mark(form, 'broken', (form_field(), (3, 3)))
    form._page.save_again.side_effect = 'save again: {}'.format
    for name in ACTIONS:
        setattr(form, name, create_autospec(getattr(form, name)))
    return form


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
