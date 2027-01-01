"""Unit tests for a new key, a paste and a click in battodo.tui.key_gate."""

from functools import partial
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, call, patch, sentinel

from .key_gates import cut, gate_with, key_gate, module, pin_tables
from .typed_events import Pasted, TypedKey

LETTER, PASTE = TypedKey('a', 'a'), Pasted('text')
QUIT = TypedKey('quit', '\x03')


class KeyGateTests(TestCase):
    """Unit tests for battodo.tui.key_gate.KeyGate, but for its kept keys."""

    def setUp(t) -> None:
        pin_tables(t)
        t.row = sentinel.row

    @patch.object(module, 'KeptKeys', autospec=True)
    def test___init__(t, kept_keys: Mock) -> None:
        ret = key_gate()

        t.assertIs(ret._kept, kept_keys.return_value)
        kept_keys.assert_called_once_with(module.key_name, apart=0.05)

    def test_receive(t) -> None:
        event: Any
        for label, event, keeps, takes, calls, expected in (
            ('a letter', LETTER, False, True, [call(t.row, LETTER)], True),
            ('a used key', LETTER, False, False, [call(t.row, LETTER)], False),
            ('a paste', PASTE, False, True, [call(t.row, PASTE)], True),
            ('a key of a write', LETTER, True, True, [], False),
        ):
            with t.subTest(label):
                gate = gate_with('_end_wait', '_keeps')
                gate._keeps.return_value = keeps
                gate._path.take.return_value = takes

                ret = gate.receive(t.row, event)

                t.assertIs(ret, expected)
                gate._end_wait.assert_called_once_with(event)
                gate._keeps.assert_called_once_with(event)
                t.assertEqual(gate._path.take.mock_calls, calls)

        with t.subTest('the key that waits can start a write'):
            gate = gate_with('_end_wait')
            gate._end_wait.side_effect = lambda _: opened(gate)

            ret = gate.receive(t.row, LETTER)

            t.assertIs(ret, False)
            gate._path.take.assert_not_called()

        with t.subTest('the mark stands before what waits'):
            gate, marked = gate_with('_end_wait', '_keeps'), []
            gate._end_wait.side_effect = lambda event: marked.append(
                event in gate._received
            )

            gate.receive(t.row, LETTER)

            t.assertEqual(marked, [True])

        with t.subTest('two equal keys are two keys'):
            gate = gate_with('_end_wait', '_keeps')

            for event in (LETTER, TypedKey('a', 'a')):
                gate.receive(t.row, event)

            t.assertEqual(len(gate._received), 2)

    def test__end_wait(t) -> None:
        for label, event, ends, asked, count in (
            ('a letter behind the wait', LETTER, True, [call(8.0)], 1),
            ('a letter in the wait', LETTER, False, [call(8.0)], 0),
            ('a paste', PASTE, True, [], 0),
            ('a key that quits', QUIT, True, [], 0),
        ):
            with t.subTest(label):
                gate = gate_with()
                gate._keys.ends_wait.return_value = ends

                gate._end_wait(event)

                t.assertEqual(gate._keys.ends_wait.mock_calls, asked)
                t.assertEqual(gate._key_wait.act.call_count, count)

    def test__keeps(t) -> None:
        added, waits = [call.add(LETTER)], [call('keys_wait')]
        for label, event, is_open, key_waits, calls, says, drops, expected in (
            ('no write', LETTER, False, False, [], [], 0, False),
            ('a first quit', QUIT, True, False, [], [], 1, False),
            (
                'a quit behind a key',
                QUIT,
                True,
                True,
                [call.add(QUIT)],
                waits,
                0,
                True,
            ),
            ('a letter', LETTER, True, False, added, waits, 0, True),
            (
                'a paste',
                PASTE,
                True,
                False,
                [call.add(PASTE), call.cut()],
                [],
                1,
                True,
            ),
        ):
            with t.subTest(label):
                gate = gate_with('_drop_kept')
                gate._kept.is_open, gate._kept.waits = is_open, key_waits

                ret = gate._keeps(event)

                t.assertIs(ret, expected)
                t.assertEqual(gate._kept.mock_calls, calls)
                t.assertEqual(gate._line.say.mock_calls, says)
                t.assertEqual(gate._drop_kept.call_count, drops)

        with t.subTest('a key that cuts the list'):
            gate = gate_with('_drop_kept')
            gate._kept.is_open = True
            gate._kept.add.side_effect = partial(cut, gate)

            ret = gate._keeps(LETTER)

            t.assertIs(ret, True)
            gate._drop_kept.assert_called_once_with()
            gate._line.say.assert_not_called()

    def test__drop_kept(t) -> None:
        for label, lost, expected in (
            (
                'each key, and then the line',
                [LETTER, PASTE, QUIT],
                [
                    call.note(LETTER),
                    call.lose(LETTER),
                    call.lose(PASTE),
                    call.note(QUIT),
                    call.lose(QUIT),
                    call.say_lost(),
                ],
            ),
            ('no key', [], []),
        ):
            with t.subTest(label):
                gate = gate_with()
                gate._kept.end.return_value = lost
                order = Mock(spec=['note', 'lose', 'say_lost'])
                order.attach_mock(gate._note, 'note')
                order.attach_mock(gate._path.lose, 'lose')
                gate._say_lost = order.say_lost

                gate._drop_kept()

                gate._kept.end.assert_called_once_with()
                t.assertEqual(order.mock_calls, expected)

    def test__say_lost(t) -> None:
        gate = gate_with()

        gate._say_lost()

        gate._lost.start_pause.assert_called_once_with()
        gate._line.say.assert_called_once_with('said:key_in_write')

    def test_take_alone(t) -> None:
        strays, runs = [call(LETTER)], [call('next_field')]
        for label, came, takes, focused, fresh, gets, stray, run, expected in (
            ('a key of a row', True, True, None, True, [], [], [], True),
            ('a key it takes', False, True, None, True, strays, [], [], True),
            ('no focus', False, False, None, True, [], strays, runs, False),
            ('a focus', False, False, 'a line', True, [], strays, [], False),
            ('no paint', False, False, None, False, [], strays, [], False),
        ):
            with t.subTest(label):
                gate = gate_with('_takes_alone')
                gate._received.update([LETTER] if came else [])
                gate._takes_alone.side_effect = {LETTER: takes}.__getitem__
                gate._view.focused = focused
                gate._view.is_fresh.side_effect = {LETTER: fresh}.__getitem__

                ret = gate.take_alone(LETTER)

                t.assertIs(ret, expected)
                t.assertEqual(gate._rows[0].takes.mock_calls, gets)
                t.assertEqual(gate._path.keep_stray.mock_calls, stray)
                t.assertEqual(gate._question.take_back.call_count, len(run))
                t.assertEqual(gate._view.run.mock_calls, run)

    def test__takes_alone(t) -> None:
        for label, key, is_open, takes_all, commands, expected in (
            ('a key of a write', LETTER, True, False, False, True),
            ('an open command line or help', LETTER, False, True, False, True),
            ('a key that quits', QUIT, False, False, False, True),
            ('a key of a command', LETTER, False, False, True, True),
            ('another key', LETTER, False, False, False, False),
        ):
            with t.subTest(label):
                gate = gate_with()
                gate._kept.is_open = is_open
                gate._path.takes_all = takes_all
                answers = {key: commands}
                gate._path.takes_command.side_effect = answers.__getitem__

                ret = gate._takes_alone(key)

                t.assertIs(ret, expected)

    def test_take_paste(t) -> None:
        for label, came, takes_all, is_open, calls in (
            ('the command line or the help', False, True, False, [PASTE]),
            ('a write', False, False, True, [PASTE]),
            ('a paste of a row', True, True, True, []),
            ('no one takes it', False, False, False, []),
        ):
            with t.subTest(label):
                gate = gate_with()
                gate._received.update([PASTE] if came else [])
                gate._path.takes_all = takes_all
                gate._kept.is_open = is_open

                gate.take_paste(PASTE)

                taken = [call(event) for event in calls]
                t.assertEqual(gate._rows[0].takes.mock_calls, taken)

    def test_refuse_click(t) -> None:
        asks, lost = 'said:save_after_text', 'said:key_in_write'
        for label, is_open, line, drops, stray in (
            ('no write', False, 'a line', 0, []),
            ('the question of a save', False, asks, 0, [call(7.0)]),
            ('keys of a write', True, asks, 1, []),
        ):
            with t.subTest(label):
                gate = gate_with('_drop_kept')
                gate._kept.is_open, gate._line.line = is_open, line
                show_lost = partial(setattr, gate._line, 'line', lost)
                gate._drop_kept.side_effect = show_lost
                clears = partial(gate._line.say, '')
                gate._question.take_back.side_effect = clears

                gate.refuse_click()

                gate._kept.cut.assert_called_once_with()
                t.assertEqual(gate._drop_kept.call_count, drops)
                gate._question.take_back.assert_called_once_with()
                t.assertEqual(gate._path.note_stray.mock_calls, stray)
                says = [call(''), call('said:early_click')]
                t.assertEqual(gate._line.say.mock_calls, says)


def opened(gate: Any) -> None:
    """Start to keep keys, as the key that waited can do."""
    gate._kept.is_open = True
