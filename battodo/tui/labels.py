"""The labels of the fields of the terminal UI, one row per field.

A change of a label is a change of its row. The forms, the questions, the page
of a task, its history and the refusals read the rows. This module imports no
Textual, and no module of battodo.
"""

# The row of a field of a task has the name that the library gives the field,
# such as `loe`. A refusal shows the label in lowercase.
LABELS = {
    'list_name': 'List',
    'task_id': 'ID',
    'task': 'Task',
    'subtask': 'Subtask',
    'parent': 'Parent',
    'parent_id': 'Parent ID',
    'title': 'Title',
    'rank': 'Rank',
    'priority': 'Priority',
    'loe': 'Effort',
    'due': 'Due',
    'subtask_due': 'Subtask due',
    'repeat': 'Repeat',
    'tags': 'Tags',
    'added': 'Added',
    'description': 'Description',
    'text': 'Note',
    'subtasks': 'Subtasks',
    'also_opens': 'Also opens',
    'writer': 'Recorded as',
}
# The columns of a label in a form and in a question: the longest one, and the
# ` !` of a refused field.
LABEL_WIDTH = 13
# The columns of a day and of the gap after it.
DAY_WIDTH = 12


def mark(name: str) -> str:
    """The label of a field, padded to the width of all labels.

    Parameters
    ----------
    name : str
        The name of the row in `LABELS`.
    """
    return f'{LABELS[name]:<{LABEL_WIDTH}}'
