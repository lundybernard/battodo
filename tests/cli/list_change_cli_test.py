"""Round-trip tests for a list that changes while a write runs.

Another program, such as an editor or a sync, can change a list between
two reads of one command.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ
from tests.integration.lists_test import source_dir, write
from tests.integration.refusal_order_test import held

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)


def read_then(
    change: Callable[[Path], object], unread: list[Path]
) -> Callable[..., str]:
    """A `Path.read_text` that runs `change` on each `unread` file once read.

    The file leaves `unread`.
    """
    read_text = Path.read_text

    def read(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        text = read_text(path, encoding=encoding, errors=errors)
        if path in unread:
            unread.remove(path)
            change(path)
        return text

    return read


def remove_heading(path: Path) -> None:
    """Rename the `## Open` heading of the list `path`."""
    path.write_text(path.read_text().replace('## Open', '## Later'))


class ListChangeTests(TestCase):
    """Round-trip tests for a write into a list that changes meanwhile."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'b-list', '- [ ] An open task [ID:bb02bb]')

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

    def run_cli(t, *args: str) -> tuple[str, str, object]:
        """Run `args` against the source."""
        return run_cli(list(args), {'BATTODO_VIEW_SOURCE_DIR': str(t.source)})

    def test_list_removed(t) -> None:
        """A refused move leaves every file as it was."""
        # The note starts the journal.
        t.run_cli('note', 'bb02bb', 'A note')
        before = held(t.source)
        target = write(t.source, 'a-list', '- [ ] A task')
        unread = [target]

        with patch.object(Path, 'read_text', read_then(Path.unlink, unread)):
            out, err, code = t.run_cli('update', 'bb02bb', '--list', 'a-list')

        t.assertEqual(unread, [])
        t.assertEqual(out, '')
        t.assertEqual(
            err, f"[Errno 2] No such file or directory: '{target}'\n"
        )
        t.assertEqual(code, 1)
        t.assertEqual(held(t.source), before)

    @patch(
        'battodo.lists.new_task_id',
        autospec=True,
        return_value='aa01aa',
    )
    def test_heading_removed(t, _new_task_id: object) -> None:
        """The task lands in the open section that the command read."""
        write(t.source, 'c-list', '- [ ] A closed task [ID:cc03cc]')
        t.run_cli('done', 'cc03cc')
        cases = {
            'add': (
                ('add', 'a-list', 'A new task'),
                '- [ ] A new task [ADDED:2026-08-05] [ID:aa01aa]',
            ),
            'a move': (
                ('update', 'bb02bb', '--list', 'a-list'),
                '- [ ] An open task [ID:bb02bb]',
            ),
            'a reopen': (
                ('update', 'cc03cc', '--list', 'a-list'),
                '- [ ] A closed task [ID:cc03cc]',
            ),
        }

        for label, (args, line) in cases.items():
            with t.subTest(label):
                target = write(t.source, 'a-list', '- [ ] A task')
                unread = [target]
                read = read_then(remove_heading, unread)

                with patch.object(Path, 'read_text', read):
                    out, err, code = t.run_cli(*args)

                t.assertEqual(unread, [])
                t.assertEqual(err, '')
                t.assertEqual(code, 0)
                t.assertEqual(out, f'{line}\n{target}\n')
                t.assertEqual(
                    target.read_text(encoding='utf-8'),
                    f'# a-list\n\n## Open\n\n- [ ] A task\n{line}\n',
                )
