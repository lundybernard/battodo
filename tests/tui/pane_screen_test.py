"""Tests of the tables of each pane, without a running application.

A row or an action is a text there, so no type checker sees a wrong one.
"""

from unittest import TestCase

from textual.actions import parse
from textual.binding import Binding

from battodo.tui.app import TodoApp
from battodo.tui.history_pane import HistoryPane
from battodo.tui.pane_screen import _COMMANDS, PaneScreen

PANES = (HistoryPane,)
TARGETS = {'app': TodoApp, 'screen': PaneScreen}


class PaneScreenTests(TestCase):
    """Contract tests for battodo.tui.pane_screen.PaneScreen."""

    def test_actions(t) -> None:
        bound = {
            each.id for each in PaneScreen.BINDINGS if type(each) is Binding
        }
        for pane in PANES:
            for row, action in pane.actions.items():
                with t.subTest(pane.kind, row=row):
                    target, name, _ = parse(action)

                    ret = hasattr(TARGETS.get(target, pane), f'action_{name}')

                    t.assertIn(row, bound)
                    t.assertIs(ret, True)

    def test__commands(t) -> None:
        # The program runs a command, so each action names its target.
        for pane in PANES:
            for row, action in {**_COMMANDS, **pane.commands}.items():
                with t.subTest(pane.kind, row=row):
                    target, name, _ = parse(action)
                    ret = hasattr(TARGETS[target], f'action_{name}')
                    t.assertIs(ret, True)
