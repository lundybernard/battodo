from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from ..receipt import (
    BackfillReceiptView,
    CloseReceiptView,
    ListCreationView,
    ListUpdateView,
    SourceReceiptView,
    TaskReceiptView,
)

SRC = 'battodo.present.receipt'
LIST_PATH = Path('/a-source/a-list.md')


@patch(f'{SRC}.shown_lines', autospec=True)
class TaskReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.TaskReceiptView."""

    def test_text(t, shown_lines: MagicMock) -> None:
        receipt = Mock(
            spec=['entries', 'path', 'day'],
            entries=('a line',),
            path=LIST_PATH,
            day=None,
        )
        shown_lines.return_value = 'the shown lines'

        with t.subTest('the line, then the path'):
            ret = TaskReceiptView(receipt).text

            shown_lines.assert_called_once_with(
                ['a line', '/a-source/a-list.md']
            )
            t.assertEqual(ret, 'the shown lines')

        with t.subTest('a day given for the change leads the line'):
            shown_lines.reset_mock()
            receipt.day = date(2026, 7, 22)

            ret = TaskReceiptView(receipt).text

            shown_lines.assert_called_once_with(
                ['a line', '/a-source/a-list.md']
            )
            t.assertEqual(ret, '2026-07-22 | the shown lines')


@patch(f'{SRC}.shown_lines', autospec=True)
class CloseReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.CloseReceiptView."""

    def test_text(t, shown_lines: MagicMock) -> None:
        receipt = Mock(spec=['entries'], entries=('a record', 'another'))

        ret = CloseReceiptView(receipt).text

        shown_lines.assert_called_once_with(('a record', 'another'))
        t.assertEqual(ret, shown_lines.return_value)


@patch(f'{SRC}.one_line', autospec=True)
class ListCreationViewTests(TestCase):
    """Unit tests for battodo.present.receipt.ListCreationView."""

    def test_text(t, one_line: MagicMock) -> None:
        receipt = Mock(spec=['path'], path=LIST_PATH)

        ret = ListCreationView(receipt).text

        one_line.assert_called_once_with('created /a-source/a-list.md')
        t.assertEqual(ret, one_line.return_value)


@patch(f'{SRC}.one_line', autospec=True)
class ListUpdateViewTests(TestCase):
    """Unit tests for battodo.present.receipt.ListUpdateView."""

    def test_text(t, one_line: MagicMock) -> None:
        receipt = Mock(spec=['path'], path=LIST_PATH)

        ret = ListUpdateView(receipt).text

        one_line.assert_called_once_with('updated /a-source/a-list.md')
        t.assertEqual(ret, one_line.return_value)


@patch(f'{SRC}.shown_lines', autospec=True)
class BackfillReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.BackfillReceiptView."""

    def test_text(t, shown_lines: MagicMock) -> None:
        with t.subTest('a line for each changed list'):
            stamped = {'b-list.md': 2, 'a-list.md': 1}
            receipt = Mock(spec=['stamped'], stamped=stamped)

            ret = BackfillReceiptView(receipt).text

            shown_lines.assert_called_once_with(
                ['b-list.md: stamped 2', 'a-list.md: stamped 1']
            )
            t.assertEqual(ret, shown_lines.return_value)

        with t.subTest('no changed list'):
            receipt = Mock(spec=['stamped'], stamped={})
            ret = BackfillReceiptView(receipt).text
            t.assertEqual(ret, 'nothing to backfill')


@patch(f'{SRC}.one_line', autospec=True, side_effect='shown {}'.format)
class SourceReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.SourceReceiptView."""

    def test_text(t, one_line: MagicMock) -> None:
        cases = {
            'a new source': (True, 'shown initialized /a-source'),
            'a source from before': (
                False,
                'shown /a-source is already initialized',
            ),
        }
        for name, (created, expected) in cases.items():
            with t.subTest(name):
                receipt = Mock(
                    spec=['path', 'created'],
                    path=Path('/a-source'),
                    created=created,
                )

                ret = SourceReceiptView(receipt).text

                t.assertEqual(ret, expected)
