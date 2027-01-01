"""Tests for a run with a config file that names no environment."""

from json import loads
from unittest import TestCase

from tests.sources import empty_dir, make_source, write

from .cli_runner import run_cli


class NoEnvironmentTests(TestCase):
    """End-to-end tests for a config file without `default_env`."""

    def setUp(t) -> None:
        t.home = empty_dir(t)
        # `todo` in the home directory is the default source.
        write(make_source(t.home / 'todo'), 'default-list', '- [ ] A task')
        t.config_file = t.home / 'config.toml'

    def view(t, text: str, *args: str) -> tuple[str, str, object]:
        """Run `view` after the global `args`, with `text` as the file."""
        t.config_file.write_text(text, encoding='utf-8')
        env = {'HOME': str(t.home), 'BATTODO_CONFIG_FILE': str(t.config_file)}
        return run_cli([*args, 'view', '--format', 'json'], env)

    def test_empty(t) -> None:
        """A file that sets nothing leaves the defaults."""
        for label, text in (
            ('no text', ''),
            ('a comment alone', '# nothing is set\n'),
        ):
            with t.subTest(label):
                out, err, code = t.view(text)

                t.assertEqual((err, code), ('', 0))
                t.assertEqual(
                    [found['name'] for found in loads(out)['categories']],
                    ['default-list'],
                )

        with t.subTest('the user config file'):
            config_home = t.home / '.config'
            user_file = config_home / 'battodo' / 'config.toml'
            user_file.parent.mkdir(parents=True)
            user_file.touch()
            env = {'HOME': str(t.home), 'XDG_CONFIG_HOME': str(config_home)}

            out, err, code = run_cli(['view'], env)

            t.assertEqual((err, code), ('', 0))
            t.assertIn('A task', out)

    def test_no_environment(t) -> None:
        """A file that is not empty needs a `default_env`."""
        reason = (
            'names no environment: set default_env in its table [batconf]\n'
        )
        for label, text in (
            ('no batconf table', '[battodo]\nsource_dir = "/the/lists"\n'),
            ('no default_env', '[batconf]\n\n[dev.battodo]\n'),
            ('batconf is no table', 'batconf = "dev"\n'),
            ('default_env is no text', '[batconf]\ndefault_env = ["dev"]\n'),
        ):
            with t.subTest(label):
                ret = t.view(text)
                t.assertEqual(ret, ('', f"'{t.config_file}' {reason}", 1))

        with t.subTest('a line feed in the name of the file'):
            t.config_file = t.home / 'two\nlines.toml'

            ret = t.view('[battodo]\n')

            t.assertEqual(
                ret, ('', f"'{t.home}/two\\nlines.toml' {reason}", 1)
            )

    def test_env(t) -> None:
        """With `--env`, an empty file leaves the defaults, as no file does."""
        out, err, code = t.view('', '--env', 'dev')

        t.assertEqual((err, code), ('', 0))
        t.assertIn('A task', out)

    def test_variable(t) -> None:
        """An environment variable applies beside an empty file."""
        t.config_file.touch()
        source = make_source(t.home / 'variable')
        write(source, 'variable-list', '- [ ] Another task')
        env = {
            'HOME': str(t.home),
            'BATTODO_CONFIG_FILE': str(t.config_file),
            'BATTODO_SOURCE_DIR': str(source),
        }

        out, err, code = run_cli(['view'], env)

        t.assertEqual((err, code), ('', 0))
        t.assertIn('Another task', out)
