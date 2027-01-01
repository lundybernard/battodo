"""Unit tests for battodo.tui.kept_keys."""

from operator import attrgetter
from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock

from .. import kept_keys

APART = 0.0625


class Press(NamedTuple):
    """A key with its time."""

    name: str
    time: float


FIRST, SECOND, THIRD = (Press(f'key {n}', n) for n in (1, 2, 3))


class KeptKeysTests(IsolatedAsyncioTestCase):
    """Unit tests for battodo.tui.kept_keys.KeptKeys."""

    def setUp(t) -> None:
        t.clock = Mock(spec=['__call__'], return_value=3.0)
        t.kept = kept_keys.KeptKeys[Press](
            attrgetter('name'), apart=APART, clock=t.clock
        )
        t.acted: list[Press] = []

    def test___init__(t) -> None:
        with t.subTest('default parameters'):
            kept = kept_keys.KeptKeys[Press](attrgetter('name'), apart=APART)

            t.assertIs(kept._clock, kept_keys.monotonic)

        with t.subTest('a new list is closed'):
            t.assertEqual((t.kept.is_open, t.kept.is_cut), (False, False))

    def test_start(t) -> None:
        for label, keys, is_cut in (
            ('a new list', [], False),
            ('keys that still wait stay', [FIRST], False),
            ('a cut stays', [FIRST], True),
        ):
            with t.subTest(label):
                t.kept.is_open = t.kept._is_held = False
                t.kept._keys, t.kept.is_cut = list(keys), is_cut

                t.kept.start('a place')

                t.assertEqual((t.kept.is_open, t.kept._is_held), (True, True))
                t.assertEqual(t.kept._place, 'a place')
                t.assertEqual((t.kept._keys, t.kept.is_cut), (keys, is_cut))

    def test_waits(t) -> None:
        for label, keys, is_cut, expected in (
            ('a key', [FIRST], False, True),
            ('no key', [], False, False),
            ('a key of a cut list', [FIRST], True, False),
        ):
            with t.subTest(label):
                t.kept._keys, t.kept.is_cut = keys, is_cut

                ret = t.kept.waits

                t.assertIs(ret, expected)

    def test_add(t) -> None:
        full = [FIRST] * (kept_keys._LIMIT - 1)
        soon = Press('key 2', 1.03125)
        for label, keys, last, key, is_cut in (
            ('the first key', [], None, FIRST, False),
            ('a key behind another one', [FIRST], FIRST, SECOND, False),
            ('the last key with room', full, FIRST, SECOND, False),
            ('a key too many', [*full, FIRST], FIRST, SECOND, True),
            ('a fast key', [FIRST], FIRST, soon, True),
            ('a fast key behind one that acted', [], FIRST, soon, True),
            (
                'a key just apart',
                [FIRST],
                FIRST,
                soon._replace(time=1 + APART),
                False,
            ),
            (
                'a held key',
                [FIRST],
                FIRST,
                soon._replace(name=FIRST.name),
                False,
            ),
        ):
            with t.subTest(label):
                t.kept.is_open, t.kept.is_cut = True, False
                t.kept._keys, t.kept._last = list(keys), last

                t.kept.add(key)

                t.assertEqual(t.kept._keys, [*keys, key])
                t.assertEqual((t.kept.is_cut, t.kept._last), (is_cut, key))

    def test_cut(t) -> None:
        for is_open in (True, False):
            with t.subTest('only an open list has a cut', is_open=is_open):
                t.kept.is_open, t.kept.is_cut = is_open, not is_open

                t.kept.cut()

                t.assertIs(t.kept.is_cut, is_open)

    def test_note_place(t) -> None:
        for label, is_held, start, place, is_cut in (
            ('the same place', True, 'a place', 'a place', False),
            ('another place', True, 'a place', 'another place', True),
            ('no place', True, 'a place', None, True),
            ('no place, as at the start', True, None, None, True),
            ('a move by one of the keys', False, 'a place', 'another', False),
        ):
            with t.subTest(label):
                t.kept.is_open, t.kept.is_cut = True, False
                t.kept._is_held, t.kept._place = is_held, start

                t.kept.note_place(place)

                t.assertIs(t.kept.is_cut, is_cut)

    def test_end(t) -> None:
        t.kept._keys = [FIRST, SECOND]
        t.kept.is_open = t.kept.is_cut = t.kept._is_held = True

        ret = t.kept.end()

        t.assertEqual(ret, [FIRST, SECOND])
        t.assertEqual(t.kept._keys, [])
        t.assertEqual((t.kept.is_open, t.kept.is_cut), (False, False))
        t.assertIs(t.kept._is_held, False)

    async def act(t, key: Press) -> bool:
        """Do a key, as the form does."""
        t.acted.append(key)
        return True

    async def test_replay(t) -> None:
        async def refuse(key: Press) -> bool:
            return False

        async def cut(key: Press) -> bool:
            t.kept.cut()
            return await t.act(key)

        async def join(key: Press) -> bool:
            if key is FIRST:
                t.kept.add(THIRD)
            return await t.act(key)

        two = [FIRST, SECOND]
        end = FIRST.time + kept_keys._LONGEST
        late = SECOND.time + kept_keys._LONGEST + 1
        for label, act, now, acted, left, is_cut in (
            ('in order', t.act, 3.0, two, [], False),
            ('a key that joins', join, 3.0, [*two, THIRD], [], False),
            ('a cut by the first key', cut, 3.0, [FIRST], [SECOND], True),
            ('a key that does not act', refuse, 3.0, [], two, False),
            ('the last time to act', t.act, end, two, [], False),
            ('each key too old', t.act, late, [], two, True),
        ):
            with t.subTest(label):
                t.acted.clear()
                t.clock.return_value = now
                t.kept._keys, t.kept._last = list(two), SECOND
                t.kept.is_open, t.kept.is_cut = True, False
                t.kept._is_held = True

                await t.kept.replay(act)

                t.assertEqual((t.acted, t.kept._keys), (acted, left))
                t.assertEqual(
                    (t.kept.is_open, t.kept.is_cut), (bool(left), is_cut)
                )
                t.assertIs(t.kept._is_held, False)

        with t.subTest('two keys act in one step, with no wait'):
            t.acted.clear()
            t.clock.return_value = 3.0
            t.kept._keys, t.kept._last = list(two), SECOND
            t.kept.is_open, t.kept.is_cut = True, False

            with t.assertRaises(StopIteration):
                t.kept.replay(t.act).send(None)

            t.assertEqual(t.acted, two)

        with t.subTest('a cut list'):
            t.acted.clear()
            t.kept._keys = list(two)
            t.kept.is_open = t.kept.is_cut = True

            await t.kept.replay(t.act)

            t.assertEqual((t.acted, t.kept._keys), ([], two))
            t.assertIs(t.kept.is_open, True)
