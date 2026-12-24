"""CLI tests for a `done` that cannot write a file: no file changes."""

from datetime import date
from pathlib import Path
from unittest import TestCase

from battodo.journal import Journal
from tests.sources import file_texts, source_dir, write

from .failed_write_cli_test import run_on
from .move_failure_cli_test import make_read_only

# Each case: the task to close, by what the close does.
CASES = {
    'a plain task leaves its list': '- [ ] A task [ID:ta01ab]',
    'a repeating task is rescheduled': (
        '- [ ] A task [DUE:2026-08-05] [REPEAT:7d] [ID:ta01ab]'
    ),
}
CLOSE = ['task', 'ta01ab', 'done', '--date', '2026-08-05']
OLD_RECORD = '2026-08-01 | a-list | DONE | An old task\n'


class FailedCloseTests(TestCase):
    """CLI tests for the files of a source after a `done` that fails."""

    def test_read_only_log(t) -> None:
        """No file changes, and the same command works later."""
        for name, task in CASES.items():
            with t.subTest(name):
                source = source_dir(t)
                write(source, 'a-list', task)
                log = source / 'completed.md'
                log.write_text(OLD_RECORD, encoding='utf-8')
                before = file_texts(source)
                make_read_only(t, log)

                failed = run_on(source, *CLOSE)
                after = file_texts(source)
                log.chmod(0o644)
                out, err, code = run_on(source, *CLOSE)

                refusal = f"[Errno 13] Permission denied: '{log}'\n"
                logged = log.read_text(encoding='utf-8')
                t.assertEqual(failed, ('', refusal, 1))
                t.assertEqual(after, before)
                t.assertEqual((err, code), ('', 0))
                t.assertEqual(logged, OLD_RECORD + out)
                t.assertEqual(closed_on(source), [date(2026, 8, 5)])

    def test_read_only_list(t) -> None:
        """No file changes, and a log that was not there is empty."""
        for name, task in CASES.items():
            with t.subTest(name):
                source = source_dir(t)
                listed = write(source, 'a-list', task)
                before = file_texts(source)
                make_read_only(t, listed)

                ret = run_on(source, *CLOSE)

                refusal = f"[Errno 13] Permission denied: '{listed}'\n"
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(
                    file_texts(source), before | {'completed.md': ''}
                )


def closed_on(source: Path) -> list[date]:
    """The day of each close that the journal of `source` holds."""
    return [
        date.fromisoformat(event['payload']['completed_on'])
        for event in Journal(source).events
    ]
