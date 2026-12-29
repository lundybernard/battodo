"""The lines of each form of the terminal UI, one row per form.

A change of the lines, or of their order, is a change of the row. This module
imports no Textual, and no module of battodo.
"""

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
}
