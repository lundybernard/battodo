"""Property tests for the keys that wait for the write of a form."""

from asyncio import run
from operator import attrgetter
from typing import NamedTuple
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.tui.kept_keys import _LIMIT, _LONGEST, KeptKeys

# The times count in sixty-fourths of a second, which are exact as floats.
SECOND = 64
# Two keys that come closer than this can be a paste.
APART = 3
LONG = int(_LONGEST * SECOND)
PAUSES = st.integers(0, 12) | st.sampled_from((APART, LONG // 2, LONG))
# What happens to the list, in turn. Most of it is the press of a key: its
# name, and the pause before it.
STEPS = st.lists(
    st.tuples(st.sampled_from('ab'), PAUSES)
    | st.sampled_from(('move', 'end of a write', 'another write')),
    max_size=40,
)


class Press(NamedTuple):
    """A key, with its place in the order of typing."""

    name: str
    time: float
    place: int


class KeptKeysTests(TestCase):
    """Property tests for battodo.tui.kept_keys.KeptKeys."""

    @given(STEPS, st.integers(0, 40))
    def test_order(
        t, steps: list[tuple[str, int] | str], writes_at: int
    ) -> None:
        form = Form(writes_at)

        for step in steps:
            form.do(step)
        form.do('end of a write')
        lost = form.lost + form.kept.end()

        # Each key acts or is lost, one time, in its order.
        t.assertEqual(form.acted, sorted(form.acted, key=PLACE))
        t.assertEqual(lost, sorted(lost, key=PLACE))
        t.assertCountEqual(form.acted + lost, form.typed)
        for key in form.acted:
            t.assertLessEqual(form.ages[key], _LONGEST)

    @given(st.integers(0, _LIMIT + 3), st.none() | st.integers(0, _LIMIT + 2))
    def test_limits(t, count: int, fast: int | None) -> None:
        form = Form(writes_at=-1)
        for place in range(count):
            # Two names in turn, so that each pair can be a paste.
            pause = APART - 1 if place == fast else APART
            form.do(('ab'[place % 2], pause if place else APART))

        form.do('end of a write')

        is_paste = fast is not None and 0 < fast < count
        acts = not is_paste and count <= _LIMIT
        t.assertEqual(form.acted, form.typed if acts else [])


PLACE = attrgetter('place')


class Form:
    """A model of a form that keeps the keys of its writes.

    The key at the place `writes_at` starts another write in its action.
    """

    def __init__(self, writes_at: int) -> None:
        self._writes_at = writes_at
        self._now = 0
        self.typed: list[Press] = []
        self.acted: list[Press] = []
        self.lost: list[Press] = []
        self.ages: dict[Press, float] = {}
        self.kept = KeptKeys[Press](
            attrgetter('name'),
            apart=APART / SECOND,
            clock=lambda: self._now / SECOND,
        )
        self.kept.start('a line')

    def do(self, step: tuple[str, int] | str) -> None:
        """Press a key, move the focus, or start or end a write."""
        if isinstance(step, tuple):
            self._press(*step)
        elif step == 'move':
            self.kept.note_place('another line')
        elif step == 'another write':
            self.kept.start('a line')
        else:
            run(self.kept.replay(self._act))
            if self.kept.is_cut:
                self.lost += self.kept.end()

    def _press(self, name: str, pause: int) -> None:
        """Press a key after a pause. A closed list does not keep it."""
        self._now += pause
        key = Press(name, self._now / SECOND, len(self.typed))
        if self.kept.is_open:
            self.typed.append(key)
            self.kept.add(key)

    async def _act(self, key: Press) -> bool:
        """Do a key, but for the first time of the one that waits."""
        if key.place == self._writes_at:
            self._writes_at = -1
            self.kept.start('a line')
            return False
        self.acted.append(key)
        self.ages[key] = self._now / SECOND - key.time
        return True
