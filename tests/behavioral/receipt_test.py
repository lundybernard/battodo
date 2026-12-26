"""Behavioral tests for the receipt that each write of battodo.lib returns."""

from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from errno import EACCES
from functools import partial
from io import StringIO
from os import strerror
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.lib import (
    add_item,
    add_subtask,
    annotate_item,
    backfill_items,
    complete_item,
    create_list,
    init_source,
    update_item,
    update_list,
)
from tests.environment import NOW, configured
from tests.import_script import run_script
from tests.sources import empty_dir, fault_after_write, source_dir, write

A_TASK = '- [ ] A task [P:3] [ID:ta01ab]'
A_REPEAT = '- [ ] A chore [DUE:2026-08-01] [REPEAT:7d] [ID:ch01ab]'


class TaskReceiptTests(TestCase):
    """Behavioral tests for the receipt of a write that names one task."""

    # The draw of an id is random, so the test pins it.
    @patch('battodo.lists.new_task_id', autospec=True)
    def test_open_task(t, new_task_id: MagicMock) -> None:
        """The task of the receipt is the task after the write."""
        new_task_id.return_value = 'nw01ab'
        # Each case: the write, its inputs, then the title and the fields
        # of the task after it.
        cases: dict[str, tuple[Callable[..., Any], dict[str, Any], Any]] = {
            'a new task': (
                add_item,
                {'list_name': 'a-list', 'title': 'A new task', 'loe': '2'},
                (
                    'A new task',
                    {'LOE': '2', 'ADDED': '2026-08-05', 'ID': 'nw01ab'},
                ),
            ),
            'a new subtask': (
                add_subtask,
                {'selector': 'ta01ab', 'title': 'A step'},
                ('A step', {'ID': 'nw01ab'}),
            ),
            'an update': (
                update_item,
                {'selector': 'ta01ab', 'title': 'Renamed', 'priority': '5'},
                ('Renamed', {'P': '5', 'ID': 'ta01ab'}),
            ),
            'a note on a task with no id': (
                annotate_item,
                {'selector': 'no id', 'text': 'A note'},
                ('A task with no id', {'ID': 'nw01ab'}),
            ),
            'a completion of a repeating task: its next due date': (
                complete_item,
                {'selector': 'ch01ab'},
                (
                    'A chore',
                    {
                        'DUE': '2026-08-12',
                        'REPEAT': '7d',
                        'ADDED': '2026-08-05',
                        'ID': 'ch01ab',
                    },
                ),
            ),
        }
        for name, (call, inputs, expected) in cases.items():
            with t.subTest(name):
                conf, _ = a_source(t)

                ret = call(conf, NOW, front_end='cli', **inputs)

                t.assertEqual((ret.task.title, ret.task.fields), expected)

    def test_closed_task(t) -> None:
        """A close gives no task, also where an open title quotes its id."""
        conf, path = a_source(t, '- [ ] After ta01ab [ID:aa01ab]')

        ret = complete_item(conf, NOW, front_end='cli', selector='ta01ab')

        t.assertIsNone(ret.task)
        t.assertEqual(
            (ret.entries, ret.path),
            (('2026-08-05 | a-list | DONE | A task [P:3]',), path),
        )

    def test_reopened_task(t) -> None:
        """A reopen gives the task back, open."""
        conf, path = a_source(t)
        complete_item(conf, NOW, front_end='cli', selector='ta01ab')

        ret: Any = update_item(conf, NOW, front_end='cli', selector='ta01ab')

        t.assertEqual((ret.entries, ret.path), ((A_TASK,), path))
        t.assertEqual((ret.task.task_id, ret.task.done), ('ta01ab', False))

    def test_moved_task(t) -> None:
        """The path of a move is the list that the task joins."""
        conf, path = a_source(t)
        joined = write(path.parent, 'b-list')

        ret: Any = update_item(
            conf, NOW, front_end='cli', selector='ta01ab', list_name='b-list'
        )

        t.assertEqual(ret.path, joined)
        t.assertEqual(ret.task.task_id, 'ta01ab')
        t.assertEqual(ret.entries, (A_TASK,))

    def test_copied_id(t) -> None:
        """The task of the receipt is the one in the list of the write."""
        with t.subTest('a note on the copy'):
            conf, path = a_source(t)
            write(path.parent, 'b-list', '- [ ] A copy [ID:ta01ab]')

            ret: Any = annotate_item(
                conf, NOW, front_end='cli', selector='A copy', text='A note'
            )

            t.assertEqual(ret.task.title, 'A copy')

        with t.subTest('a close of the copy'):
            conf, path = a_source(t)
            write(path.parent, 'b-list', '- [ ] A copy [ID:ta01ab]')

            ret = complete_item(conf, NOW, front_end='cli', selector='A copy')

            t.assertIsNone(ret.task)

    # The draw of an id is random, so the test pins it.
    @patch('battodo.lists.new_task_id', autospec=True)
    def test_task_id(t, new_task_id: MagicMock) -> None:
        """The receipt of each write of a task names it by its id."""
        new_task_id.return_value = 'nw01ab'
        # Each case: the write, its inputs, then the id of the task.
        cases: dict[str, tuple[Callable[..., Any], dict[str, Any], str]] = {
            'a new task': (
                add_item,
                {'list_name': 'a-list', 'title': 'A new task'},
                'nw01ab',
            ),
            'a new subtask': (
                add_subtask,
                {'selector': 'ta01ab', 'title': 'A step'},
                'nw01ab',
            ),
            'an update': (
                update_item,
                {'selector': 'ta01ab', 'priority': '5'},
                'ta01ab',
            ),
            'a move': (
                update_item,
                {'selector': 'ta01ab', 'list_name': 'b-list'},
                'ta01ab',
            ),
            'a reopen': (update_item, {'selector': 'cl01ab'}, 'cl01ab'),
            'a note': (
                annotate_item,
                {'selector': 'ta01ab', 'text': 'A note'},
                'ta01ab',
            ),
            'a completion': (complete_item, {'selector': 'ta01ab'}, 'ta01ab'),
            'a completion of a repeating task': (
                complete_item,
                {'selector': 'ch01ab'},
                'ch01ab',
            ),
            'a scratch': (
                complete_item,
                {'selector': 'ta01ab', 'scratch': True},
                'ta01ab',
            ),
        }
        for name, (call, inputs, expected) in cases.items():
            with t.subTest(name):
                conf, path = a_source(t, '- [ ] A closed task [ID:cl01ab]')
                write(path.parent, 'b-list')
                complete_item(conf, NOW, front_end='cli', selector='cl01ab')

                ret = call(conf, NOW, front_end='cli', **inputs)

                t.assertEqual(ret.task_id, expected)

    def test_id_from_close(t) -> None:
        """A task with no id gets one at its close, and it reopens the task."""
        conf, _ = a_source(t)

        closed = complete_item(conf, NOW, front_end='cli', selector='no id')
        reopened: Any = update_item(
            conf, NOW, front_end='cli', selector=closed.task_id
        )

        t.assertIsNone(closed.task)
        t.assertEqual(reopened.task.title, 'A task with no id')
        t.assertEqual(reopened.task_id, closed.task_id)

    # The draw of an id is random, so the test pins it.
    @patch('battodo.lists.new_task_id', autospec=True)
    def test_failed_read(t, new_task_id: MagicMock) -> None:
        """A write that is done gives a receipt, also where its read fails."""
        new_task_id.return_value = 'nw01ab'
        # Each case: what happens to another list after the write, and the
        # error of its read. It names the list by `{path}`.
        not_utf8 = (
            "'utf-8' codec can't decode byte 0xff in position 0: "
            'invalid start byte'
        )
        cases: dict[str, tuple[Callable[[Path], object], str]] = {
            'a list with no read permission': (
                lambda other: other.chmod(0),
                f"[Errno {EACCES}] {strerror(EACCES)}: '{{path}}'",
            ),
            'a list that is not UTF-8': (
                lambda other: other.write_bytes(b'\xff'),
                not_utf8,
            ),
        }
        for name, (fault, error) in cases.items():
            with t.subTest(name):
                conf, path = a_source(t)
                other = write(path.parent, 'b-list')

                with fault_after_write(partial(fault, other)):
                    ret = add_item(
                        conf,
                        NOW,
                        front_end='cli',
                        list_name='a-list',
                        title='A new task',
                    )

                entry = '- [ ] A new task [ADDED:2026-08-05] [ID:nw01ab]'
                warning = (
                    f'warning: {error.format(path=other)}; '
                    'the change is written: do not repeat the change'
                )
                t.assertEqual((ret.task, ret.task_id), (None, 'nw01ab'))
                t.assertEqual((ret.entries, ret.path), ((entry,), path))
                t.assertEqual(ret.warnings, (warning,))
                t.assertIn(entry, path.read_text(encoding='utf-8'))


class SourceWriteReceiptTests(TestCase):
    """Behavioral tests for the receipts that hold no task."""

    def test_list(t) -> None:
        source = source_dir(t)
        conf: Any = configured({'source_dir': str(source)})

        created = create_list(conf, front_end='cli', list_name='a-list')
        updated = update_list(
            conf, front_end='cli', list_name='a-list', parked=True
        )

        t.assertEqual(created.path, source / 'a-list.md')
        t.assertEqual(updated.path, source / 'a-list.md')

    def test_backfill(t) -> None:
        conf, _ = a_source(t)

        first = backfill_items(conf, NOW, front_end='cli')
        second = backfill_items(conf, NOW, front_end='cli')

        t.assertEqual(first.stamped, {'a-list.md': 3})
        t.assertEqual(second.stamped, {})

    def test_source(t) -> None:
        directory = empty_dir(t)
        conf: Any = configured({'source_dir': str(directory)})

        first = init_source(conf)
        second = init_source(conf)

        resolved = directory.resolve()
        t.assertEqual((first.path, first.created), (resolved, True))
        t.assertEqual((second.path, second.created), (resolved, False))


class WarningReceiptTests(TestCase):
    """Behavioral tests for a write that a list file does not follow."""

    def test_warnings(t) -> None:
        """The receipt holds the warning, and the write prints nothing."""
        cases: dict[str, partial[Any]] = {
            'a new task': partial(
                add_item, now=NOW, list_name='a-list', title='A new task'
            ),
            'a new subtask': partial(
                add_subtask, now=NOW, selector='ta01ab', title='A step'
            ),
            'an update': partial(
                update_item, now=NOW, selector='ta01ab', priority='5'
            ),
            'a completion': partial(complete_item, now=NOW, selector='ta01ab'),
            'a note': partial(
                annotate_item, now=NOW, selector='ta01ab', text='A note'
            ),
            'a new list': partial(create_list, list_name='b-list'),
            'a parked list': partial(
                update_list, list_name='a-list', parked=True
            ),
            'a backfill': partial(backfill_items, now=NOW),
        }
        for name, change in cases.items():
            with t.subTest(name):
                conf, path = an_unwritable_source(t)

                with (
                    redirect_stdout(StringIO()) as out,
                    redirect_stderr(StringIO()) as err,
                ):
                    ret = change(conf, front_end='cli')

                warning = (
                    f'warning: [Errno {EACCES}] {strerror(EACCES)}: '
                    f"'{path}'; "
                    'the journal holds the change: do not repeat the change'
                )
                t.assertEqual(ret.warnings, (warning,))
                t.assertEqual((out.getvalue(), err.getvalue()), ('', ''))


def a_source(t: TestCase, *items: str) -> tuple[Any, Path]:
    """The configuration of a source, and the path of its one list."""
    source = source_dir(t)
    path = write(
        source, 'a-list', A_TASK, A_REPEAT, '- [ ] A task with no id', *items
    )
    return configured({'source_dir': str(source)}), path


def an_unwritable_source(t: TestCase) -> tuple[Any, Path]:
    """The configuration of an imported source, and its one list file.

    The file is unreadable as text and unwritable. Each write then has to
    generate the file, and fails.
    """
    conf, path = a_source(t)
    backup = str(empty_dir(t) / 'copy')
    _, err, code = run_script(str(path.parent), '--write', '--backup', backup)
    t.assertEqual((err, code), ('', None))
    path.write_bytes(b'\xff')
    path.chmod(0o444)
    return conf, path
