"""Behavioral tests for a read with a config file that the user names."""

from os import environ
from unittest import TestCase
from unittest.mock import patch

from battodo.conf import get_config
from battodo.lib import get_view
from tests.config_files import enter_search_dirs, write_config
from tests.environment import NOW


class GetViewTests(TestCase):
    """Behavioral tests for battodo.lib.get_view, with a named config file."""

    def setUp(t) -> None:
        t.root, t.project, t.config_home = enter_search_dirs(t)

        # The default source is in the home.
        home = str(t.root)
        t.enterContext(patch.dict(environ, {'HOME': home}))

    def test_missing_file(t) -> None:
        with t.subTest('an explicitly named file must exist'):
            missing = str(t.root / 'config.toml')
            conf = get_config(config_file_name=missing)

            with t.assertRaises(FileNotFoundError) as caught:
                get_view(conf, NOW, show_all=False)

            t.assertEqual(caught.exception.filename, missing)

        # The search would find each of these files.
        write_config(t.config_home / 'battodo' / 'config.toml', '/user')
        write_config(t.project / 'battodo.toml', '/project')
        with t.subTest('a file the user names must exist'):
            missing = str(t.root / 'gone.toml')
            conf = get_config(config_file_name=missing)

            with t.assertRaises(FileNotFoundError) as caught:
                get_view(conf, NOW, show_all=False)

            t.assertEqual(caught.exception.filename, missing)
