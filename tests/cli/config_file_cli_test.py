"""Tests for a run whose source directory comes from a config file.

`UserConfigFileTests` runs `view` with no source directory in the
environment and no `--conf` argument, so the config file in the user
config directory is the only place the source can come from. The output
is the same golden the environment-configured run produces.
`ConfigEnvironmentTests` selects an environment of a config file.
"""

from datetime import datetime
from json import loads
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import make_source, write

from .cli_runner import run_cli

DATA = Path(__file__).parent / 'data'
TODO_DIR = DATA / 'todo'
GOLDEN_DIR = DATA / 'golden'

# The instant every fixture date is relative to.
FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# The layout reads the terminal width from COLUMNS.
WIDTH = '80'


class UserConfigFileTests(TestCase):
    """Golden test for the `view` command run from a config file."""

    maxDiff = None

    def setUp(t) -> None:
        # Pin the clock: the rendered output depends on it.
        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.side_effect = FROZEN.astimezone

        home = TemporaryDirectory()
        t.addCleanup(home.cleanup)
        t.home = Path(home.name)
        t.config_home = t.home / '.config'
        config_file = t.config_home / 'battodo' / 'config.toml'
        config_file.parent.mkdir(parents=True)
        config_file.write_text(
            '[batconf]\n'
            'default_env = "test"\n'
            '\n'
            '[test.battodo]\n'
            f'source_dir = "{TODO_DIR}"\n'
            '\n'
            '[test.battodo.view]\n'
            'time_zone = "America/Los_Angeles"\n'
            'windows = "work=mon-fri 9-17; chores=mon-fri 17-21, '
            'sat-sun 10-20"\n'
            'always_active = "third-always-list, an-always-list, '
            'other-always-list"\n'
        )

    def test_view(t) -> None:
        """The view is built from the source the config file names."""
        env = {
            'COLUMNS': WIDTH,
            'HOME': str(t.home),
            'XDG_CONFIG_HOME': str(t.config_home),
        }
        out, err, code = run_cli(['view'], env)

        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        t.assertEqual(
            out,
            (GOLDEN_DIR / 'view.txt').read_text(encoding='utf-8'),
        )


class ConfigEnvironmentTests(TestCase):
    """Round-trip tests for the source that a config environment selects.

    Each source holds one list, and the name of the list tells which
    source the run reads.
    """

    maxDiff = None

    def setUp(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        t.home = Path(tmp.name)
        # `todo` in the home directory is the default source.
        for name in ('todo', 'dev', 'staging', 'variable'):
            source = make_source(t.home / name)
            write(source, f'{name}-list', '- [ ] A task')
        t.config_file = t.home / 'config.toml'
        t.config_file.write_text(
            '[batconf]\n'
            'default_env = "dev"\n'
            '\n'
            '[dev.battodo]\n'
            f'source_dir = "{t.home}/dev"\n'
            '\n'
            '[staging.battodo]\n'
            f'source_dir = "{t.home}/staging"\n'
            '\n'
            '[no-source.battodo.view]\n'
            'top = "1"\n'
            '\n'
            '[another-tool.another_tool]\n'
            'key = "a value"\n'
            '\n'
            '[old.battodo.view]\n'
            f'source_dir = "{t.home}/dev"\n',
            encoding='utf-8',
        )

    def view(t, *args: str, **env: str) -> tuple[str, str, object]:
        """Run `view` after the global `args`, with the temporary home."""
        return run_cli(
            [*args, 'view', '--format', 'json'], {'HOME': str(t.home)} | env
        )

    def test_source_dir(t) -> None:
        """The variable wins, then `--env`, `default_env` and the default."""
        file = {'BATTODO_CONFIG_FILE': str(t.config_file)}
        variable = {SOURCE_VAR: f'{t.home}/variable'}
        staging = ('--env', 'staging')
        cases = {
            'default_env names the environment': ((), file, 'dev-list'),
            '--env outranks default_env': (staging, file, 'staging-list'),
            '--env of a table with no source_dir: the default source': (
                ('--env', 'no-source'),
                file,
                'todo-list',
            ),
            '--env of an environment with no battodo table: the default '
            'source': (('--env', 'another-tool'), file, 'todo-list'),
            'the variable outranks --env': (
                staging,
                file | variable,
                'variable-list',
            ),
            '--env with no config file: the default source': (
                staging,
                {},
                'todo-list',
            ),
        }

        for label, (args, env, name) in cases.items():
            with t.subTest(label):
                out, err, code = t.view(*args, **env)

                t.assertEqual(err, '')
                t.assertEqual(code, 0)
                t.assertEqual(
                    [found['name'] for found in loads(out)['categories']],
                    [name],
                )

        with t.subTest('a name the file does not hold: reported, exit 1'):
            out, err, code = t.view('--env', 'no-env', **file)

            t.assertEqual(
                err,
                f'Config Environment "no-env" not found in {t.config_file}\n',
            )
            t.assertEqual(code, 1)
            t.assertEqual(out, '')

    def test_old_name(t) -> None:
        """A run that names the source by an old name reads no source."""
        text = (
            'view.source_dir is now source_dir, and BATTODO_VIEW_SOURCE_DIR '
            'is now BATTODO_SOURCE_DIR: rename it\n'
        )
        file = {'BATTODO_CONFIG_FILE': str(t.config_file)}
        variable = {'BATTODO_VIEW_SOURCE_DIR': f'{t.home}/variable'}
        cases = {
            'the old key': (('--env', 'old'), file),
            'the old variable': ((), variable),
            'the old variable beside the new key': ((), file | variable),
        }

        for label, (args, env) in cases.items():
            with t.subTest(label):
                ret = t.view(*args, **env)
                t.assertEqual(ret, ('', text, 1))

        with t.subTest('init creates no source'):
            missing = {'BATTODO_VIEW_SOURCE_DIR': f'{t.home}/missing'}

            ret = run_cli(['init'], {'HOME': str(t.home)} | missing)

            t.assertEqual(ret, ('', text, 1))
            t.assertFalse((t.home / 'missing').exists())

        with t.subTest('an empty old name reads as absent'):
            empty = {'BATTODO_VIEW_SOURCE_DIR': ''}

            out, err, code = t.view(**file, **empty)

            t.assertEqual((err, code), ('', 0))
            t.assertIn('dev-list', out)

        with t.subTest('a command that reads no source runs'):
            _, err, code = run_cli(['skill'], variable)
            t.assertEqual((err, code), ('', 0))
