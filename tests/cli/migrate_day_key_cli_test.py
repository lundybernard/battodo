"""Tests for `scripts/migrate_day_key.py`.

Each test runs the script as a user runs it.
"""

from datetime import datetime
from json import dumps, loads
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ
from tests.import_script import SCRIPT as IMPORT_SCRIPT
from tests.import_script import run_script, tree
from tests.journals import ENVELOPE, SNAPSHOT
from tests.sources import empty_dir, source_dir, write

from .failed_write_cli_test import run_on
from .source_link_cli_test import OWN_PATHS, refusal, replace_by_link
from .source_lock_cli_test import SHORT, locked

SCRIPT = IMPORT_SCRIPT.with_name('migrate_day_key.py')
LOG = '.journal/log.jsonl'
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
TASKS = (
    '- [ ] A task with an attribute [ID:at01ab]',
    '- [ ] A completed_on task [ID:sc01ab]',
    '- [ ] A repeating task [DUE:2026-08-03] [REPEAT:7d] [ID:rp01ab]',
    '- [ ] A reopened task [ID:ro01ab]',
    '- [ ] A task closed with no day [ID:nd01ab]',
)
IDS = ('at01ab', 'sc01ab', 'rp01ab', 'ro01ab', 'nd01ab')
WRITES = (
    ('at01ab', 'done', '--date', '2026-08-01', '--attrs', 'completed_on=x'),
    ('sc01ab', 'done', '--scratch', '--date', '2026-08-02'),
    ('rp01ab', 'done', '--date', '2026-08-03'),
    ('ro01ab', 'done', '--date', '2026-08-04'),
    ('ro01ab', 'update'),
    ('nd01ab', 'done'),
)
REFUSED = 'refused, nothing is written'
FORM = (
    'the line is not in the form that btodo writes\n'
    'report the line, and do not edit it by hand'
)
FOUR = '4 records change: `completed_on` becomes `date`\n'
TWO = '2 records change: `completed_on` becomes `date`\n'
DRY = 'dry run: nothing is written\n'
STAYS = '1 lines stay as they are\n'


def a_line(**payload: Any) -> str:
    """One line of a journal: a close with `payload`."""
    close = {'delta': {'done': [False, True]}, 'snapshot': SNAPSHOT}
    record = {'type': 'TaskCompleted', 'payload': close | payload}
    return dumps(ENVELOPE | record) + '\n'


GOOD = a_line(completed_on='2026-08-01', attrs={'note': 'completed_on'})
MOVED = a_line(date='2026-08-01', attrs={'note': 'completed_on'})
NO_RECORD = 'the line holds no record'
NO_DATE = '`completed_on` is no plain date'
BOTH = 'the payload holds `date` too'
# Each line that the script reports and leaves as it is, and the reason.
REPORTED = {
    'a number': (a_line(completed_on=5), f'{NO_DATE}: 5'),
    'no value': (a_line(completed_on=None), f'{NO_DATE}: None'),
    'a text that is no date': (
        a_line(completed_on='soon'),
        f"{NO_DATE}: 'soon'",
    ),
    'a long text': (
        a_line(completed_on='x' * 50),
        f"{NO_DATE}: '{'x' * 39}...",
    ),
    'another form of a date': (
        a_line(completed_on='20260801'),
        f"{NO_DATE}: '20260801'",
    ),
    'a date too': (a_line(completed_on='2026-08-01', date='2026-08-01'), BOTH),
    'a date of None too': (a_line(completed_on='2026-08-01', date=None), BOTH),
    'a cut line': (f'{GOOD[:60]}\n', NO_RECORD),
    'a value that is no object': ('5\n', NO_RECORD),
    # The byte 0xff, as `surrogateescape` decodes it.
    'a byte that is not UTF-8': (GOOD.replace('A task', '\udcff'), NO_RECORD),
}
# Each line that the script cannot write back byte for byte.
OTHER_FORMS = {
    'no space after a colon': GOOD.replace('": ', '":'),
    'a letter that btodo escapes': GOOD.replace('A task', 'caf\u00e9'),
    'one key twice': GOOD.replace('{"seq": 1', '{"seq": 1, "seq": 1'),
    'a carriage return': GOOD.replace('\n', '\r\n'),
}


class DryRunTests(TestCase):
    """Round-trip tests for a run without `--write`."""

    maxDiff = None

    def test_count(t) -> None:
        source = an_old_source(t)
        before = tree(source)

        ret = run_script(str(source), script=SCRIPT)

        t.assertEqual(ret, (f'{FOUR}{DRY}', '', None))
        t.assertEqual(tree(source), before)

    def test_no_old_key(t) -> None:
        source = a_source_of(t, MOVED + a_line())
        before = tree(source)

        ret = run_script(str(source), script=SCRIPT)

        t.assertEqual(ret, ('nothing to migrate\n', '', None))
        t.assertEqual(tree(source), before)

    def test_reported_line(t) -> None:
        for name, (line, reason) in REPORTED.items():
            with t.subTest(f'reports {name}'):
                source = a_source_of(t, GOOD + line + GOOD)

                ret = run_script(str(source), script=SCRIPT)

                report = f'{LOG}:2: stays as it is: {reason}\n'
                t.assertEqual(ret, (f'{report}{STAYS}{TWO}{DRY}', '', None))

    @patch('battodo.lock.WAIT', SHORT)
    def test_held_lock(t) -> None:
        source = a_source_of(t, GOOD)
        before = tree(source)

        with locked(source):
            ret = run_script(str(source), script=SCRIPT)

        message = f"'{source}' is in use by another btodo: try again"
        t.assertEqual(ret, ('', '', message))
        t.assertEqual(tree(source), before)


class RefusalTests(TestCase):
    """Round-trip tests for a source that the script refuses."""

    maxDiff = None

    def test_other_form(t) -> None:
        for name, line in OTHER_FORMS.items():
            with t.subTest(f'refuses {name}'):
                source = a_source_of(t, GOOD + line)
                before = tree(source)

                ret = run_script(str(source), script=SCRIPT)

                message = f'{REFUSED}: {LOG}:2: {FORM}'
                t.assertEqual(ret, ('', '', message))
                t.assertEqual(tree(source), before)

    def test_link(t) -> None:
        for own in OWN_PATHS:
            with t.subTest(own=own):
                source, outside = a_source_of(t, GOOD), empty_dir(t)
                write(source, 'a-list', *TASKS)
                (source / 'completed.md').touch()
                replace_by_link(source / own, outside)
                before = tree(outside)

                ret = run_script(str(source), script=SCRIPT)

                message = f'{REFUSED}: {refusal(source, own)}'
                t.assertEqual(ret, ('', '', message))
                t.assertTrue((source / own).is_symlink())
                t.assertEqual(tree(outside), before)

    def test_no_history_file(t) -> None:
        directory = empty_dir(t).resolve()

        ret = run_script(str(directory), script=SCRIPT)

        message = (
            f"{REFUSED}: '{directory}' is not a btodo source: "
            'initialize it, or correct source_dir'
        )
        t.assertEqual(ret, ('', '', message))
        t.assertEqual([*directory.iterdir()], [])


def an_old_source(t: TestCase) -> Path:
    """A source whose closes hold their day in `completed_on`.

    btodo writes each record. The first one gets the null hash fields of an
    old record, and the last one, a close, loses its day.
    """
    source = source_dir(t).resolve()
    write(source, 'a-list', *TASKS)
    with patch(CLOCK, autospec=True) as clock:
        clock.now.return_value = FROZEN
        for args in WRITES:
            _, err, code = run_on(source, 'task', *args)
            t.assertEqual((err, code), ('', 0))
    lines = (source / LOG).read_text().splitlines()
    records = [_aged(loads(line)) for line in lines]
    records[0] |= {'prev_hash': None, 'hash': None}
    del records[-1]['payload']['completed_on']
    text = ''.join(f'{dumps(record)}\n' for record in records)
    (source / LOG).write_text(text)
    return source


def _aged(record: dict[str, Any]) -> dict[str, Any]:
    """The record with its day under the old key, in the same place."""
    payload = {
        'completed_on' if key == 'date' else key: value
        for key, value in record['payload'].items()
    }
    return record | {'payload': payload}


def a_source_of(t: TestCase, journal: str) -> Path:
    """A source whose journal is `journal`."""
    source = source_dir(t).resolve()
    (source / LOG).write_bytes(journal.encode(errors='surrogateescape'))
    return source
