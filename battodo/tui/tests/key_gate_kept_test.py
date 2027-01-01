"""Unit tests for the keys of a write in battodo.tui.key_gate."""

from collections.abc import Mapping
from functools import partial
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, call, sentinel

from .key_gates import a_row, cut, gate_with, pin_tables
from .typed_events import Pasted, TypedKey

LETTER, PASTE = TypedKey('a', 'a'), Pasted('text')
ENTER, SAVE = TypedKey('end_line', '\r'), TypedKey('save', '\x13')


class KeptTests(IsolatedAsyncioTestCase):
    """Unit tests for battodo.tui.key_gate.KeyGate, for its kept keys."""

    def setUp(t) -> None:
        pin_tables(t)

    def test_note_focus(t) -> None:
        for cuts, count in ((True, 1), (False, 0)):
            with t.subTest(cuts=cuts):
                gate = gate_with('_drop_kept')
                gate._kept.is_open = cuts
                gate._kept.note_place.side_effect = partial(cut, gate)

                gate.note_focus('a field')

                gate._kept.note_place.assert_called_once_with('a field')
                t.assertEqual(gate._drop_kept.call_count, count)

    def test_start(t) -> None:
        for stays, calls in (
            (True, [call.start('a line')]),
            (False, [call.cut()]),
        ):
            with t.subTest(stays=stays):
                gate = gate_with()

                gate.start(stays=stays)

                gate._lost.start_write.assert_called_once_with(stays=stays)
                t.assertEqual(gate._kept.mock_calls, calls)

    def test_cut(t) -> None:
        gate = gate_with()

        gate.cut()

        gate._kept.cut.assert_called_once_with()

    def test_waits(t) -> None:
        for waits in (True, False):
            with t.subTest(waits=waits):
                gate = gate_with()
                gate._kept.waits = waits

                ret = gate.waits

                t.assertIs(ret, waits)

    def test_follow(t) -> None:
        for label, is_open, acts, replays, drops in (
            ('the keys act', True, True, 1, 0),
            ('another text shows', True, False, 0, 1),
            ('no key was kept', False, True, 0, 1),
        ):
            with t.subTest(label):
                gate = gate_with('_drop_kept', '_say_lost')
                gate._kept.is_open = is_open

                gate.follow(acts=acts)

                calls = [call(gate._replay)] * replays
                t.assertEqual(gate._view.call_next.mock_calls, calls)
                t.assertEqual(gate._drop_kept.call_count, drops)

        # The line of the write stands over the one of a lost key.
        for in_write, is_any, count in (
            (True, True, 1),
            (True, False, 0),
            (False, True, 0),
        ):
            with t.subTest('a lost key', in_write=in_write, any=is_any):
                gate = gate_with('_drop_kept', '_say_lost')
                gate._lost.is_in_write = in_write
                lose = partial(setattr, gate._lost, 'is_any', is_any)
                gate._drop_kept.side_effect = lose

                gate.follow(acts=False)

                t.assertEqual(gate._say_lost.call_count, count)

    async def test__replay(t) -> None:
        for cuts, count in ((True, 1), (False, 0)):
            with t.subTest(cuts=cuts):
                gate = gate_with('_act_kept', '_drop_kept')
                gate._kept.is_open = cuts
                gate._kept.replay.side_effect = partial(cut, gate)

                await gate._replay()

                t.assertEqual(
                    gate._kept.mock_calls,
                    [call.note_place('a line'), call.replay(gate._act_kept)],
                )
                t.assertEqual(gate._drop_kept.call_count, count)

    async def test__act_kept(t) -> None:
        steps = ('_end_wait', '_go_on', '_say_lost')
        focused = sentinel.row
        for label, row, goes_on in (
            ('the row with the focus', focused, True),
            ('the first row', None, True),
            ('a key that the form uses', focused, False),
        ):
            with t.subTest('a key acts', key=label):
                gate = gate_with(*steps)
                gate._rows.focused = row
                gate._path.take.return_value = goes_on

                ret = await gate._act_kept(LETTER)

                t.assertIs(ret, True)
                gate._end_wait.assert_called_once_with(LETTER)
                taken = call(row or gate._rows[0], LETTER)
                t.assertEqual(gate._path.take.mock_calls, [taken])
                calls = [taken] if goes_on else []
                t.assertEqual(gate._go_on.mock_calls, calls)
                gate._kept.cut.assert_not_called()

        with t.subTest('the key that waits can start another write'):
            gate = gate_with(*steps)
            gate._view.is_fresh.return_value = False
            write = partial(setattr, gate._session, 'writes')
            gate._end_wait.side_effect = lambda _: write(True)

            ret = await gate._act_kept(LETTER)

            t.assertIs(ret, False)
            gate._line.say.assert_called_once_with('keys_wait')
            gate._path.take.assert_not_called()
            gate._kept.cut.assert_not_called()

        # What waits can refuse a save, close the form, or move the focus.
        for label, owner, answer in (
            ('a cut', '_kept', {'is_cut': True}),
            ('a form that closes', '_view', {'is_active': False}),
            ('new rows', '_view', {'is_fresh.return_value': False}),
        ):
            with t.subTest('the key that waits', brings=label):
                gate = gate_with(*steps)
                waits = partial(changed, getattr(gate, owner), answer)
                gate._end_wait.side_effect = waits

                ret = await gate._act_kept(LETTER)

                t.assertIs(ret, False)
                gate._path.take.assert_not_called()
                gate._kept.cut.assert_called_once_with()

        with t.subTest('the key that waits moves the focus'):
            gate = gate_with(*steps)
            waits = partial(changed, gate._rows, {'focused': focused})
            gate._end_wait.side_effect = waits

            await gate._act_kept(LETTER)

            gate._path.take.assert_called_once_with(focused, LETTER)

        with t.subTest('a letter acts in one step, with no wait'):
            gate, line = gate_with('_end_wait', '_say_lost'), a_row()
            gate._rows.focused = line

            with t.assertRaises(StopIteration):
                gate._act_kept(LETTER).send(None)

            line.put.assert_called_once_with('a')

        # The gate asks the form again for each key.
        stale = {SAVE: False}.__getitem__
        for label, owner, change in (
            ('another screen is active', '_view', {'is_active': False}),
            ('new rows show', '_view', {'is_fresh.side_effect': stale}),
            ('a cut', '_kept', {'is_cut': True}),
        ):
            with t.subTest('a second key', behind=label):
                gate = gate_with(*steps)
                gate._path.take.return_value = False

                first = await gate._act_kept(LETTER)
                getattr(gate, owner).configure_mock(**change)
                second = await gate._act_kept(SAVE)

                t.assertEqual((first, second), (True, False))
                gate._path.take.assert_called_once_with(gate._rows[0], LETTER)
                gate._kept.cut.assert_called_once_with()

        for label, event, asks, is_open, count in (
            ('a question', LETTER, True, False, 1),
            ('a command that asks', ENTER, False, True, 1),
            ('a letter of a command', LETTER, False, True, 0),
            ('an Enter that runs a command', ENTER, False, False, 0),
        ):
            with t.subTest('behind the key', shows=label):
                gate = gate_with(*steps)
                show = partial(shown, gate, asks=asks, is_open=is_open)
                gate._path.take.side_effect = show

                ret = await gate._act_kept(event)

                t.assertIs(ret, True)
                for step in (
                    gate._prompt.close,
                    gate._question.take_back,
                    gate._kept.cut,
                    gate._say_lost,
                ):
                    t.assertEqual(step.mock_calls, [call()] * count)

        with t.subTest('the line stands behind the question'):
            gate = gate_with(*steps)
            gate._path.take.return_value = True
            gate._go_on.side_effect = partial(
                changed, gate._question, {'is_open': True}
            )
            order = Mock(spec=['take_back', 'say_lost'])
            order.attach_mock(gate._question.take_back, 'take_back')
            gate._say_lost = order.say_lost

            await gate._act_kept(LETTER)

            t.assertEqual(
                order.mock_calls, [call.take_back(), call.say_lost()]
            )

    async def test__go_on(t) -> None:
        for label, event, puts, runs in (
            ('a letter', LETTER, [call('a')], []),
            ('a letter of no text', TypedKey('odd', ''), [call('')], []),
            ('a control key', SAVE, [], [call('save')]),
            ('a paste', PASTE, [], [call('paste')]),
        ):
            with t.subTest(label):
                gate, row = gate_with(), a_row()

                await gate._go_on(row, event)

                t.assertEqual(row.put.mock_calls, puts)
                t.assertEqual(gate._view.run_key.await_args_list, runs)


def changed(part: Mock, change: Mapping[str, object], *args: object) -> None:
    """Change a part of the form, as a key can do."""
    part.configure_mock(**change)


def shown(gate: Any, *args: object, asks: bool, is_open: bool) -> bool:
    """Show a question or a command line, as a key can do."""
    gate._question.is_open, gate._prompt.is_open = asks, is_open
    return False
