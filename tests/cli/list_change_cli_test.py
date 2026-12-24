"""Round-trip tests for a list that changes while a write runs.

Another program, such as an editor or a sync, can change a list between
two reads of one command.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.integration.lists_test import write
from tests.integration.refusal_order_test import held
from tests.sources import source_dir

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
        return run_cli(list(args), {SOURCE_VAR: str(t.source)})

    def test_list_removed(t) -> None:
        """A refused move leaves every file as it was."""
        # The note adds the first event.
        t.run_cli('task', 'bb02bb', 'note', 'A note')
        before = held(t.source)
        target = write(t.source, 'a-list', '- [ ] A task')
        unread = [target]

        with patch.object(Path, 'read_text', read_then(Path.unlink, unread)):
            out, err, code = t.run_cli(
                'task', 'bb02bb', 'update', '--list', 'a-list'
            )

        t.assertEqual(unread, [])
        t.assertEqual(out, '')
        t.assertEqual(
            err,
            f"'{target}' changed after btodo read it: read the list again, "
            'then repeat the change\n',
        )
        t.assertEqual(code, 1)
        t.assertEqual(held(t.source), before)

    def test_heading_removed(t) -> None:
        """A list that takes no task any more keeps its new text."""
        write(t.source, 'c-list', '- [ ] A closed task [ID:cc03cc]')
        t.run_cli('task', 'cc03cc', 'done')
        before = held(t.source)
        cases = {
            'add': ('list', 'a-list', 'add', 'A new task'),
            'a move': ('task', 'bb02bb', 'update', '--list', 'a-list'),
            'a reopen': ('task', 'cc03cc', 'update', '--list', 'a-list'),
        }

        for label, args in cases.items():
            with t.subTest(label):
                target = write(t.source, 'a-list', '- [ ] A task')
                unread = [target]
                read = read_then(remove_heading, unread)

                with patch.object(Path, 'read_text', read):
                    out, err, code = t.run_cli(*args)

                t.assertEqual(unread, [])
                t.assertEqual(
                    err,
                    f"'{target}' changed after btodo read it: read the list "
                    'again, then repeat the change\n',
                )
                t.assertEqual(code, 1)
                t.assertEqual(out, '')
                t.assertEqual(
                    target.read_text(encoding='utf-8'),
                    '# a-list\n\n## Later\n\n- [ ] A task\n',
                )
                target.unlink()
                t.assertEqual(held(t.source), before)
