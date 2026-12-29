"""Contract test for the rows of keys in README.md.

A failure shows the row of the README, then the row to put in its place.
"""

from pathlib import Path
from unittest import TestCase

from battodo.tui.key_table import TABLE, Act

README = Path(__file__).parents[2] / 'README.md'
SIGNS = {
    'down': '↓',
    'up': '↑',
    'left': '←',
    'right': '→',
    'colon': ':',
    'question_mark': '?',
}


class KeyReadmeTests(TestCase):
    """Contract test for battodo.tui.key_table.TABLE."""

    maxDiff = None

    def test_rows(t) -> None:
        lines = README.read_text(encoding='utf-8').splitlines()
        # A page and a form can have an action with the same words.
        for does in dict.fromkeys(act.does for act in TABLE.values()):
            with t.subTest(does):
                expected = [
                    readme_row(act)
                    for act in TABLE.values()
                        if act.does == does
                ]  # fmt: skip
                ret = [line for line in lines if line.endswith(f'| {does} |')]
                t.assertEqual(ret, expected)


def readme_row(act: Act) -> str:
    """The row of an action, with each of its keys."""
    keys = ' or '.join(f'`{readme_key(name)}`' for name in act.names)
    return f'| {keys} | {act.does} |'


def readme_key(name: str) -> str:
    """The name of a key, with the sign of each key in `SIGNS`."""
    return '+'.join(SIGNS.get(part, part) for part in name.split('+'))
