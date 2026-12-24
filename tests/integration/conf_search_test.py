"""Contract tests for the places that the config file search skips.

Real files in real directories, read through `get_config`. The value of
`view.source_dir` names the config file that answers.
"""

from os import chdir, environ, getcwd
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from battodo.conf import get_config
from tests.environment import isolate_environ
from tests.integration.conf_test import write_config


class ConfigFileTests(TestCase):
    """Contract tests for battodo.conf.ConfigFile, by `get_config`.

    The one config file is in the `.config` directory of the home.
    """

    def setUp(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        home = Path(tmp.name) / 'home'
        write_config(home / '.config' / 'battodo' / 'config.toml', '/user')
        t.project = Path(tmp.name) / 'project'
        t.project.mkdir()

        # The search reads the working directory and the environment.
        t.addCleanup(chdir, getcwd())
        chdir(t.project)
        values = {'HOME': str(home)}
        t.enterContext(isolate_environ(values))

    def test_get_config(t) -> None:
        with t.subTest('the .config directory, where XDG names no other'):
            ret = get_config().view.source_dir
            t.assertEqual(ret, '/user')

        with (
            t.subTest('the .config directory, where the XDG name is empty'),
            patch.dict(environ, {'XDG_CONFIG_HOME': ''}),
        ):
            ret = get_config().view.source_dir
            t.assertEqual(ret, '/user')

        with (
            t.subTest('the search runs, where the named file is empty text'),
            patch.dict(environ, {'BATTODO_CONFIG_FILE': ''}),
        ):
            ret = get_config().view.source_dir
            t.assertEqual(ret, '/user')

        with t.subTest('a directory with the name of the file is skipped'):
            (t.project / 'battodo.toml').mkdir()
            ret = get_config().view.source_dir
            t.assertEqual(ret, '/user')
