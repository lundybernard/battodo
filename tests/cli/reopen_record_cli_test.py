"""CLI tests for the reopen of a task that only its record holds.

Each test closes tasks with `done`, opens one with `update`, and compares
the whole text of the list.
"""

from pathlib import Path
from typing import Any
from unittest import TestCase

from tests.integration.lists_test import source_dir, write

from .cli_runner import run_cli
from .reopen_line_cli_test import cli_update


class ReopenRecordTests(TestCase):
    """CLI tests for `update` on a task whose line left its list."""

    maxDiff = None

    def test_later_step(t) -> None:
        """A step that is not the first opens, and its parent with it."""
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A task that stays [P:1] [ID:ts01ab]',
            '- [ ] A chore [P:2] [ID:ch02cd]',
            '  - [ ] A first step [ID:fs03ef]',
            '  - [ ] A second step [ID:ss04gh]',
        )
        cli_done(source, 'fs03ef')
        cli_done(source, 'ss04gh')

        ret = cli_update(source, 'ss04gh')

        written = path.read_text(encoding='utf-8')
        line = '  - [ ] A second step [ID:ss04gh]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            written,
            '# a-list\n\n## Open\n\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n'
            '- [ ] A chore [P:2] [ID:ch02cd]\n'
            '  - [x] A first step [ID:fs03ef]\n'
            '  - [ ] A second step [ID:ss04gh]\n',
        )

    def test_empty_value(t) -> None:
        """A field with an empty value stays on the line."""
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A task that stays [P:1] [ID:ts01ab]',
            '- [ ] A chore [P:] [ID:ch02cd]',
        )
        cli_done(source, 'ch02cd')

        ret = cli_update(source, 'ch02cd')

        written = path.read_text(encoding='utf-8')
        line = '- [ ] A chore [P:] [ID:ch02cd]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            written,
            '# a-list\n\n## Open\n\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n'
            '- [ ] A chore [P:] [ID:ch02cd]\n',
        )


def cli_done(source: Path, *args: str) -> tuple[str, str, Any]:
    """The stdout, the stderr and the exit code of `btodo done`."""
    return run_cli(['done', *args], {'BATTODO_VIEW_SOURCE_DIR': str(source)})
