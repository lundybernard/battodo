"""The lines of each form of the terminal UI, and the outcomes of a task.

Each table has one row per form or per outcome. A change of the lines, of the
outcomes, or of their order is a change of the rows. This module imports no
Textual, and no module of battodo.
"""

from dataclasses import dataclass

_TASK = ('title', 'due', 'priority', 'tags', 'loe', 'repeat', 'description')
# A subtask takes no priority.
_SUBTASK = ('title', 'due', 'tags', 'loe', 'repeat', 'description')
# The name of each line, from the top down. A row has the name of its heading
# in `labels.py`, and a line has the name of its label there.
FORMS = {
    'new_task': _TASK,
    'new_subtask': _SUBTASK,
    'edit_task': _TASK,
    'edit_subtask': _SUBTASK,
    'new_note': ('text',),
    'manage_task': ('outcome', 'date', 'note', 'attrs', 'due', 'repeat'),
    'manage_subtask': ('outcome', 'date', 'note', 'attrs', 'due', 'repeat'),
}


@dataclass(frozen=True)
class End:
    """One outcome of a task, and the call that writes it.

    Parameters
    ----------
    word : str
        What the form shows for it.
    closes : bool
        Whether the task closes. If not, it takes the changed fields.
    scratch : bool
        Whether the close drops the task, and does not complete it.
    """

    word: str
    closes: bool = True
    scratch: bool = False


# The outcomes that a form offers for a task, in their order. The keys `done`
# and `scratch` of a task page name the rows 'done' and 'scratched', and 'open'
# is the stored outcome of an open task: keep the three.
OUTCOMES = {
    'done': End('done'),
    'scratched': End('scratched', scratch=True),
    'open': End('stays open', closes=False),
}
