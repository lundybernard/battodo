from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..receipt import TaskReceipt

SRC = 'battodo.receipt'


class TaskReceiptTests(TestCase):
    """Unit tests for battodo.receipt.TaskReceipt."""

    @patch(f'{SRC}.TaskSelection', autospec=True)
    @patch(f'{SRC}.TodoSource', autospec=True)
    def test_from_write(
        t, todo_source: MagicMock, task_selection: MagicMock
    ) -> None:
        selection = Mock(spec=['by_id'])
        selection.by_id.return_value = sentinel.task
        task_selection.return_value = selection
        written = Mock(
            spec=['source', 'task_id', 'path', 'warnings'],
            source=Path('/a-source'),
            task_id='ta01ab',
            path=Path('/a-source/a-list.md'),
            warnings=('a warning',),
        )

        with t.subTest('the task after the write'):
            ret = TaskReceipt.from_write(
                written, ['an entry', 'another entry']
            )

            t.assertEqual(
                ret,
                TaskReceipt(
                    task=sentinel.task,
                    task_id='ta01ab',
                    entries=('an entry', 'another entry'),
                    path=Path('/a-source/a-list.md'),
                    warnings=('a warning',),
                ),
            )
            # A new source: the one of the write holds the lists before it.
            todo_source.assert_called_once_with(Path('/a-source'))
            task_selection.assert_called_once_with(
                todo_source.return_value, 'ta01ab'
            )
            selection.by_id.assert_called_once_with(
                Path('/a-source/a-list.md')
            )

        with t.subTest('the day given for the change'):
            todo_source.reset_mock()
            task_selection.reset_mock()

            ret = TaskReceipt.from_write(
                written, ['an entry'], date(2026, 7, 22)
            )

            t.assertEqual(ret.day, date(2026, 7, 22))

        with t.subTest('a read that fails: a warning, after the others'):
            todo_source.reset_mock()
            # The reset reaches `selection` too, its return value.
            task_selection.reset_mock()
            selection.by_id.side_effect = OSError('a failed read')

            ret = TaskReceipt.from_write(written, ['an entry'])

            warning = (
                'warning: a failed read; '
                'the change is written: do not repeat the change'
            )
            t.assertEqual(
                ret,
                TaskReceipt(
                    task=None,
                    task_id='ta01ab',
                    entries=('an entry',),
                    path=Path('/a-source/a-list.md'),
                    warnings=('a warning', warning),
                ),
            )
