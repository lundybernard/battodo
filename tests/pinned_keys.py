"""The keys that the tests of the terminal UI press.

A test runs with these, so a change of the shipped key table fails no test of
another behaviour.
"""

from collections.abc import Mapping
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from battodo.tui.key_table import BOTTOM_ROWS, COMMANDS, TABLE

PINNED = {
    'down': ('j',),
    'up': ('k',),
    'first': ('g',),
    'last': ('G',),
    'page_down': (),
    'page_up': (),
    'update': ('enter',),
    'open': ('l',),
    'back': ('h', 'left', 'escape', 'q'),
    'how_to_quit': ('q',),
    'every_list': ('a',),
    'tick': ('space',),
    'done': ('d',),
    'scratch': ('x',),
    'manage_subtask': ('D',),
    'add': ('o',),
    'edit': ('e',),
    'edit_subtask': ('E',),
    'note': ('n',),
    'note_subtask': ('N',),
    'history': ('i',),
    'history_subtask': ('I',),
    'banner_down': ('J',),
    'banner_up': ('K',),
    'read_again': ('r',),
    'command': ('colon',),
    'help': ('question_mark',),
    'quit': (),
    'yes': ('y',),
    'no': ('n', 'escape', 'q'),
    'edit_line_key': ('e', 'i'),
    'next_choice': ('right', 'l'),
    'previous_choice': ('left', 'h'),
    'end_edit': ('escape',),
    'next_field': ('tab',),
    'previous_field': ('shift+tab',),
    'save': ('ctrl+s',),
    'leave': ('escape',),
    'leave_unchanged': ('q',),
    'undo': ('u', 'ctrl+z'),
    'redo': ('ctrl+r', 'ctrl+y'),
    'form_banner_down': ('ctrl+down',),
    'form_banner_up': ('ctrl+up',),
}
# The names of each command that the tests type.
PINNED_COMMANDS = {
    'save_and_stay': ('w',),
    'save_and_leave': ('x', 'wq'),
    'quit_all': ('q', 'qa'),
    'quit_and_drop': ('q!', 'qa!'),
    'read_source': ('e', 'edit'),
    'show_help': ('h', 'help'),
}
# Whether the key of the row writes without a form.
_AT_ONCE = {'tick': False}


def pin_keys(
    t: TestCase, keys: Mapping[str, tuple[str, ...]] = PINNED
) -> None:
    """Give each row of the key table in `keys` these keys, for a test.

    Each command gets its pinned names.
    """
    rows = {row: replace(TABLE[row], keys=each) for row, each in keys.items()}
    for row, each in _AT_ONCE.items():
        rows[row] = replace(rows.get(row, TABLE[row]), at_once=each)
    t.enterContext(patch.dict(TABLE, rows))
    commands = {
        row: replace(COMMANDS[row], names=each)
        for row, each in PINNED_COMMANDS.items()
    }
    t.enterContext(patch.dict(COMMANDS, commands))


def quick_tick(t: TestCase) -> None:
    """Let the key of a tick tick a subtask at once, for a test."""
    t.enterContext(patch.dict(_AT_ONCE, tick=True))
    quick = replace(TABLE['tick'], at_once=True)
    t.enterContext(patch.dict(TABLE, tick=quick))


def show_entries(t: TestCase, *rows: str) -> None:
    """Give the bottom row of each screen these entries alone, for a test.

    A test that clicks an entry then passes with any shipped `BOTTOM_ROWS`.
    """
    entries = dict.fromkeys(BOTTOM_ROWS, rows)
    t.enterContext(patch.dict(BOTTOM_ROWS, entries))
