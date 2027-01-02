"""The keys and the commands of the terminal UI, one row per action.

A change of a key or of the name of a command is a change of its row. The
bindings, the footer, the help, the hints and the time guards read the rows of
the keys, and the command line those of the commands. This module imports no
Textual, and no module of battodo.
"""

from dataclasses import dataclass
from re import sub
from string import punctuation
from unicodedata import name as unicode_name


@dataclass(frozen=True)
class Act:
    """One action of the user, and the keys that start it.

    Parameters
    ----------
    keys : tuple[str, ...]
        The keys that can change, by the names that Textual gives them, such
        as `question_mark`. The hints show the first one.
    label : str
        The word beside the key in the footer.
    does : str
        What the action does, for a list of the keys.
    fixed : tuple[str, ...]
        The keys that start the action too. A list or the program binds them
        by itself. `open` and `quit` need at least one: an empty tuple there
        stops the program at import.
    at_once : bool
        Whether the key writes without a form, so that the page guards it by
        its time. The row `tick` alone uses it.
    does_at_once : str
        What the action does while `at_once` is True.
    shown : int
        How many of its keys the entry in the bottom row shows, from the first
        one. A click on the entry presses the first one.
    """

    keys: tuple[str, ...]
    label: str
    does: str
    fixed: tuple[str, ...] = ()
    at_once: bool = False
    does_at_once: str = ''
    shown: int = 1

    @property
    def help_text(self) -> str:
        """What the action does, as the help says it."""
        return self.does_at_once if self.at_once else self.does

    @property
    def names(self) -> tuple[str, ...]:
        """Each key of the action, those of `keys` first."""
        return (*self.keys, *self.fixed)


# README.md holds a row for each of these: a test prints the row to paste.
TABLE = {
    'down': Act(('j',), 'Down', 'move down', ('down',)),
    'up': Act(('k',), 'Up', 'move up', ('up',)),
    'first': Act(('g',), 'First', 'go to the first line', ('home',)),
    'last': Act(('G',), 'Last', 'go to the last line', ('end',)),
    'page_down': Act((), 'Page down', 'move down by a page', ('pagedown',)),
    'page_up': Act((), 'Page up', 'move up by a page', ('pageup',)),
    'update': Act(
        ('enter',),
        'Update',
        'open the form that updates the task or subtask, or open the list',
    ),
    'open': Act(
        ('l',), 'Open', 'open the list or the task', ('right',), shown=2
    ),
    'back': Act(('h', 'left', 'escape', 'q'), 'Back', 'go back', shown=2),
    # The home page has no page above it, so there `q` has an action of its own.
    'how_to_quit': Act(
        ('q',), 'How to quit', 'on the home screen: say how to quit'
    ),
    'every_list': Act(
        ('a',),
        # A long word moves the last key out of a row of 80 columns.
        'All',
        'on the home screen: show every list, a parked one too, or not',
    ),
    'tick': Act(
        ('space',),
        'Tick',
        'open the form of the task or subtask, or reopen a ticked subtask',
        # On an open subtask, False opens the form that closes it, and True
        # ticks it at once.
        at_once=False,
        does_at_once=(
            'tick or reopen the subtask under the cursor, or manage the task'
        ),
    ),
    'done': Act(
        ('d',),
        'Complete',
        'on a task: open the form that closes it, as Complete',
    ),
    'scratch': Act(
        ('x',),
        'Scratch',
        'on a task: open the form that closes it, as scratched',
    ),
    'manage_subtask': Act(
        ('D',),
        'Complete subtask',
        'on a task: open the form that closes the subtask under the cursor',
    ),
    'add': Act(
        ('o',),
        'New',
        'open the form of a new task, or on a task that of a new subtask',
    ),
    'edit': Act(('e',), 'Edit', 'on a task: open the form that changes it'),
    'edit_subtask': Act(
        ('E',),
        'Edit subtask',
        'on a task: open the form that changes the subtask under the cursor',
    ),
    'note': Act(
        ('n',), 'Note', 'on a task: open the form that adds a note to it'
    ),
    'note_subtask': Act(
        ('N',),
        'Note subtask',
        'on a task: open the form of a note on the subtask under the cursor',
    ),
    'history': Act(
        ('K',), 'Info', 'on a task: open its history, the newest event first'
    ),
    'history_subtask': Act(
        ('I',),
        'Info subtask',
        'on a task: open the history of the subtask under the cursor',
    ),
    'banner_down': Act(
        ('ctrl+down',), 'Banner down', 'scroll a long message at the top down'
    ),
    'banner_up': Act(
        ('ctrl+up',), 'Banner up', 'scroll a long message at the top up'
    ),
    'read_again': Act(('ctrl+l',), 'Read again', 'read the source again'),
    'command': Act(
        ('colon',), 'Command', 'type a command, then press enter to run it'
    ),
    'help': Act(
        ('question_mark',),
        'Help',
        'show the keys of the page, or go back from them',
    ),
    'quit': Act(
        (),
        'Quit',
        'quit. While text is selected, ctrl+c copies it',
        ('ctrl+q', 'ctrl+c'),
    ),
    'yes': Act(('y',), 'Yes', 'in a question: confirm it'),
    'no': Act(('n', 'escape', 'q'), 'No', 'in a question: go back'),
    # An Enter is also a line break of a paste, so it never changes.
    'edit_line': Act((), 'Edit', 'on a line: edit its field', ('enter',)),
    # A row of its own: the footer shows the Enter of the row above.
    'edit_line_key': Act(('e', 'i'), 'Edit', 'on a line: edit its field too'),
    'next_choice': Act(
        ('right', 'l'), 'Next', 'on a line with a choice: take the next one'
    ),
    'previous_choice': Act(
        ('left', 'h'),
        'Previous',
        'on a line with a choice: take the one before',
    ),
    'end_line': Act(
        (),
        'Done',
        'in a field of one line: end the edit, and keep the text',
        ('enter',),
    ),
    'end_edit': Act(
        ('escape',), 'Done', 'in each field: end the edit, and keep the text'
    ),
    'next_field': Act(('tab',), 'Next field', 'go to the next line or field'),
    'previous_field': Act(
        ('shift+tab',),
        'Previous field',
        'go to the line or the field before',
    ),
    'save': Act(('ctrl+s',), 'Save', 'save, from any line or field'),
    'leave': Act(
        ('escape',),
        'Back',
        'on a line: go back. After a change, press it again after a second',
    ),
    'leave_unchanged': Act(
        ('q',), 'Back', 'on a line: go back, if nothing is changed'
    ),
    'undo': Act(
        ('u', 'ctrl+z'), 'Undo', 'on a line: undo the last edit of a field'
    ),
    'redo': Act(
        ('ctrl+r', 'ctrl+y'),
        'Redo',
        'on a line: redo the edit that you undid',
    ),
    'form_banner_down': Act(
        ('ctrl+down',), 'Banner down', 'scroll a long message at the top down'
    ),
    'form_banner_up': Act(
        ('ctrl+up',), 'Banner up', 'scroll a long message at the top up'
    ),
}

# The bottom row of each screen: its entries from left to right, each one the
# name of a row of `TABLE`. An action that has no key at the moment, such as
# `next_choice` on a line without a choice, has no entry then. The help lists
# every key without this table.
BOTTOM_ROWS = {
    'home': (
        'help',
        'update',
        'open',
        'add',
        'done',
        'every_list',
        'read_again',
        'quit',
    ),
    'list': (
        'help',
        'update',
        'open',
        'add',
        'done',
        'read_again',
        'back',
    ),
    'task': (
        'help',
        'update',
        'tick',
        'edit',
        'add',
        'done',
        'history',
        'back',
    ),
    'history': ('help', 'back', 'read_again'),
    'help': ('back',),
    # A form with the focus on a line, then with the focus in a field, and then
    # with its help over the rows.
    'form': (
        'help',
        'edit_line',
        'next_choice',
        'previous_choice',
        'save',
        'leave',
        'undo',
        'redo',
        'command',
    ),
    'field': ('end_line', 'end_edit', 'save', 'next_field'),
    'form_help': ('leave',),
    # A click on an entry presses its key. A `yes` could stand where the click
    # that opened the question was, so it has no entry.
    'question': ('no',),
}
# The entries that show the first key of a second action too, as `e/E Edit`.
_PAIRS = {'edit': 'edit_subtask'}


@dataclass(frozen=True)
class Command:
    """One command of the command line, which `:` opens.

    Parameters
    ----------
    names : tuple[str, ...]
        The texts that the user can type for it, without the `:`. A hint shows
        the first one.
    does : str
        What the command does, for the help. Of commands that do the same on a
        screen, the help shows the text of the first one.
    is_guarded : bool
        Whether the Enter behind the command does not count right after another
        key, or where all letters came as fast as a paste. The user then
        presses it again.
    """

    names: tuple[str, ...]
    does: str
    is_guarded: bool = False


# No row has the name of a row of `TABLE`, because `said` reads both.
COMMANDS = {
    'save_and_stay': Command(
        ('w',), 'save a change, and stay in the form', is_guarded=True
    ),
    'save_and_leave': Command(
        ('x', 'wq'),
        'save a change, and go back. At home, say how to quit',
        is_guarded=True,
    ),
    'quit_all': Command(('q', 'qa'), 'quit', is_guarded=True),
    'quit_and_drop': Command(
        ('q!', 'qa!'), 'quit, and drop a change', is_guarded=True
    ),
    # It writes nothing, so it has no guard.
    'read_source': Command(('e', 'edit'), 'read the source again'),
    'show_help': Command(('h', 'help'), 'show the keys of the page'),
}
# The rows of `COMMANDS` that act while the help covers a form: no other one
# does. A row that saves or drops a change stays out, because the user does not
# see the change there.
FORM_HELP_COMMANDS = ('quit_all', 'show_help')
# Each punctuation character, by the name that Textual gives its key: the one
# of Unicode, but for six of them.
_CHARACTERS = {
    sub('[ -]', '_', unicode_name(each).lower()): each for each in punctuation
} | {
    'slash': '/',
    'backslash': '\\',
    'at': '@',
    'minus': '-',
    'plus': '+',
    'underscore': '_',
}


def names(*rows: str) -> tuple[str, ...]:
    """Each key that starts one of the actions `rows`.

    Parameters
    ----------
    *rows : str
        The name of each row in `TABLE`.
    """
    return tuple(name for row in rows for name in TABLE[row].names)


def entry_keys(row: str) -> tuple[str, ...]:
    """The keys that the entry of an action in the bottom row shows.

    Parameters
    ----------
    row : str
        The name of the row of the action in `TABLE`.
    """
    shown = TABLE[row].names[: TABLE[row].shown]
    if row in _PAIRS:
        return (*shown, TABLE[_PAIRS[row]].names[0])
    return shown


def command_row(typed: str) -> str:
    """The name of the row of a command, or an empty text for no command.

    Parameters
    ----------
    typed : str
        The whole text that the user typed, without the `:`.
    """
    return next(
        (row for row, each in COMMANDS.items() if typed in each.names), ''
    )


def said(text: str) -> str:
    """A text of the program, with each key and each command that it names.

    Parameters
    ----------
    text : str
        A constant text, such as `'press {edit} again'`. A stored or a typed
        text can hold a brace, so it never passes here.
    """
    return text.format_map(_shown_names())


def _shown_names() -> dict[str, str]:
    """What a text shows for each row that it can name."""
    keys = {row: shown_key(act.names[0]) for row, act in TABLE.items()}
    commands = {row: f':{each.names[0]}' for row, each in COMMANDS.items()}
    return keys | commands


def shown_key(name: str) -> str:
    """The character of a key that stands for one, such as `?`, or its name.

    Parameters
    ----------
    name : str
        The name that Textual gives the key, such as `question_mark`.
    """
    return _CHARACTERS.get(name, name)
