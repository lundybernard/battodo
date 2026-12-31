"""Tests for `scripts/migrate_day_key.py`.

Each test runs the script as a user runs it.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from errno import EEXIST, ENOENT, ENOSPC
from json import dumps, loads
from os import strerror
from pathlib import Path
from stat import S_IMODE
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

from battodo.journal_event import JournalEvent
from battodo.mutate.replacement import Replacement
from tests.environment import CLOCK, TZ
from tests.import_script import SCRIPT as IMPORT_SCRIPT
from tests.import_script import run_script, tree
from tests.journals import ENVELOPE, SNAPSHOT
from tests.sources import empty_dir, source_dir, write

from .failed_write_cli_test import run_on
from .import_lists_cli_test import in_turn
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
DIFFERS = 'the record has another value or another day'
NO_SPACE = OSError(ENOSPC, strerror(ENOSPC), 'a-path')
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


class ArgumentTests(TestCase):
    """Round-trip tests for the arguments that the script refuses."""

    def test_arguments(t) -> None:
        source = a_source_of(t, GOOD)
        before = tree(source)
        above, missing, inside = empty_dir(t), source / 'no', source / 'copy'
        link = above / 'link'
        link.symlink_to(source)
        write = [str(source), '--write']
        cases = {
            'a missing source': (
                [str(missing)],
                f'{missing} is not a directory',
            ),
            'a write without a backup': (write, '--write needs --backup'),
            'a backup in the source': (
                [*write, '--backup', str(inside)],
                f'{inside} is in the source directory',
            ),
            'a backup in the source, through a link': (
                [*write, '--backup', str(link / 'copy')],
                f'{link / "copy"} is in the source directory',
            ),
            'a backup directory that exists': (
                [*write, '--backup', str(above)],
                f'{above} exists',
            ),
        }
        for name, (args, refused) in cases.items():
            with t.subTest(f'refuses {name}'):
                out, err, code = run_script(*args, script=SCRIPT)

                last = err.splitlines()[-1]
                t.assertEqual(last, f'migrate_day_key.py: error: {refused}')
                t.assertEqual((out, code), ('', 2))
                t.assertEqual(tree(source), before)


class WriteTests(TestCase):
    """Round-trip tests for a run with `--write`."""

    maxDiff = None

    def setUp(t) -> None:
        with patch('battodo.journal._utc_now', autospec=True) as now:
            now.return_value = FROZEN.astimezone(UTC).isoformat()
            t.source = an_old_source(t)
        t.log = t.source / LOG
        t.before = tree(t.source)
        t.old = t.log.read_text()
        # The attribute of that name has the value `x`, and it stays.
        t.new = t.old.replace('"completed_on": "2026', '"date": "2026')
        t.backup = empty_dir(t) / 'backup'
        t.args = [str(t.source), '--write', '--backup', str(t.backup)]

    def test_write(t) -> None:
        ret = run_script(*t.args, script=SCRIPT)

        t.assertEqual(ret, (f'{FOUR}{written(4, t.backup)}', '', None))
        t.assertEqual(tree(t.source), {**t.before, LOG: t.new.encode()})
        t.assertEqual(tree(t.backup), {'log.jsonl': t.old.encode()})

    def test_history(t) -> None:
        before = histories(t.source)

        _, _, code = run_script(*t.args, script=SCRIPT)
        ret = histories(t.source)

        t.assertIsNone(code)
        t.assertNotIn('"completed_on": "2026', t.log.read_text())
        t.assertEqual(ret, before)
        t.assertEqual(
            [before[task] for task in IDS],
            [
                ['2026-08-01'],
                ['2026-08-02'],
                ['2026-08-03'],
                ['2026-08-05', '2026-08-04'],
                # The day of the write, for a close that holds none.
                ['2026-08-05'],
            ],
        )

    def test_second_run(t) -> None:
        run_script(*t.args, script=SCRIPT)
        after = tree(t.source)
        second = t.backup.with_name('second')
        runs = {
            'a dry run': [str(t.source)],
            'a write': [*t.args[:-1], str(second)],
        }
        for name, args in runs.items():
            with t.subTest(f'{name} has nothing to migrate'):
                ret = run_script(*args, script=SCRIPT)

                t.assertEqual(ret, ('nothing to migrate\n', '', None))
                t.assertNotEqual(after, t.before)
                t.assertEqual(tree(t.source), after)
                t.assertFalse(second.exists())

    def test_reported_line(t) -> None:
        for number, (line, reason) in enumerate(REPORTED.values()):
            with t.subTest(reason=reason, number=number):
                journal = GOOD + line + GOOD
                t.log.write_bytes(journal.encode(errors='surrogateescape'))
                backup = t.backup / str(number)

                ret = run_script(*t.args[:-1], str(backup), script=SCRIPT)

                report = f'{LOG}:2: stays as it is: {reason}\n{STAYS}'
                done = f'{report}{TWO}{written(2, backup)}'
                t.assertEqual(ret, (done, '', None))
                new = (MOVED + line + MOVED).encode(errors='surrogateescape')
                t.assertEqual(t.log.read_bytes(), new)

    def test_other_form(t) -> None:
        t.log.write_text(GOOD + OTHER_FORMS['no space after a colon'])
        before = tree(t.source)

        _, _, code = run_script(*t.args, script=SCRIPT)

        t.assertEqual(
            code,
            f'{REFUSED}: {LOG}:2: {FORM}',
        )
        t.assertEqual(tree(t.source), before)
        t.assertFalse(t.backup.exists())

    def test_private_journal(t) -> None:
        t.log.chmod(0o600)

        run_script(*t.args, script=SCRIPT)

        for path in (t.log, t.backup / 'log.jsonl'):
            mode = S_IMODE(path.stat().st_mode)
            t.assertEqual(mode, 0o600)

    @patch('battodo.lock.WAIT', SHORT)
    def test_held_lock(t) -> None:
        with locked(t.source):
            ret = run_script(*t.args, script=SCRIPT)

        message = f"'{t.source}' is in use by another btodo: try again"
        t.assertEqual(ret, ('', '', message))
        t.assertEqual(tree(t.source), t.before)
        t.assertFalse(t.backup.exists())

    def test_failed_plan(t) -> None:
        """A plan that fails the check stops the run before any write."""
        runs = {'a dry run': t.args[:1], 'a write': t.args}
        for name, args in runs.items():
            with t.subTest(f'refuses {name}'):
                with patch.object(
                    JournalEvent, 'day', new_callable=PropertyMock
                ) as day:
                    # The day before the migration, and the day after it.
                    day.side_effect = [FROZEN.date(), None]
                    ret = run_script(*args, script=SCRIPT)

                message = f'{REFUSED}: {LOG}:1: {DIFFERS}'
                t.assertEqual(ret, ('', '', message))
                t.assertEqual(tree(t.source), t.before)
                t.assertFalse(t.backup.exists())

    def test_change_during_the_run(t) -> None:
        # A sync tool takes no lock.
        def change_and_copy(source: Path, backup: Path, **_: Any) -> None:
            t.log.write_text(GOOD)
            backup.mkdir()
            (backup / 'log.jsonl').write_text(GOOD)

        with patch('shutil.copytree', autospec=True) as copy:
            copy.side_effect = change_and_copy
            _, _, code = run_script(*t.args, script=SCRIPT)

        t.assertEqual(code, f'{REFUSED}: the journal changed during the run')
        t.assertEqual(tree(t.source), {**t.before, LOG: GOOD.encode()})

    @patch.object(Replacement, 'write', autospec=True)
    def test_failed_write(t, write: MagicMock) -> None:
        write.side_effect = NO_SPACE

        _, _, code = run_script(*t.args, script=SCRIPT)

        t.assertEqual(code, f'{REFUSED}: {NO_SPACE}')
        t.assertEqual(tree(t.source), t.before)

    def test_failed_check(t) -> None:
        """A difference after the write puts the backup back."""
        # What another program makes of the new journal.
        cases = {
            'the old journal': (
                lambda _: t.old,
                'the journal is as it was before the write',
            ),
            'a lost line': (
                lambda text: text[text.index('\n') + 1 :],
                '6 lines, and 5 after the write',
            ),
            'another day': (
                lambda text: text.replace(
                    '"date": "2026-08-01"', '"date": "2026-08-09"'
                ),
                f'{LOG}:1: {DIFFERS}',
            ),
            'a payload that is no object': (
                lambda text: (
                    dumps(ENVELOPE | {'payload': 5}) + text[text.index('\n') :]
                ),
                f'{LOG}:1: {DIFFERS}',
            ),
        }
        for name, (edit, reason) in cases.items():
            with t.subTest(name):
                backup = t.backup / name
                effects = [t.write_and(edit), Replacement.write]

                with patch.object(
                    Replacement,
                    'write',
                    autospec=True,
                    side_effect=in_turn(effects),
                ):
                    out, _, code = run_script(
                        *t.args[:-1], str(backup), script=SCRIPT
                    )

                t.assertEqual((out, code), (FOUR, restored(reason, backup)))
                t.assertEqual(tree(t.source), t.before)
                t.assertEqual(
                    tree(backup),
                    {
                        'log.jsonl': t.old.encode(),
                        'log.jsonl.failed': edit(t.new).encode(),
                    },
                )

    def write_and(
        t, edit: Callable[[str], str]
    ) -> Callable[[Replacement], None]:
        """A write of the journal, and the `edit` of another program."""
        write = Replacement.write

        def write_other(replacement: Replacement) -> None:
            write(replacement)
            t.log.write_text(edit(t.log.read_text()))

        return write_other

    def test_error_in_the_check(t) -> None:
        """An error of any type after the write puts the backup back."""
        write = Replacement.write

        with patch.object(
            JournalEvent, 'day', new_callable=PropertyMock
        ) as day:

            def write_then_fail(replacement: Replacement) -> None:
                write(replacement)
                day.side_effect = MemoryError()

            with patch.object(
                Replacement,
                'write',
                autospec=True,
                side_effect=in_turn([write_then_fail, write]),
            ):
                _, _, code = run_script(*t.args, script=SCRIPT)

        t.assertEqual(code, restored('MemoryError()', t.backup))
        t.assertEqual(tree(t.source), t.before)

    def test_lost_journal(t) -> None:
        """A journal that is gone leaves nothing to keep."""
        write = Replacement.write

        def write_and_delete(replacement: Replacement) -> None:
            write(replacement)
            t.log.unlink()

        with patch.object(
            Replacement,
            'write',
            autospec=True,
            side_effect=in_turn([write_and_delete, write]),
        ):
            _, _, code = run_script(*t.args, script=SCRIPT)

        gone = OSError(ENOENT, strerror(ENOENT), str(t.log))
        t.assertEqual(
            code,
            f'the check after the write failed: {gone}\n'
            f'the backup {t.backup} is back in place',
        )
        t.assertEqual(tree(t.source), t.before)
        t.assertEqual(tree(t.backup), {'log.jsonl': t.old.encode()})

    def test_link_in_the_backup(t) -> None:
        """The copy of the failed journal goes through no link."""
        t.log.with_name('log.jsonl.failed').symlink_to('log.jsonl')

        with patch.object(
            Replacement,
            'write',
            autospec=True,
            side_effect=t.write_and(lambda _: ''),
        ):
            _, _, code = run_script(*t.args, script=SCRIPT)

        link = t.backup / 'log.jsonl.failed'
        exists = OSError(EEXIST, strerror(EEXIST), str(link))
        t.assertEqual(code, t.not_restored(exists))
        t.assertTrue(link.is_symlink())
        t.assertEqual((t.backup / 'log.jsonl').read_text(), t.old)
        t.assertEqual(t.log.read_text(), '')

    def test_failed_restore(t) -> None:
        def write_nothing(replacement: Replacement) -> None:
            t.log.write_text('')

        with patch.object(
            Replacement,
            'write',
            autospec=True,
            side_effect=in_turn([write_nothing, no_space]),
        ):
            _, _, code = run_script(*t.args, script=SCRIPT)

        t.assertEqual(code, t.not_restored(NO_SPACE))

    def not_restored(t, failure: OSError) -> str:
        """The message where an empty journal fails, and the restore too."""
        return (
            'the check after the write failed: '
            '6 lines, and 0 after the write\n'
            f'the backup is not back in place: {failure}\n'
            f'keep a copy of {t.log}, '
            f'then copy {t.backup / "log.jsonl"} over it'
        )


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


def written(count: int, backup: Path) -> str:
    """The last line of a run that changed `count` records."""
    return f'changed {count} records; the backup is {backup}\n'


def restored(reason: str, backup: Path) -> str:
    """The message of a run whose check after the write fails."""
    return (
        f'the check after the write failed: {reason}\n'
        f'the journal that failed is {backup / "log.jsonl.failed"}\n'
        f'the backup {backup} is back in place'
    )


def histories(source: Path) -> dict[str, list[str]]:
    """The day of each entry that `history` shows, by the id of the task."""
    days = {}
    for task in IDS:
        out, _, _ = run_on(source, 'task', task, 'history', '--format', 'json')
        days[task] = [entry['day'] for entry in loads(out)['entries']]
    return days


def no_space(*_: Any) -> None:
    """Fail as a write to a full disk does."""
    raise NO_SPACE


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
