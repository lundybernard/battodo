"""Tests of what every screen has, without a running application."""

from unittest import TestCase
from unittest.mock import Mock, patch

from textual.binding import Binding
from textual.content import Content

from battodo.tui.command_line import CommandScreen
from battodo.tui.fresh_screen import MessageRow, bound
from battodo.tui.key_table import Act

ROWS = {
    'a_row': Act(
        ('shown', 'second'), 'Footer word', 'what it does', ('fixed',)
    ),
    'a_fixed_row': Act(
        (), 'Fixed word', 'what it does', ('fixed', 'other_fixed')
    ),
}


# The pages call `bound` at their import, so a driven test never runs it.
@patch('battodo.tui.fresh_screen.TABLE', ROWS)
class BoundTests(TestCase):
    """Contract test for battodo.tui.fresh_screen.bound."""

    def test_bound(t) -> None:
        with t.subTest('the keys that can change'):
            ret = bound('a_row', 'an_action')
            t.assertEqual(
                ret,
                Binding(
                    'shown,second',
                    'an_action',
                    'Footer word',
                    id='a_row',
                ),
            )

        with t.subTest('a row without a key that can change'):
            ret = bound('a_fixed_row', 'an_action')
            t.assertEqual(ret.key, 'fixed,other_fixed')


class MessageRowTests(TestCase):
    """Unit tests for battodo.tui.fresh_screen.MessageRow."""

    @patch('battodo.tui.fresh_screen.Static.update', autospec=True)
    def test_say(t, update: Mock) -> None:
        row = MessageRow()

        row.say('a line')

        t.assertEqual(row.line, 'a line')
        update.assert_called_once_with(row, Content('a line'), layout=False)


class CommandScreenTests(TestCase):
    """Contract test for battodo.tui.command_line.CommandScreen."""

    @patch('battodo.tui.command_line.CommandLine.show', autospec=True)
    def test_take_over(t, show: Mock) -> None:
        screen = CommandScreen()
        page = Mock(spec=['close_command', 'typed'], typed='q')

        screen.take_over(page)

        page.close_command.assert_called_once_with()
        t.assertEqual((screen.typed, screen.is_commanding), ('q', True))
        show.assert_called_once_with(screen._command_line, 'q', '')
