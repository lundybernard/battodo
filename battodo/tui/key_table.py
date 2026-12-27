"""The keys of the terminal UI, one row per action.

A change of a key is a change of its row. The bindings, the footer, the hints
and the time guards read the rows. This module imports no Textual, and no
module of battodo.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Act:
    """One action of the user, and the keys that start it.

    Parameters
    ----------
    keys : tuple[str, ...]
        The keys that can change, by the names that Textual gives them, such
        as `question_mark`. The footer and the hints show the first one.
    label : str
        The word beside the key in the footer.
    does : str
        What the action does, for a list of the keys.
    fixed : tuple[str, ...]
        The keys that start the action too, and never change.
    """

    keys: tuple[str, ...]
    label: str
    does: str
    fixed: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        """Each key of the action, the shown one first."""
        return (*self.keys, *self.fixed)


# README.md holds a row for each of these: a test prints the row to paste.
TABLE = {
    'down': Act(('j',), 'Down', 'move down', ('down',)),
    'up': Act(('k',), 'Up', 'move up', ('up',)),
    'first': Act(('g',), 'First', 'go to the first line', ('home',)),
    'last': Act(('G',), 'Last', 'go to the last line', ('end',)),
    'open': Act(('l',), 'Open', 'open the list or the task', ('enter',)),
    'back': Act(('h', 'escape'), 'Back', 'go back'),
    'every_list': Act(
        ('a',),
        # A longer word moves the last key out of a footer of 80 columns.
        'All',
        'on the home screen: show every list, a parked one too, or not',
    ),
    # A key that types no character, such as f5, never ticks: its guard cannot
    # tell it from a click on the footer.
    'tick': Act(
        ('space',),
        'Tick',
        'on a task: tick the subtask under the cursor, or open it again',
    ),
    'done': Act(('d',), 'Done', 'on a task: complete it, after a question'),
    'scratch': Act(
        ('x',), 'Scratch', 'on a task: scratch it, after a question'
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
    'history': Act(
        ('i',), 'Info', 'on a task: open its history, the newest event first'
    ),
    'banner_down': Act(
        ('J',), 'Banner down', 'scroll a long message at the top down'
    ),
    'banner_up': Act(
        ('K',), 'Banner up', 'scroll a long message at the top up'
    ),
    'read_again': Act(('r',), 'Read again', 'read the source again'),
    'quit': Act(
        ('q',),
        'Quit',
        'quit. While text is selected, ctrl+c copies it',
        ('ctrl+c', 'ctrl+q'),
    ),
    'yes': Act(('y',), 'Yes', 'in a question: confirm it'),
    'no': Act(('n', 'escape'), 'No', 'in a question: go back'),
    # An Enter is also a line break of a paste, so it never changes.
    'save_line': Act(
        (),
        'Save',
        'save, from a field of one line. Start a line in a description',
        ('enter',),
    ),
    'save': Act(('ctrl+s',), 'Save', 'save, from any field'),
    'leave': Act(
        ('escape',),
        'Back',
        'go back. If you changed a field, press it again after a second',
    ),
    'form_banner_down': Act(
        ('ctrl+down',), 'Banner down', 'scroll a long message at the top down'
    ),
    'form_banner_up': Act(
        ('ctrl+up',), 'Banner up', 'scroll a long message at the top up'
    ),
}


def names(*rows: str) -> tuple[str, ...]:
    """Each key that starts one of the actions `rows`.

    Parameters
    ----------
    *rows : str
        The name of each row in `TABLE`.
    """
    return tuple(name for row in rows for name in TABLE[row].names)
