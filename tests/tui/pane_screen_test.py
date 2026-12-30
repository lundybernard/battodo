"""Tests of the tables of each pane, without a running application.

A row or an action is a text there, so no type checker sees a wrong one.
"""

from typing import get_args
from unittest import TestCase
from unittest.mock import Mock

from textual.actions import parse
from textual.binding import Binding

from battodo.tui.app import TodoApp
from battodo.tui.help_page import HelpPage
from battodo.tui.help_pane import HelpPane
from battodo.tui.history_pane import HistoryPane
from battodo.tui.pane_screen import _COMMANDS, PaneScreen, _Pane
from battodo.tui.session import Session
from battodo.tui.task_page import Block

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
