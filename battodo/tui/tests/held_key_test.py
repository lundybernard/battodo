from unittest import TestCase
from unittest.mock import Mock, call, patch, sentinel

from ..held_key import FormKeys, HeldKey, KeyWait, Role, TimerHandle


class KeyWaitTests(TestCase):
    """Unit tests for battodo.tui.held_key.KeyWait."""

    def setUp(t) -> None:
        keys = Mock(spec=FormKeys, wait=0.5)
        t.before = Mock(spec=['__call__'])
        t.held = Mock(spec=HeldKey)
        t.key_wait = KeyWait(keys, t.before)

    @patch('battodo.tui.held_key.HeldKey.start', autospec=True)
    def test_hold(t, start: Mock) -> None:
        t.key_wait.hold(sentinel.action)

        start.assert_called_once_with(0.5, sentinel.action, t.key_wait.act)
        t.assertIs(t.key_wait._held, start.return_value)

    def test_act(t) -> None:
        with t.subTest('no key waits'):
            t.key_wait._held = None

            t.key_wait.act()

            t.before.assert_not_called()

        with t.subTest('a key waits'):
            calls = Mock(spec=['before', 'held'])
            t.key_wait._before = calls.before
            # The action can hold the next key.
            calls.held.act.side_effect = lambda: held.append(t.key_wait._held)
            held: list[HeldKey | None] = []
            t.key_wait._held = calls.held

            t.key_wait.act()

            t.assertEqual(calls.mock_calls, [call.before(), call.held.act()])
            t.assertEqual((held, t.key_wait._held), ([None], None))

    def test_is_command(t) -> None:
        for label, held, command, expected in (
            ('the key of a command', t.held, t.held, True),
            ('another key', t.held, Mock(spec=HeldKey), False),
            ('a key without a command', t.held, None, False),
            ('no key waits', None, None, False),
        ):
            with t.subTest(label):
                t.key_wait._held, t.key_wait._command = held, command

                ret = t.key_wait.is_command

                t.assertIs(ret, expected)

    def test_run_command(t) -> None:
        def action() -> None:
            seen.append(t.key_wait.is_cut)
            t.key_wait._held = t.held

        seen: list[bool] = []
        t.key_wait.is_cut = True

        t.key_wait.run_command(action)

        t.assertEqual(seen, [False])
        t.assertIs(t.key_wait._command, t.held)

    def test_settle(t) -> None:
        act = t.enterContext(patch.object(t.key_wait, 'act', autospec=True))
        text = (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE)
        for role in Role:
            for command in (t.held, None):
                with t.subTest('a key waits', role=role, command=command):
                    act.reset_mock()
                    t.held.reset_mock()
                    t.key_wait._held, t.key_wait._command = t.held, command
                    is_paste = role in text

                    ret = t.key_wait.settle(role)

                    t.assertIs(ret, is_paste)
                    t.assertIs(t.key_wait.is_cut, is_paste and bool(command))
                    t.assertEqual(t.held.drop.call_count, int(is_paste))
                    left = None if is_paste else t.held
                    t.assertIs(t.key_wait._held, left)
                    acts = not is_paste and role is not Role.DROP
                    t.assertEqual(act.call_count, int(acts))

        with t.subTest('no key waits'):
            t.key_wait._held, t.key_wait.is_cut = None, True

            ret = t.key_wait.settle(Role.BREAK)

            t.assertEqual((ret, t.key_wait.is_cut), (False, False))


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
