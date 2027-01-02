"""The labels of the fields, the headings and the headlines of the terminal UI.

A change of one of these texts is a change of its row. The forms, the
questions, the page of a task and its history read the labels and the headings.
The history also reads the headlines, and the refusals read the labels. This
module imports no Textual, and no module of battodo.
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
    'outcome': 'State',
    'date': 'Date',
    'note': 'Note',
    'attrs': 'Details',
    'subtasks': 'Subtasks',
    'also_opens': 'Also opens',
    'writer': 'Recorded as',
}
# The headings of the task page, the forms, the questions and the history. The
# task page also reads `description` and `subtasks` of `LABELS`. The question of
# a last subtask joins several rows. `counted` puts a number in `{count}`, and
# a form puts titles in `{parent}` and `{names}`.
# The last rows are the next step on an empty home page, the text for a key
# without a line, the one for a key that goes back from the home page, the two
# for a key and a paste on a line of a form, the one for a paste on a page, the
# one for a key that can be a part of a paste in a field, the one for a key that
# leaves a changed field, the one for a key that leaves only an unchanged form,
# the two for an undo and a redo in a form, the two for a form without an edit
# for them, and the one for a missing source.
# `said` puts a key in a name such as `{add}`. A form puts the label of a field
# in `{label}`.
HEADINGS = {
    'fields': 'Fields',
    'notes': 'Notes',
    'writer': 'Writer',
    'new_task': 'New task',
    'new_subtask': 'New subtask',
    'new_note': 'New note',
    'edit_task': 'Edit task',
    'edit_subtask': 'Edit subtask',
    'manage_task': 'Update task',
    'manage_subtask': 'Update subtask. Nothing opens a scratched one again.',
    'history': 'History',
    'subtask_history': 'History of the subtask',
    'changed': 'The task changed: read this question again.',
    'last': (
        'This is the last open subtask. Tick it and complete the parent task?'
    ),
    'last_with_others': 'Tick this subtask and complete the parent task?',
    'last_close': 'its close also completes the parent task {parent}',
    'between': ', and each subtask between the two: {names}',
    'close_both': 'Press {save} again to close both',
    'close_all': 'Press {save} again to close them all',
    'removed_one': '1 open subtask below a ticked one is removed too.',
    'removed_many': (
        '{count} open subtasks below ticked ones are removed too.'
    ),
    'repeats_one': (
        'The parent task opens again with its next due date, and its 1 subtask'
        ' is removed.'
    ),
    'repeats_many': (
        'The parent task opens again with its next due date, and its {count}'
        ' subtasks are removed.'
    ),
    'reopen': 'Open this subtask again?',
    'reopen_one': 'Open this subtask again, and the ticked task above it?',
    'reopen_many': (
        'Open this subtask again, and the {count} ticked tasks above it?'
    ),
    'no_list': (
        'This source has no list. To make one:\n'
        'btodo list <list> create\n'
        'Then press {read_again} to read the source again.'
    ),
    'no_open_task': (
        'No task is open. Press {every_list} to show every list, then {add}'
        ' to add a task.'
    ),
    'no_open_task_shown': (
        'No task is open. Press {add} to add a task to the list under the'
        ' cursor.'
    ),
    'no_line': 'No list or task is under the cursor.',
    'task_first': 'Put the cursor on a task first.',
    'how_to_quit': 'Press {quit} to quit, or type {quit_all}.',
    'edit_first': 'Press {edit_line} to edit this line.',
    'paste_refused': (
        'Nothing is pasted. Press {edit_line} to edit this line first.'
    ),
    'page_paste': 'Nothing is pasted: a page takes no text.',
    'end_again': 'Press {end_line} again to end the edit.',
    'field_not_saved': '{label} is changed, but not saved. {save} saves.',
    'form_saved': 'The change is saved, and the form stays open.',
    'form_not_saved': (
        'A change is not saved. {save} saves it, {leave} goes back.'
    ),
    # The same for the command that quits.
    'quit_refused': 'A change is not saved. {quit_and_drop} quits without it.',
    # The lines of a form whose outcome closes the task: for a key that goes
    # back, for one that leaves only an unchanged form, and for the page below.
    'leave_close': (
        'The close is not saved. {save} saves it, {leave} again goes back.'
    ),
    'close_not_saved': (
        'The close is not saved. {save} saves it, {leave} goes back.'
    ),
    'close_left': 'The close is not saved.',
    # The same lines after a save with an unknown result, and the one for each
    # key and command that quits. They name no key that saves.
    'unsure_leave': (
        'A save has no known result. Look at the task. {leave} again drops '
        'the form.'
    ),
    'unsure_refused': (
        'A save has no known result. Look at the task. {leave} goes back.'
    ),
    'unsure_quit': (
        'A save has no known result. Look at the task. {quit_and_drop} quits.'
    ),
    # The same three for a note on a subtask: no task page shows that note.
    'unsure_history_leave': (
        'A save has no known result. See the history. {leave} again drops '
        'the form.'
    ),
    'unsure_history_refused': (
        'A save has no known result. See the history. {leave} goes back.'
    ),
    'unsure_history_quit': (
        'A save has no known result. See the history. {quit_and_drop} quits.'
    ),
    # The same three for a new task of a list.
    'unsure_list_leave': (
        'A save has no known result. Look at the list. {leave} again drops '
        'the form.'
    ),
    'unsure_list_refused': (
        'A save has no known result. Look at the list. {leave} goes back.'
    ),
    'unsure_list_quit': (
        'A save has no known result. Look at the list. {quit_and_drop} quits.'
    ),
    'undone': 'The edit of {label} is undone. {redo} redoes it.',
    'redone': 'The edit of {label} is redone. {undo} undoes it.',
    'no_undo': 'This form has no edit to undo.',
    'no_redo': 'This form has no edit to redo.',
    # For a key or a paste that chooses nothing on a line with a choice.
    'choose': (
        'Press {next_choice} or {previous_choice} to choose. {save} saves.'
    ),
    # For a click on the bottom row of a form right after its rows show.
    'early_click': 'Too soon. Wait, then click again.',
    # For a save soon after a letter that did nothing, where the save closes a
    # task without another change.
    'save_after_text': 'A text came just before. Press {save} again to save.',
    # The lines of the message row for a key without another sign: after a new
    # read, and after a key that shows every list or hides some again.
    'read_again': 'The source is read again.',
    'every_list': 'Every list shows.',
    'lists_of_view': 'The usual lists show again.',
    # The command line: the hint behind an empty `:` on a page, in a form and
    # in its help, the text for a command that no row of `COMMANDS` has, and
    # the one for `:h` on the help of a page.
    # `said` puts a command in a name such as `{quit_all}`.
    'page_commands': (
        'Commands: {quit_all} quits, {show_help} shows the help. {end_edit}'
        ' closes the line.'
    ),
    'form_commands': (
        'Type {save_and_stay} {save_and_leave} {quit_all} {quit_and_drop}'
        ' {show_help} (! drops a change). {end_edit} closes the line.'
    ),
    'help_commands': (
        'Commands: {quit_all} quits. {end_edit} closes the line. Then {leave}'
        ' closes the help.'
    ),
    'unknown_command': (
        'Unknown command {typed}. Press {command} to see the commands.'
    ),
    'help_shows': 'This page is the help. {back} goes back.',
    # Behind a command that did not run at its first Enter.
    'command_again': 'Press {end_line} again to run it.',
    # Behind a command that saves the form of a close, at its first Enter.
    'save_question': '{outcome}? {end_line} saves. {kind}: {task}',
    # For a key shortly after one that came before the rows of a form showed
    # again, and after one that came during a write. Each such key starts the
    # pause again.
    'key_too_soon': (
        'A key came too soon. Wait a moment, then type the last keys again.'
    ),
    'key_in_write': (
        'A key came during a write. Wait a moment, then type the last keys'
        ' again.'
    ),
    # For a key that the form keeps until its write is done.
    'keys_wait': (
        'A write runs. Your keys act after it, if the form stays open.'
    ),
    # On the page below a form, for the keys behind the end of the form.
    'keys_dropped': 'The form is closed. The last keys did nothing.',
    # For a key right after the Enter of a command that saves or drops.
    'command_cut': (
        'The command did not run: a key came too soon. Press {command} to type'
        ' it again.'
    ),
    # While the help covers the rows of a form, with a change and without one.
    # Both fit a screen of 40 columns.
    'form_covered': 'Your change waits. {leave} goes back.',
    'form_covered_unchanged': 'Press {leave} to go back to the form.',
    'command_not_here': 'On this screen, {typed} does nothing.',
    'command_paste': 'Nothing is pasted: type the command.',
    'no_source': (
        "'{path}' is not a btodo source: run btodo init, or correct source_dir"
    ),
}
# What each event of a history did to the task. The type of the event stands
# after `unknown`.
HEADLINES = {
    'added': 'Added',
    'note': 'Note',
    'changed': 'Changed',
    'reopened': 'Opened again',
    'completed': 'Completed',
    'completed_open': 'Completed, and open again',
    'scratched': 'Scratched',
    'unknown': 'Unknown event',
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


def counted(name: str, count: int) -> str:
    """The heading for one thing, or the heading for several with their count.

    Parameters
    ----------
    name : str
        The name of the two rows in `HEADINGS`, without `_one` or `_many`.
    count : int
        How many things the heading names.
    """
    row = f'{name}_one' if count == 1 else f'{name}_many'
    return HEADINGS[row].format(count=count)
