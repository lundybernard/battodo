"""Behavioral tests for the warnings that belong to a call of the library."""

from typing import Any
from unittest import TestCase

from battodo import lib
from battodo.lib import get_journal_warning, get_list_warnings
from tests.environment import configured
from tests.import_script import run_script
from tests.sources import empty_dir, source_dir, write

WRITES = (
    'add_item',
    'add_subtask',
    'annotate_item',
    'backfill_items',
    'complete_item',
    'create_list',
    'update_item',
    'update_list',
)
# The functions of `lib` that no warning comes before.
NO_CALLS = {'get_journal_warning', 'get_list_warnings', 'item_count'}


class WarningTests(TestCase):
    """Behavioral tests for the warning functions of battodo.lib."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', '- [ ] A task [ID:ta01ab]')
        backup = str(empty_dir(t) / 'copy')
        _, err, code = run_script(str(t.source), '--write', '--backup', backup)
        # Without the import, the lists have no warning.
        t.assertEqual((err, code), ('', None))

    def test_call(t) -> None:
        """An unreadable journal line and an edited list warn each once."""
        write(t.source, 'a-list', '- [ ] An edited task [ID:ta01ab]')
        log = t.source / '.journal' / 'log.jsonl'
        log.write_text(f'{log.read_text()}{{"seq": 3, "event\n')
        conf: Any = configured({'source_dir': str(t.source)})
        lines = len(log.read_text().splitlines())
        skipped = f'warning: {log}: skipped each unreadable line: {lines}'
        edited = (
            "warning: 'a-list.md':5: '- [ ] An edited task [ID:ta01ab]', "
            "but the journal has '- [ ] A task [ID:ta01ab]'; "
            'btodo reads the journal'
        )
        # Each case: the journal warning, the list warnings.
        cases: dict[str, tuple[str | None, list[str]]] = {
            **dict.fromkeys(WRITES, (skipped, [edited])),
            'get_view': (None, [skipped, edited]),
            'get_item': (None, [skipped, edited]),
            'get_lists': (None, [skipped, edited]),
            'get_history': (skipped, []),
            'get_closed_tasks': (skipped, []),
            'get_completed': (None, []),
            'get_manual': (None, []),
            'init_source': (None, []),
        }

        for name, expected in cases.items():
            with t.subTest(name):
                journal_warning = get_journal_warning(conf, call=name)
                list_warnings = get_list_warnings(conf, call=name)

                t.assertEqual((journal_warning, list_warnings), expected)

        with t.subTest('the cases hold each function of the library'):
            functions = {
                name
                for name in lib.__all__
                    if name.islower()
            }  # fmt: skip
            t.assertEqual(functions - NO_CALLS, cases.keys())
