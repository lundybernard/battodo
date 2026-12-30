"""Tests of what every screen has, without a running application."""

from math import inf
from unittest import TestCase
from unittest.mock import Mock, patch

from textual.binding import Binding
from textual.content import Content

from battodo.tui.command_line import CommandScreen
from battodo.tui.fresh_screen import MessageRow, PaintTime, bound
from battodo.tui.key_table import Act
from battodo.tui.page_screen import PageScreen
from battodo.tui.session import Session

from .closes import key_at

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


class PageScreenTests(TestCase):
    """Unit tests for battodo.tui.page_screen.PageScreen."""

    @patch('battodo.tui.page_screen.names', autospec=True)
    def test_takes(t, names: Mock) -> None:
        names.return_value = ('a_form_key',)
        page = PageScreen(Mock(spec=Session))
        for label, shown_at, name, time, expected in (
            ('not painted, after the pause', inf, 'a_form_key', 8.5, False),
            ('painted, in the pause', 7.0, 'a_form_key', 7.5, False),
            ('painted, at the end of the pause', 7.0, 'a_form_key', 8, False),
            ('painted, after the pause', 7.0, 'a_form_key', 8.5, True),
            ('before the paint, after it', 9.0, 'a_form_key', 8.5, False),
            ('no key for a form, in the pause', inf, 'j', 7.5, True),
        ):
            with t.subTest(label):
                page._painted.time = shown_at

                ret = page.takes(key_at(time, name), after=8.0)

                t.assertIs(ret, expected)


class PaintTimeTests(TestCase):
    """Unit tests for battodo.tui.fresh_screen.PaintTime."""

    def setUp(t) -> None:
        t.paint_time = PaintTime()

    @patch('battodo.tui.fresh_screen.monotonic', autospec=True)
    def test_start(t, monotonic: Mock) -> None:
        monotonic.return_value = 8.0

        t.paint_time.start()

        t.assertEqual(t.paint_time.time, 8.0)

    def test_stop(t) -> None:
        t.paint_time.time = 8.0

        t.paint_time.stop()

        t.assertEqual(t.paint_time.time, inf)

    def test_is_before(t) -> None:
        with t.subTest('not painted'):
            ret = t.paint_time.is_before(8.0, 0.0)
            t.assertIs(ret, False)

        for label, time, after, expected in (
            ('before the paint', 7.5, 0.0, False),
            ('at the time of the paint', 8.0, 0.0, False),
            ('after the paint', 8.5, 0.0, True),
            ('at the end of a time to see the page', 9.0, 1.0, False),
            ('after a time to see the page', 9.5, 1.0, True),
        ):
            with t.subTest(label):
                t.paint_time.time = 8.0

                ret = t.paint_time.is_before(time, after)

                t.assertIs(ret, expected)


class MessageRowTests(TestCase):
    """Unit tests for battodo.tui.fresh_screen.MessageRow."""

    @patch('battodo.tui.fresh_screen.Static.update', autospec=True)
    def test_restart_count(t, update: Mock) -> None:
        row = MessageRow()
        row.line, row._refusals = 'a line', 2

        row.restart_count()

        t.assertEqual((row._refusals, row.line), (0, 'a line'))
        update.assert_not_called()

    def test_counted(t) -> None:
        row = MessageRow()

        ret = [row.counted('A hint.') for _ in range(3)]

        t.assertEqual(
            ret,
            [
                'A hint.',
                'A hint. 2 keys refused.',
                'A hint. 3 keys refused.',
            ],
        )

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
