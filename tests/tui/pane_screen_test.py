"""Tests of the screen of a pane, without a running application.

A row or an action is a text in the table of a pane, so no type checker sees a
wrong one.
"""

from math import inf
from typing import get_args
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, PropertyMock, call, patch, sentinel

from textual.actions import parse
from textual.binding import Binding

from battodo.tui.app import TodoApp
from battodo.tui.closing import Closing
from battodo.tui.help_page import HelpPage
from battodo.tui.help_pane import HelpPane
from battodo.tui.history_pane import HistoryPane
from battodo.tui.line_list import LineList
from battodo.tui.line_pane import HomePane, ListPane
from battodo.tui.models import TaskKey
from battodo.tui.outcome import Outcome
from battodo.tui.page_message import Request, Ticked
from battodo.tui.pane_screen import _COMMANDS, PaneScreen, _Pane
from battodo.tui.session import Session
from battodo.tui.task_page import Block
from battodo.tui.task_pane import TaskPane
from battodo.tui.tests.pinned_labels import pin_labels

from .closes import key_at

TARGETS = {'app': TodoApp, 'screen': PaneScreen}


class PaneScreenTests(TestCase):
    """Contract tests for battodo.tui.pane_screen.PaneScreen."""

    def setUp(t) -> None:
        t.session = session = Mock(spec=Session)
        t.panes = (
            HomePane(session),
            ListPane(session, 'a-list'),
            HistoryPane(session, 'ab12cd', is_subtask=False),
            HelpPane(session, HelpPage('task', (), str), Block('', ())),
            TaskPane(session, TaskKey('a-list', 'ab12cd', None, 0)),
        )

    def test__panes(t) -> None:
        ret = {type(pane) for pane in t.panes}
        t.assertEqual(ret, set(get_args(_Pane)))

    def test_asks_and_stays(t) -> None:
        screens = [PaneScreen(t.session, pane) for pane in t.panes]

        ret = {each.kind: (each.asks, each.stays) for each in screens}

        t.assertEqual(
            ret,
            {
                'home': (True, True),
                'list': (True, True),
                'history': (False, False),
                'help': (False, False),
                'task': (True, False),
            },
        )

    def test_tick_opens_form(t) -> None:
        screens = [PaneScreen(t.session, pane) for pane in t.panes]

        ret = [each.kind for each in screens if each.tick_opens_form]

        t.assertEqual(ret, ['home', 'list'])

    def test_actions(t) -> None:
        bound = {
            each.id for each in PaneScreen.BINDINGS if type(each) is Binding
        }
        for pane in t.panes:
            for row, action in pane.actions.items():
                with t.subTest(pane.kind, row=row):
                    t.assertIn(row, bound)
                    if isinstance(action, str):
                        target, name, _ = parse(action)
                        owner = TARGETS.get(target, pane)
                        ret = hasattr(owner, f'action_{name}')
                        t.assertIs(ret, True)

    def test__commands(t) -> None:
        # The program runs a command, so each action names its target.
        for pane in t.panes:
            for row, action in {**_COMMANDS, **pane.commands}.items():
                with t.subTest(pane.kind, row=row):
                    target, name, _ = parse(action)
                    ret = hasattr(TARGETS[target], f'action_{name}')
                    t.assertIs(ret, True)

    @patch('battodo.tui.pane_screen.CommandLine', autospec=True)
    def test_take_over(t, command_line: Mock) -> None:
        page, screen = (PaneScreen(t.session, pane) for pane in t.panes[:2])
        page.action_command()
        page.take_command(key_at(1.0, 'q'), runs=True)

        screen.take_over(page)
        first = screen.take_command(key_at(2.0, 'enter'), runs=True)
        still_open = screen.is_commanding
        second = screen.take_command(key_at(3.0, 'enter'), runs=True)

        t.assertEqual((page.is_commanding, screen.typed), (False, 'q'))
        t.assertEqual((first, still_open), ('', True))
        t.assertEqual(second, 'app.quit')


SRC = 'battodo.tui.pane_screen'


@patch(f'{SRC}.PaneScreen.post_message', autospec=True)
class PaneScreenMemberTests(IsolatedAsyncioTestCase):
    """Unit tests for battodo.tui.pane_screen.PaneScreen."""

    def setUp(t) -> None:
        pin_labels(t)
        t.message_row = t.enterContext(
            patch(f'{SRC}.MessageRow', autospec=True)
        ).return_value
        t.session = Mock(spec=Session)
        t.pane = Mock(spec=TaskPane, asks=True, forms=('a_form',))
        t.screen = PaneScreen(t.session, t.pane)
        t.history = PaneScreen(t.session, Mock(spec=HistoryPane, asks=False))
        t.lines = Mock(spec=ListPane, asks=True, kept_row='no_line')
        t.list = PaneScreen(t.session, t.lines)

    @patch(f'{SRC}.PaneScreen.call_after_refresh', autospec=True)
    def test_on_mount(t, call_after_refresh: Mock, _post: Mock) -> None:
        # Only the mount starts the paint time.
        t.screen.on_mount()
        t.screen.on_screen_resume()
        t.screen.show()

        call_after_refresh.assert_called_once_with(
            t.screen, t.screen._painted.start
        )

    def test_on_screen_resume(t, _post: Mock) -> None:
        for label, screen, pane, expected in (
            ('a list clears its row', t.list, t.lines, [call.clear()]),
            ('a task page keeps it', t.screen, t.pane, []),
        ):
            with t.subTest(label):
                t.message_row.reset_mock()

                screen.on_screen_resume()

                t.assertEqual(t.message_row.mock_calls, expected)
                pane.show.assert_called_once_with()

    def test_say_next(t, _post: Mock) -> None:
        says = call.say('a line')
        for label, screen, expected in (
            ('a list', t.list, [call.clear(), says, call.clear()]),
            ('a task page', t.screen, [says]),
        ):
            with t.subTest(label):
                t.message_row.reset_mock()

                screen.say_next('a line')
                # The line shows one time.
                screen.on_screen_resume()
                screen.on_screen_resume()

                t.assertEqual(t.message_row.mock_calls, expected)

    @patch(f'{SRC}.PaneScreen.is_active', new_callable=PropertyMock)
    @patch(f'{SRC}.PaneScreen.app', new_callable=PropertyMock)
    def test_on_line_list_opened(
        t, app: Mock, is_active: Mock, _post: Mock
    ) -> None:
        app.return_value = Mock(spec=TodoApp)
        push = app.return_value.push_screen
        event = LineList.Opened(sentinel.line)
        opens = [call.drop_hint(), call.opened(sentinel.line)]

        with t.subTest('a page'):
            is_active.return_value = True
            t.lines.opened.return_value = Mock(spec=TaskPane)

            t.list.on_line_list_opened(event)

            t.assertEqual(t.lines.mock_calls, opens)
            (opened,), _ = push.call_args
            t.assertIs(opened.pane, t.lines.opened.return_value)

        with t.subTest('a line for the message row'):
            t.lines.reset_mock()
            t.lines.opened.return_value = 'a line'

            t.list.on_line_list_opened(event)

            t.assertEqual(t.lines.mock_calls, opens)
            t.message_row.say.assert_called_once_with('a line')

        with t.subTest('below another page'):
            t.lines.reset_mock()
            is_active.return_value = False

            t.list.on_line_list_opened(event)

            t.assertEqual(t.lines.mock_calls, [])

    @patch(f'{SRC}.PaneScreen.is_active', new_callable=PropertyMock)
    @patch(f'{SRC}.PaneScreen.app', new_callable=PropertyMock)
    async def test_action_act(
        t, app: Mock, is_active: Mock, post_message: Mock
    ) -> None:
        app.return_value = Mock(spec=TodoApp)
        push = app.return_value.push_screen
        history = Mock(spec=HistoryPane)
        replies = (Request(Ticked, sentinel.closing), history, 'a line', '')
        t.pane.actions = {
            'a_row': Mock(spec=['__call__']),
            'back': 'screen.leave',
        }
        for active, expected in (
            (True, (1, 1, [call.say('a line')])),
            # Another page stands above: only a message goes out, and its
            # handler checks the page.
            (False, (1, 0, [])),
        ):
            with t.subTest('a reply', active=active):
                for mock in (push, post_message, t.message_row):
                    mock.reset_mock()
                is_active.return_value = active
                t.pane.actions['a_row'].side_effect = replies

                for _ in replies:
                    await t.screen.action_act('a_row')

                (screen, asked), _ = post_message.call_args
                ret = (
                    post_message.call_count,
                    push.call_count,
                    t.message_row.mock_calls,
                )
                t.assertEqual(ret, expected)
                t.assertEqual(
                    (screen, asked.screen, asked.closing),
                    (t.screen, t.screen, sentinel.closing),
                )
                if active:
                    (opened,), _ = push.call_args
                    t.assertIs(opened.pane, history)

        with t.subTest('an action of the screen'):
            await t.screen.action_act('back')
            app.return_value.run_action.assert_awaited_once_with(
                'screen.leave', t.pane, {'screen': t.screen}
            )

    @patch(f'{SRC}.names', autospec=True)
    def test_takes(t, names: Mock, _post: Mock) -> None:
        names.side_effect = lambda *rows: ('a_form_key',) if rows else ()
        for label, shown_at, name, time, expected in (
            ('not painted, after the pause', inf, 'a_form_key', 8.5, False),
            ('painted, in the pause', 7.0, 'a_form_key', 7.5, False),
            ('painted, at the end of the pause', 7.0, 'a_form_key', 8, False),
            ('painted, after the pause', 7.0, 'a_form_key', 8.5, True),
            ('before the paint, after it', 9.0, 'a_form_key', 8.5, False),
            ('no key for a form, in the pause', inf, 'j', 7.5, True),
        ):
            with t.subTest(label):
                t.screen._painted.time = shown_at

                ret = t.screen.takes(key_at(time, name), after=8.0)

                t.assertIs(ret, expected)
                names.assert_called_with('a_form')

        with t.subTest('a page that does not ask for a write'):
            ret = t.history.takes(key_at(7.5, 'a_form_key'), after=8.0)
            t.assertIs(ret, True)

    def test_accept(t, _post: Mock) -> None:
        no_line = 'No list or task is under the cursor.'
        cleared = [call.restart_count(), call.clear()]
        for label, screen, pane, line, expected in (
            ('a task page', t.screen, t.pane, no_line, cleared),
            ('a page of lines', t.list, t.lines, 'a line', cleared),
            ('the line that it keeps', t.list, t.lines, no_line, cleared[:1]),
        ):
            with t.subTest(label):
                t.message_row.reset_mock()
                pane.reset_mock()
                t.message_row.line = line

                screen.accept()

                t.assertEqual(t.message_row.mock_calls, expected)
                pane.drop_hint.assert_called_once_with()

    def test_refuse(t, _post: Mock) -> None:
        t.message_row.counted.return_value = 'a line 2'

        t.screen.refuse('a line')

        t.assertEqual(
            t.message_row.mock_calls,
            [call.counted('a line'), call.say('a line 2')],
        )
        t.pane.drop_hint.assert_called_once_with()

    def test_asks(t, _post: Mock) -> None:
        ret = (t.screen.asks, t.history.asks)
        t.assertEqual(ret, (True, False))

    def test_refuse_keys(t, _post: Mock) -> None:
        t.screen.refuse_keys()
        t.pane.tell.assert_called_once_with(
            'The form is closed. The last keys did nothing.'
        )

    def test_on_resize(t, _post: Mock) -> None:
        # The screen gets each resize, and a pane only one to another size.
        for screen in (t.screen, t.history, t.list):
            screen.on_resize()

        t.pane.keep_cursor.assert_called_once_with()

    def test_follow(t, post_message: Mock) -> None:
        with t.subTest('a write that is done'):
            outcome = Outcome(True, 'a-list', ())

            t.screen.follow(outcome)

            t.pane.follow.assert_called_once_with(outcome)
            post_message.assert_not_called()

        with t.subTest('the tick of a last subtask'):
            closing = Mock(spec=Closing)

            t.screen.follow(Outcome(False, 'a-list', (), asks=closing))

            (screen, asked), _ = post_message.call_args
            t.assertEqual(
                (screen, asked.screen, asked.closing),
                (t.screen, t.screen, closing),
            )
