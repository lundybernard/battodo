"""Property tests for the guards of the keys of the terminal UI."""

from itertools import pairwise
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.tui.keys import Press, TickKeys
from tests.pinned_keys import pin_keys

CURSOR_KEYS = ('j', 'k', 'g', 'G', 'up', 'down', 'home', 'end')
# Each key with the pause before it, in eighths of a second, and its screen.
PRESSES = st.lists(
    st.tuples(
        st.sampled_from(('space', 'enter', 'a', 'd', *CURSOR_KEYS)),
        st.integers(0, 20),
        st.sampled_from(('a list', 'a task')),
    )
)


class TickKeysTests(TestCase):
    """Property tests for battodo.tui.keys.TickKeys."""

    def setUp(t) -> None:
        pin_keys(t)

    @given(PRESSES)
    def test_press(t, presses: list[tuple[str, int, str]]) -> None:
        tick_keys = TickKeys()
        time = 0
        noted: list[tuple[str, int, str]] = []
        for name, pause, page in presses:
            time += pause
            noted.append((name, time, page))
            # An eighth of a second is exact as a float.
            tick_keys.note(name, time / 8, page, typed=True)

            ret = tick_keys.press

            if name == 'space' and ret is Press.PASS:
                t.assertTrue(is_guarded(noted))
            t.assertEqual(tick_keys.follows_text, hurries(noted))


def is_guarded(noted: list[tuple[str, int, str]]) -> bool:
    """Whether the last key, a space, can tick by the keys before it.

    Each key has its name, its time in eighths of a second, and its screen.
    """
    _, now, page = noted[-1]
    kinds = kinds_of(noted)
    follows = kinds[-1:] == ['opener'] or (
        kinds[-1:] == ['move'] and noted[-2][2] == page
    )
    pauses = noted[-2:][0][1] < now
    return follows and pauses and not hurries(noted)


def hurries(noted: list[tuple[str, int, str]]) -> bool:
    """Whether the last key comes within 2 seconds of a text before it."""
    _, now, _ = noted[-1]
    return any(
        now - time < 16
        for (_, time, _), kind in zip(noted, kinds_of(noted))
            if kind == 'text'
    )  # fmt: skip


def kinds_of(noted: list[tuple[str, int, str]]) -> list[str]:
    """What each key before the last is: a text, a move, or an opener."""
    return [
        'opener'
        if key[0] == 'enter' and key[2] != after[2]
        else 'move'
        if key[0] in ('space', *CURSOR_KEYS)
        else 'text'
        for key, after in pairwise(noted)
    ]
