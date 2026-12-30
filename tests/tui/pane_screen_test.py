"""Tests of the tables of each pane, without a running application.

A row or an action is a text there, so no type checker sees a wrong one.
"""

from typing import get_args
from unittest import TestCase
from unittest.mock import Mock, patch

from textual.actions import parse
from textual.binding import Binding

from battodo.tui.app import TodoApp
from battodo.tui.help_page import HelpPage
from battodo.tui.help_pane import HelpPane
from battodo.tui.history_pane import HistoryPane
from battodo.tui.pane_screen import _COMMANDS, PaneScreen, _Pane
from battodo.tui.session import Session
from battodo.tui.task_page import Block

from .closes import key_at

TARGETS = {'app': TodoApp, 'screen': PaneScreen}


class PaneScreenTests(TestCase):
    """Contract tests for battodo.tui.pane_screen.PaneScreen."""

    def setUp(t) -> None:
        t.session = session = Mock(spec=Session)
        t.panes = (
            HistoryPane(session, 'ab12cd', is_subtask=False),
            HelpPane(session, HelpPage('task', (), str), Block('', ())),
        )

    def test__panes(t) -> None:
        ret = {type(pane) for pane in t.panes}
        t.assertEqual(ret, set(get_args(_Pane)))

    def test_actions(t) -> None:
        bound = {
            each.id for each in PaneScreen.BINDINGS if type(each) is Binding
        }
        for pane in t.panes:
            for row, action in pane.actions.items():
                with t.subTest(pane.kind, row=row):
                    target, name, _ = parse(action)

                    ret = hasattr(TARGETS.get(target, pane), f'action_{name}')

                    t.assertIn(row, bound)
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
