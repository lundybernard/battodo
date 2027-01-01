"""Property tests for the display filter of both front ends."""

from unicodedata import category
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.shown_text import in_place, many_lines, one_line, shown_lines

# Random text seldom holds a control character, so half the draws hold some.
TEXTS = st.one_of(
    st.text(st.characters()),
    st.text(st.one_of(st.characters(categories=['Cc']), st.characters())),
)


class ShownTextTests(TestCase):
    """Property tests for battodo.shown_text."""

    @given(TEXTS)
    def test_control_characters(t, text: str) -> None:
        shown = (one_line(text), in_place(text), many_lines(text))
        ret = [controls(each) for each in shown]
        t.assertEqual(ret, [set(), set(), controls(text) & {'\n', '\t'}])

    @given(st.lists(TEXTS))
    def test_lines(t, lines: list[str]) -> None:
        ret = shown_lines(lines)
        # No text of a line makes a line of its own.
        t.assertEqual(controls(ret), {'\n'} if len(lines) > 1 else set())
        t.assertEqual(ret.count('\n'), max(len(lines) - 1, 0))


def controls(text: str) -> set[str]:
    """Each control character that `text` holds."""
    return {character for character in text if category(character) == 'Cc'}
