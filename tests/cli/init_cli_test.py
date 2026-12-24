"""CLI tests for `init`, which makes a directory a source."""

from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.integration.lists_test import write
from tests.sources import empty_dir, source_dir

from .cli_runner import run_cli
from .damaged_journal_cli_test import RECORD
from .move_failure_cli_test import files

HISTORY = '.journal/log.jsonl'


class InitCommandTests(TestCase):
    """Round-trip tests for the `init` command."""

    maxDiff = None

    def test_new_source(t) -> None:
        root = empty_dir(t).resolve()
        cases = {
            'an empty directory': root,
            'a missing directory, below a missing one': root / 'a' / 'todo',
        }

        for label, source in cases.items():
            with t.subTest(label):
                ret = run_cli(['init'], {SOURCE_VAR: str(source)})

                t.assertEqual(ret, (f'initialized {source}\n', '', 0))
                t.assertEqual(files(source), {HISTORY: ''})

    def test_lists(t) -> None:
        """A directory that holds lists keeps them as they are."""
        source = empty_dir(t).resolve()
        write(source, 'a-list', '- [ ] A task with no id')
        before = files(source)

        ret = run_cli(['init'], {SOURCE_VAR: str(source)})

        t.assertEqual(ret, (f'initialized {source}\n', '', 0))
        t.assertEqual(files(source), before | {HISTORY: ''})

    def test_initialized_source(t) -> None:
        """A second `init` changes nothing, and says so."""
        source = source_dir(t).resolve()
        write(source, 'a-list', '- [ ] A task')
        (source / HISTORY).write_text(RECORD, encoding='utf-8')
        before = files(source)

        ret = run_cli(['init'], {SOURCE_VAR: str(source)})

        t.assertEqual(ret, (f'{source} is already initialized\n', '', 0))
        t.assertEqual(files(source), before)

    def test_relative_path(t) -> None:
        """The answer names the resolved path of the source."""
        source = empty_dir(t).resolve()
        # Each run starts in a temporary directory beside this one.
        env = {SOURCE_VAR: f'../{source.name}'}

        with t.subTest('a new source'):
            ret = run_cli(['init'], env)
            t.assertEqual(ret, (f'initialized {source}\n', '', 0))

        with t.subTest('an initialized source'):
            ret = run_cli(['init'], env)
            t.assertEqual(ret, (f'{source} is already initialized\n', '', 0))

    def test_wrong_time_zone(t) -> None:
        """`init` does not depend on the clock."""
        source = empty_dir(t).resolve()
        env = {
            SOURCE_VAR: str(source),
            'BATTODO_VIEW_TIME_ZONE': 'No/Such_Zone',
        }

        ret = run_cli(['init'], env)

        t.assertEqual(ret, (f'initialized {source}\n', '', 0))
