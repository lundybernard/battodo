"""Round-trip tests for the source directory that each command reads.

Each test runs the console entry point in process on lists in a temporary
directory, and compares what the command answers.
"""

from pathlib import Path
from unittest import TestCase

from tests.integration.lists_test import source_dir

from .cli_runner import run_cli

SOURCE_VAR = 'BATTODO_VIEW_SOURCE_DIR'


class NoListsTests(TestCase):
    """Round-trip tests for each command on a source with no lists."""

    maxDiff = None

    def setUp(t) -> None:
        # The answer of `view` names the resolved path.
        t.source = source_dir(t).resolve()

    def assert_answers(t, source: Path, view_text: str) -> None:
        """Run each command on `source`: `backfill` alone succeeds."""
        env = {SOURCE_VAR: str(source)}
        no_task = "no open task matches 'a task'"
        refusals = {
            ('view',): view_text,
            ('show', 'a task'): no_task,
            ('history', 'a task'): "no task in the journal matches 'a task'",
            ('add', 'a-list', 'A task'): (
                f"no list named 'a-list' in {source}; available: "
            ),
            ('update', 'a task', '--priority', '1'): no_task,
            ('done', 'a task'): no_task,
            ('note', 'a task', 'A note'): no_task,
            ('completed',): f'completed log not found: {source}/completed.md',
        }

        for args, text in refusals.items():
            with t.subTest(args[0]):
                out, err, code = run_cli(list(args), env)

                t.assertEqual(err, f'{text}\n')
                t.assertEqual(code, 1)
                t.assertEqual(out, '')

        with t.subTest('backfill'):
            out, err, code = run_cli(['backfill'], env)

            t.assertEqual(out, 'nothing to backfill\n')
            t.assertEqual(code, 0)
            t.assertEqual(err, '')

    def test_answers(t) -> None:
        """`view` alone reports the directory, and no command writes."""
        with t.subTest(case='a missing directory'):
            missing = t.source / 'missing'

            t.assert_answers(
                missing, f'todo source directory not found: {missing}'
            )

            t.assertFalse(missing.exists())

        with t.subTest(case='an empty directory'):
            t.assert_answers(
                t.source,
                'no todo lists (no file with a "## Open" heading) '
                f'in: {t.source}',
            )

            written = list(t.source.iterdir())
            t.assertEqual(written, [])
