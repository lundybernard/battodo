from unittest import TestCase
from unittest.mock import Mock, patch, sentinel

from ..held_key import HeldKey, TimerHandle


class HeldKeyTests(TestCase):
    """Unit tests for battodo.tui.held_key.HeldKey."""

    def setUp(t) -> None:
        t.timer = Mock(spec=TimerHandle)
        t.action = Mock(spec=['__call__'])
        t.held_key = HeldKey(t.timer, t.action)

    @patch('battodo.tui.held_key.get_running_loop', autospec=True)
    def test_start(t, get_running_loop: Mock) -> None:
        loop = Mock(spec=['call_later'])
        get_running_loop.return_value = loop

        ret = HeldKey.start(0.5, sentinel.action, sentinel.at_end)

        t.assertEqual(ret, (loop.call_later.return_value, sentinel.action))
        loop.call_later.assert_called_once_with(0.5, sentinel.at_end)

    def test_drop(t) -> None:
        t.held_key.drop()

        t.timer.cancel.assert_called_once_with()
        t.action.assert_not_called()

    def test_act(t) -> None:
        t.held_key.act()

        t.timer.cancel.assert_called_once_with()
        t.action.assert_called_once_with()
