"""Round-trip tests for a list that changes while a write runs.

Another program, such as an editor or a sync, can change a list between
two reads of one command.
"""

from collections.abc import Callable
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tests.integration.lists_test import source_dir, write
from tests.integration.refusal_order_test import held

from .cli_runner import run_cli


def read_then(
    change: Callable[[Path], object], unread: list[Path]
) -> Callable[..., str]:
    """A `Path.read_text` that runs `change` on each `unread` file once read.

    The file leaves `unread`.
    """
    read_text = Path.read_text

    def read(path: Path, encoding: str | None = None) -> str:
        text = read_text(path, encoding=encoding)
        if path in unread:
            unread.remove(path)
            change(path)
        return text

    return read


class ListChangeTests(TestCase):
    """Round-trip tests for a write into a list that changes meanwhile."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'b-list', '- [ ] An open task [ID:bb02bb]')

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
