from unittest import TestCase
from unittest.mock import patch

from ..labels import HEADINGS, HEADLINES, LABEL_WIDTH, LABELS, counted, mark
from .pinned_labels import PINNED, PINNED_HEADINGS, PINNED_HEADLINES


class LabelsTests(TestCase):
    """Unit tests for battodo.tui.labels.LABELS."""

    maxDiff = None

    def test_text(t) -> None:
        # The one test that a change of a label changes too.
        expected = {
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
        t.assertEqual(LABELS, expected)

    def test_width(t) -> None:
        for name, label in LABELS.items():
            with t.subTest(name):
                # The gap holds the ` !` of a refused field.
                t.assertLessEqual(len(f'{label} !'), LABEL_WIDTH)

    def test_pinned(t) -> None:
        # Without its pin, a new label fails tests of another behaviour later.
        t.assertEqual(LABELS.keys(), PINNED.keys())


class HeadingsTests(TestCase):
    """Unit tests for battodo.tui.labels.HEADINGS."""

    maxDiff = None

    def test_text(t) -> None:
        # The one test that a change of a heading changes too.
        expected = {
            'fields': 'Fields',
            'notes': 'Notes',
            'writer': 'Writer',
            'new_task': 'New task',
            'new_subtask': 'New subtask',
            'new_note': 'New note',
            'edit_task': 'Edit task',
            'edit_subtask': 'Edit subtask',
            'manage_task': 'Update task',
            'manage_subtask': (
                'Update subtask. Nothing opens a scratched one again.'
            ),
            'history': 'History',
            'subtask_history': 'History of the subtask',
            'changed': 'The task changed: read this question again.',
            'last': (
                'This is the last open subtask. Tick it and complete the'
                ' parent task?'
            ),
            'last_with_others': (
                'Tick this subtask and complete the parent task?'
            ),
            'last_close': 'its close also completes the parent task {parent}',
            'between': ', and each subtask between the two: {names}',
            'close_both': 'Press {save} again to close both',
            'close_all': 'Press {save} again to close them all',
            'removed_one': '1 open subtask below a ticked one is removed too.',
            'removed_many': (
                '{count} open subtasks below ticked ones are removed too.'
            ),
            'repeats_one': (
                'The parent task opens again with its next due date, and its 1'
                ' subtask is removed.'
            ),
            'repeats_many': (
                'The parent task opens again with its next due date, and its'
                ' {count} subtasks are removed.'
            ),
            'reopen': 'Open this subtask again?',
            'reopen_one': (
                'Open this subtask again, and the ticked task above it?'
            ),
            'reopen_many': (
                'Open this subtask again, and the {count} ticked tasks above'
                ' it?'
            ),
            'no_list': (
                'This source has no list. To make one:\n'
                'btodo list <list> create\n'
                'Then press {read_again} to read the source again.'
            ),
            'no_open_task': (
                'No task is open. Press {every_list} to show every list, then'
                ' {add} to add a task.'
            ),
            'no_open_task_shown': (
                'No task is open. Press {add} to add a task to the list under'
                ' the cursor.'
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
            'field_not_saved': (
                '{label} is changed, but not saved. {save} saves.'
            ),
            'form_saved': 'The change is saved, and the form stays open.',
            'form_not_saved': (
                'A change is not saved. {save} saves it, {leave} goes back.'
            ),
            'quit_refused': (
                'A change is not saved. {quit_and_drop} quits without it.'
            ),
            'leave_close': (
                'The close is not saved. {save} saves it, {leave} again '
                'goes back.'
            ),
            'close_not_saved': (
                'The close is not saved. {save} saves it, {leave} goes back.'
            ),
            'close_left': 'The close is not saved.',
            'unsure_leave': (
                'A save has no known result. Look at the task. {leave} again '
                'drops the form.'
            ),
            'unsure_refused': (
                'A save has no known result. Look at the task. {leave} goes '
                'back.'
            ),
            'unsure_quit': (
                'A save has no known result. Look at the task. '
                '{quit_and_drop} quits.'
            ),
            'unsure_history_leave': (
                'A save has no known result. See the history. {leave} again '
                'drops the form.'
            ),
            'unsure_history_refused': (
                'A save has no known result. See the history. {leave} goes '
                'back.'
            ),
            'unsure_history_quit': (
                'A save has no known result. See the history. '
                '{quit_and_drop} quits.'
            ),
            'unsure_list_leave': (
                'A save has no known result. Look at the list. {leave} again '
                'drops the form.'
            ),
            'unsure_list_refused': (
                'A save has no known result. Look at the list. {leave} goes '
                'back.'
            ),
            'unsure_list_quit': (
                'A save has no known result. Look at the list. '
                '{quit_and_drop} quits.'
            ),
            'undone': 'The edit of {label} is undone. {redo} redoes it.',
            'redone': 'The edit of {label} is redone. {undo} undoes it.',
            'choose': (
                'Press {next_choice} or {previous_choice} to choose. {save}'
                ' saves.'
            ),
            'early_click': 'Too soon. Wait, then click again.',
            'save_after_text': (
                'A text came just before. Press {save} again to save.'
            ),
            'no_undo': 'This form has no edit to undo.',
            'no_redo': 'This form has no edit to redo.',
            'read_again': 'The source is read again.',
            'every_list': 'Every list shows.',
            'lists_of_view': 'The usual lists show again.',
            'page_commands': (
                'Commands: {quit_all} quits, {show_help} shows the help.'
                ' {end_edit} closes the line.'
            ),
            'form_commands': (
                'Type {save_and_stay} {save_and_leave} {quit_all}'
                ' {quit_and_drop} {show_help} (! drops a change). {end_edit}'
                ' closes the line.'
            ),
            'help_commands': (
                'Commands: {quit_all} quits. {end_edit} closes the line.'
                ' Then {leave} closes the help.'
            ),
            'unknown_command': (
                'Unknown command {typed}. Press {command} to see the commands.'
            ),
            'help_shows': 'This page is the help. {back} goes back.',
            'command_again': 'Press {end_line} again to run it.',
            'save_question': '{outcome}? {end_line} saves. {kind}: {task}',
            'key_too_soon': (
                'A key came too soon. Wait a moment, then type the last keys'
                ' again.'
            ),
            'key_in_write': (
                'A key came during a write. Wait a moment, then type the last'
                ' keys again.'
            ),
            'keys_wait': (
                'A write runs. Your keys act after it, if the form stays open.'
            ),
            'keys_dropped': 'The form is closed. The last keys did nothing.',
            'command_cut': (
                'The command did not run: a key came too soon. Press {command}'
                ' to type it again.'
            ),
            'form_covered': 'Your change waits. {leave} goes back.',
            'form_covered_unchanged': 'Press {leave} to go back to the form.',
            'command_not_here': 'On this screen, {typed} does nothing.',
            'command_paste': 'Nothing is pasted: type the command.',
            'no_source': (
                "'{path}' is not a btodo source: run btodo init, or correct"
                ' source_dir'
            ),
        }
        t.assertEqual(HEADINGS, expected)

    def test_pinned(t) -> None:
        # Without its pin, a new heading fails tests of another behaviour later.
        t.assertEqual(HEADINGS.keys(), PINNED_HEADINGS.keys())


class HeadlinesTests(TestCase):
    """Unit tests for battodo.tui.labels.HEADLINES."""

    maxDiff = None

    def test_text(t) -> None:
        # The one test that a change of a headline changes too.
        expected = {
            'added': 'Added',
            'note': 'Note',
            'changed': 'Changed',
            'reopened': 'Opened again',
            'completed': 'Completed',
            'completed_open': 'Completed, and open again',
            'scratched': 'Scratched',
            'unknown': 'Unknown event',
        }
        t.assertEqual(HEADLINES, expected)

    def test_pinned(t) -> None:
        # Without its pin, a new headline fails tests of another behaviour
        # later.
        t.assertEqual(HEADLINES.keys(), PINNED_HEADLINES.keys())


class MarkTests(TestCase):
    """Unit tests for battodo.tui.labels.mark."""

    @patch.dict(LABELS, {'a_field': 'A label'})
    def test_width(t) -> None:
        ret = mark('a_field')
        t.assertEqual(ret, 'A label      ')


class CountedTests(TestCase):
    """Unit tests for battodo.tui.labels.counted."""

    @patch.dict(HEADINGS, {'a_one': 'One task', 'a_many': '{count} tasks'})
    def test_count(t) -> None:
        for count, expected in ((1, 'One task'), (2, '2 tasks')):
            with t.subTest(count=count):
                ret = counted('a', count)
                t.assertEqual(ret, expected)

    def test_shipped_rows(t) -> None:
        # A question formats its row when it opens, so a slip in `{count}`
        # stops the program there.
        names = [
            row.removesuffix('_many')
            for row in HEADINGS
                if row.endswith('_many')
        ]  # fmt: skip
        for name in names:
            with t.subTest(name):
                ret = counted(name, 7)
                t.assertIn('7', ret)
