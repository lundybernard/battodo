"""Property tests for the text that the terminal UI shows."""

from unicodedata import category
from unittest import TestCase
from unittest.mock import Mock

from hypothesis import given
from hypothesis import strategies as st

from battodo.tui.app import TodoApp

# Each character that sets the direction of the text after it.
MARKS = (
    '\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'
)
# Random text seldom holds a mark, a control character, a line separator, a
# surrogate, or markup.
CHARACTERS = st.one_of(
    st.characters(),
    st.characters(categories=['Cc', 'Zl', 'Zp']),
    st.characters(categories=['Cs']),
    st.sampled_from(MARKS + '[]/\\='),
)
PATHS = st.text(CHARACTERS, min_size=1)


class TodoAppTests(TestCase):
    """Property tests for battodo.tui.app.TodoApp."""

    @given(PATHS)
    def test_header(t, path: str) -> None:
        session = Mock(spec=['source_dir'], source_dir=path)
        app = TodoApp(session)

        ret = app.format_title(app.title, app.sub_title)

        shown = ''.join('\ufffd' if steers(c) else c for c in path)
        t.assertEqual(ret.plain, f'battodo — {shown}')


def steers(character: str) -> bool:
    """Whether `character` can end the line or steer a terminal."""
    kinds = ('Cc', 'Cs', 'Zl', 'Zp')
    return category(character) in kinds or character in MARKS
