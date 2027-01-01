"""Behavioral tests for the text views of a stored control character.

A source can hold one from before the writes refused it. Each text view
shows it as a replacement character.
"""

from typing import Any
from unicodedata import category
from unittest import TestCase

from battodo.completed import Digest
from battodo.lib import (
    backfill_items,
    complete_item,
    create_list,
    init_source,
    update_item,
    update_list,
)
from battodo.lists import TodoSource
from battodo.present import (
    BackfillReceiptView,
    CloseReceiptView,
    DigestView,
    HistoryView,
    ItemView,
    ListCreationView,
    ListUpdateView,
    SourceReceiptView,
    TaskReceiptView,
    View,
)
from battodo.view import Selection
from tests.digests import UTC_MORNING, a_log_source
from tests.environment import NOW, configured
from tests.histories import history_of
from tests.items import read
from tests.journals import a_record, write_journal
from tests.sources import empty_dir, source_dir, write

# An escape sequence, a NUL and a C1 character, and what a view shows.
STORED = '\x1b[2J\x00\x9b'
SHOWN = '\N{REPLACEMENT CHARACTER}[2J' + '\N{REPLACEMENT CHARACTER}' * 2


class StoredControlTests(TestCase):
    """Behavioral tests for the text views of battodo.present."""

    maxDiff = None

    def assert_shown(t, ret: str, expected: str) -> None:
        """The text holds what a view shows, and no control character."""
        t.assertIn(expected, ret)
        found = {each for each in ret if category(each) == 'Cc'}
        t.assertLessEqual(found, {'\n'})

    def test_view(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', f'- [ ] A{STORED} task [P:3]')

        ret = View(Selection(TodoSource(source), NOW, show_all=False)).text

        t.assert_shown(ret, f'  A{SHOWN} task')

    def test_digest(t) -> None:
        log = f'2026-08-04 | a{STORED}list | DONE | A{STORED} task [P:3]\n'
        source = a_log_source(t, log)

        ret = DigestView(Digest(source, UTC_MORNING, period='week')).text

        t.assert_shown(ret, f'── A{SHOWN.lower()}list ─')
        t.assert_shown(ret, f'  2026-08-04  A{SHOWN} task')

    def test_history(t) -> None:
        source = source_dir(t)
        record = a_record(
            'TaskCompleted',
            'st01ab',
            snapshot={'title': f'A{STORED} task'},
            # A journal can hold a line feed too.
            attrs={'note': f'A{STORED}\nnote'},
            completed_on='2026-10-02',
        )
        envelope = {'seq': 1, 'recorded_at': record['occurred_at']}
        write_journal(source, [record | envelope])

        ret = HistoryView(history_of(source, 'st01ab')).text

        t.assertEqual(
            ret,
            f'A{SHOWN} task [ID:st01ab]\n'
            '  2026-10-02  TaskCompleted\n'
            f'    note=A{SHOWN}\N{REPLACEMENT CHARACTER}note',
        )

    def test_item(t) -> None:
        source = source_dir(t)
        write(
            source,
            'a-list',
            f'- [ ] A{STORED} task [TAGS:a{STORED}] [ID:st01ab]',
            f'      A\t{STORED}line.',
            f'  - [ ] A{STORED} step',
        )

        ret = ItemView(read(source, 'st01ab')).text

        for expected in (
            f'A{SHOWN} task\n',
            f'  TAGS         a{SHOWN}\n',
            f'  description  A\N{REPLACEMENT CHARACTER}{SHOWN}line.\n',
            f'    [ ] A{SHOWN} step',
        ):
            with t.subTest(expected):
                t.assert_shown(ret, expected)

    def test_task_receipts(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', f'- [ ] A{STORED} task [P:3] [ID:st01ab]')
        conf: Any = configured({'source_dir': str(source)})

        with t.subTest('an update'):
            receipt = update_item(
                conf, NOW, front_end='cli', selector='st01ab', priority='5'
            )
            ret = TaskReceiptView(receipt).text
            t.assert_shown(ret, f'- [ ] A{SHOWN} task [P:5] [ID:st01ab]\n')

        with t.subTest('a close'):
            receipt = complete_item(
                conf, NOW, front_end='cli', selector='st01ab'
            )
            ret = CloseReceiptView(receipt).text
            t.assert_shown(ret, f'| DONE | A{SHOWN} task [P:5]')

    def test_backfill_receipt(t) -> None:
        source = source_dir(t)
        # A file whose name holds a control character is no list.
        name = 'a\N{RIGHT-TO-LEFT OVERRIDE}list'
        write(source, name, '- [ ] A task [ID:st01ab]')
        conf: Any = configured({'source_dir': str(source)})

        receipt = backfill_items(conf, NOW, front_end='cli')
        ret = BackfillReceiptView(receipt).text

        t.assert_shown(ret, 'a\ufffdlist.md: stamped 1')

    def test_path_receipts(t) -> None:
        source = empty_dir(t).resolve() / f'a{STORED.replace(chr(0), "")}'
        source.mkdir()
        shown = f'{source.parent}/a{SHOWN[:-1]}'
        conf: Any = configured({'source_dir': str(source)})

        with t.subTest('a new source'):
            ret = SourceReceiptView(init_source(conf)).text
            t.assert_shown(ret, f'initialized {shown}')

        with t.subTest('a new list'):
            created = create_list(conf, front_end='cli', list_name='a-list')
            ret = ListCreationView(created).text
            t.assert_shown(ret, f'created {shown}/a-list.md')

        with t.subTest('a changed list'):
            updated = update_list(
                conf, front_end='cli', list_name='a-list', parked=True
            )
            ret = ListUpdateView(updated).text
            t.assert_shown(ret, f'updated {shown}/a-list.md')
