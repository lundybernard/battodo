from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from ..receipt import (
    BackfillReceiptView,
    CloseReceiptView,
    ListCreationView,
    ListUpdateView,
    SourceReceiptView,
    TaskReceiptView,
)

LIST_PATH = Path('/a-source/a-list.md')


class TaskReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.TaskReceiptView."""

    def test_text(t) -> None:
        receipt = Mock(
            spec=['entries', 'path', 'day'],
            entries=('a line',),
            path=LIST_PATH,
            day=None,
        )

        with t.subTest('the line, then the path'):
            ret = TaskReceiptView(receipt).text
            t.assertEqual(ret, 'a line\n/a-source/a-list.md')

        with t.subTest('a day given for the change leads the line'):
            receipt.day = date(2026, 7, 22)
            ret = TaskReceiptView(receipt).text
            t.assertEqual(ret, '2026-07-22 | a line\n/a-source/a-list.md')


class CloseReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.CloseReceiptView."""

    def test_text(t) -> None:
        receipt = Mock(spec=['entries'], entries=('a record', 'another'))
        ret = CloseReceiptView(receipt).text
        t.assertEqual(ret, 'a record\nanother')


class ListCreationViewTests(TestCase):
    """Unit tests for battodo.present.receipt.ListCreationView."""

    def test_text(t) -> None:
        receipt = Mock(spec=['path'], path=LIST_PATH)
        ret = ListCreationView(receipt).text
        t.assertEqual(ret, 'created /a-source/a-list.md')


class ListUpdateViewTests(TestCase):
    """Unit tests for battodo.present.receipt.ListUpdateView."""

    def test_text(t) -> None:
        receipt = Mock(spec=['path'], path=LIST_PATH)
        ret = ListUpdateView(receipt).text
        t.assertEqual(ret, 'updated /a-source/a-list.md')


class BackfillReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.BackfillReceiptView."""

    def test_text(t) -> None:
        cases = {
            'a line for each changed list': (
                {'b-list.md': 2, 'a-list.md': 1},
                'b-list.md: stamped 2\na-list.md: stamped 1',
            ),
            'no changed list': ({}, 'nothing to backfill'),
        }
        for name, (stamped, expected) in cases.items():
            with t.subTest(name):
                receipt = Mock(spec=['stamped'], stamped=stamped)
                ret = BackfillReceiptView(receipt).text
                t.assertEqual(ret, expected)


class SourceReceiptViewTests(TestCase):
    """Unit tests for battodo.present.receipt.SourceReceiptView."""

    def test_text(t) -> None:
        cases = {
            'a new source': (True, 'initialized /a-source'),
            'a source from before': (
                False,
                '/a-source is already initialized',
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
