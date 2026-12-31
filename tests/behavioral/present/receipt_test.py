"""Behavioral tests for the views of the receipts, against real files."""

from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.lib import (
    add_item,
    annotate_item,
    backfill_items,
    complete_item,
    create_list,
    init_source,
    update_item,
    update_list,
)
from battodo.present import (
    BackfillReceiptView,
    CloseReceiptView,
    ListCreationView,
    ListUpdateView,
    SourceReceiptView,
    TaskReceiptView,
)
from tests.environment import NOW, configured
from tests.sources import empty_dir, source_dir, write


class TaskReceiptViewTests(TestCase):
    """Behavioral tests for battodo.present.TaskReceiptView.text."""

    # The draw of an id is random, so the test pins it.
    @patch('battodo.lists.new_task_id', autospec=True)
    def test_task_line_then_list_path(t, new_task_id: MagicMock) -> None:
        new_task_id.return_value = 'nw01ab'

        with t.subTest('a new task'):
            conf, source = a_source(t)

            receipt = add_item(
                conf,
                NOW,
                front_end='cli',
                list_name='a-list',
                title='A new task',
            )
            ret = TaskReceiptView(receipt).text

            t.assertEqual(
                ret,
                '- [ ] A new task [ADDED:2026-08-05] [ID:nw01ab]\n'
                f'{source}/a-list.md',
            )

        with t.subTest('an update'):
            conf, source = a_source(t)

            receipt = update_item(
                conf, NOW, front_end='cli', selector='ta01ab', priority='5'
            )
            ret = TaskReceiptView(receipt).text

            t.assertEqual(
                ret, f'- [ ] A task [P:5] [ID:ta01ab]\n{source}/a-list.md'
            )

        with t.subTest('an update for a given day'):
            conf, source = a_source(t)

            receipt = update_item(
                conf,
                NOW,
                front_end='cli',
                selector='ta01ab',
                priority='5',
                date='2026-07-22',
            )
            ret = TaskReceiptView(receipt).text

            t.assertEqual(
                ret,
                '2026-07-22 | - [ ] A task [P:5] [ID:ta01ab]\n'
                f'{source}/a-list.md',
            )

        with t.subTest('a note for a given day'):
            conf, source = a_source(t)

            receipt = annotate_item(
                conf,
                NOW,
                front_end='cli',
                selector='ta01ab',
                text='A note',
                date='2026-07-22',
            )
            ret = TaskReceiptView(receipt).text

            t.assertEqual(
                ret,
                '2026-07-22 | - [ ] A task [P:3] [ID:ta01ab]\n'
                f'{source}/a-list.md',
            )


class CloseReceiptViewTests(TestCase):
    """Behavioral tests for battodo.present.CloseReceiptView.text."""

    def test_record_per_closed_task_and_no_path(t) -> None:
        conf, _ = a_source(t, '  - [ ] An open step [ID:st01ab]')

        receipt = complete_item(conf, NOW, front_end='cli', selector='ta01ab')
        ret = CloseReceiptView(receipt).text

        # The open step leaves the list with its parent. It is not a closed
        # task, so it has no record.
        t.assertEqual(ret, '2026-08-05 | a-list | DONE | A task [P:3]')


class ListCreationViewTests(TestCase):
    """Behavioral tests for battodo.present.ListCreationView.text."""

    def test_created_path(t) -> None:
        source = source_dir(t)
        conf: Any = configured({'source_dir': str(source)})

        receipt = create_list(conf, front_end='cli', list_name='a-list')
        ret = ListCreationView(receipt).text

        t.assertEqual(ret, f'created {source}/a-list.md')


class ListUpdateViewTests(TestCase):
    """Behavioral tests for battodo.present.ListUpdateView.text."""

    def test_updated_path(t) -> None:
        source = source_dir(t)
        conf: Any = configured({'source_dir': str(source)})
        create_list(conf, front_end='cli', list_name='a-list')

        receipt = update_list(
            conf, front_end='cli', list_name='a-list', parked=True
        )
        ret = ListUpdateView(receipt).text

        t.assertEqual(ret, f'updated {source}/a-list.md')


class BackfillReceiptViewTests(TestCase):
    """Behavioral tests for battodo.present.BackfillReceiptView.text."""

    def setUp(t) -> None:
        source = source_dir(t)
        write(source, 'b-list', '- [ ] A task [ID:bb01ab]')
        write(
            source,
            'a-list',
            '- [ ] A task [ID:aa01ab]',
            '- [ ] Another task [ID:aa02ab]',
        )
        t.conf: Any = configured({'source_dir': str(source)})

    def test_count_per_changed_list_in_name_order(t) -> None:
        receipt = backfill_items(t.conf, NOW, front_end='cli')
        ret = BackfillReceiptView(receipt).text

        t.assertEqual(ret, 'a-list.md: stamped 2\nb-list.md: stamped 1')

    def test_nothing_to_backfill(t) -> None:
        backfill_items(t.conf, NOW, front_end='cli')

        receipt = backfill_items(t.conf, NOW, front_end='cli')
        ret = BackfillReceiptView(receipt).text

        t.assertEqual(ret, 'nothing to backfill')


class SourceReceiptViewTests(TestCase):
    """Behavioral tests for battodo.present.SourceReceiptView.text."""

    def setUp(t) -> None:
        directory = empty_dir(t)
        t.conf: Any = configured({'source_dir': str(directory)})
        t.resolved = directory.resolve()

    def test_initialized_directory(t) -> None:
        receipt = init_source(t.conf)
        ret = SourceReceiptView(receipt).text

        t.assertEqual(ret, f'initialized {t.resolved}')

    def test_already_initialized_directory(t) -> None:
        init_source(t.conf)

        receipt = init_source(t.conf)
        ret = SourceReceiptView(receipt).text

        t.assertEqual(ret, f'{t.resolved} is already initialized')


def a_source(t: TestCase, *items: str) -> tuple[Any, Path]:
    """The configuration of a source with one list, and its directory.

    `items` follow the one task of the list, so an indented one is a
    subtask of it.
    """
    source = source_dir(t)
    write(source, 'a-list', '- [ ] A task [P:3] [ID:ta01ab]', *items)
    return configured({'source_dir': str(source)}), source
