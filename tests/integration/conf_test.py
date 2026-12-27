"""Contract tests for the config file search, against real files.

Real files in real directories, read through a real `TomlSource`. The
search order of ADR 0015 is asserted by the value that answers
`source_dir`: each config file names a different one.
"""

from datetime import date, datetime
from os import chdir, environ, getcwd
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from batconf import TomlSource

from battodo.conf import get_config, time_zone
from tests.config_files import enter_search_dirs, write_config
from tests.environment import isolate_environ
from tests.sources import empty_dir

ENV_VAR = 'BATTODO_CONFIG_FILE'


class ConfigFileSearchTests(TestCase):
    """An empty working directory and an empty user config directory."""

    def setUp(t) -> None:
        t.root, t.project, t.config_home = enter_search_dirs(t)

    def test_get_config(t) -> None:
        """Neither searched directory holds a file in the first two cases.

        Each later case adds one location, lowest rank first. The last case
        empties the file in the working directory.
        """
        with t.subTest('no file: the dataclass default answers'):
            conf = get_config()
            t.assertEqual(conf.source_dir, '~/todo')

        # TomlSource imports its TOML parser at the first read, so a
        # missing parser fails only there. A mocked test cannot see that.
        config_file = write_config(
            t.root / 'config.toml', '~/todo-from-config-file'
        )
        with t.subTest('the given file is parsed for real'):
            conf = get_config(config_file_name=config_file)
            t.assertEqual(conf.source_dir, '~/todo-from-config-file')

        write_config(t.config_home / 'battodo' / 'config.toml', '/user')
        with t.subTest('the user config file'):
            conf = get_config()
            t.assertEqual(conf.source_dir, '/user')

        write_config(t.project / 'battodo.toml', '/project')
        with t.subTest('the working directory outranks the user file'):
            conf = get_config()
            t.assertEqual(conf.source_dir, '/project')

        named = write_config(t.root / 'named.toml', '/named')
        with (
            t.subTest('the environment names a file above both'),
            patch.dict(environ, {ENV_VAR: named}),
        ):
            conf = get_config()
            t.assertEqual(conf.source_dir, '/named')

        given = write_config(t.root / 'given.toml', '/given')
        with (
            t.subTest('the given file outranks the environment'),
            patch.dict(environ, {ENV_VAR: named}),
        ):
            conf = get_config(config_file_name=given)
            t.assertEqual(conf.source_dir, '/given')

        (t.project / 'battodo.toml').write_text('', encoding='utf-8')
        with t.subTest('an empty file outranks the user file too'):
            conf = get_config()
            t.assertEqual(conf.source_dir, '~/todo')


# Workaround for a fault of batconf:
# https://github.com/lundybernard/batconf/issues/254
class PlainTomlSourceTests(TestCase):
    """Contract tests for batconf.TomlSource."""

    def test_get(t) -> None:
        config_file = empty_dir(t) / 'config.toml'
        config_file.write_text('[battodo]\ntop = "3"\n', encoding='utf-8')
        source = TomlSource(str(config_file))
        fixed = (
            'batconf changed: remove `FileSource` and this test when the '
            'locked batconf runs an empty file on the defaults and refuses, '
            'by name, a file with content and no `default_env`'
        )

        with t.assertRaises(Exception, msg=fixed) as caught:
            source.get('top', path='battodo')

        t.assertEqual(repr(caught.exception), "KeyError('batconf')", fixed)


class ActorTests(TestCase):
    """Contract tests for the configuration item `actor`."""

    def test_actor(t) -> None:
        _, project, _ = enter_search_dirs(t)
        (project / 'battodo.toml').write_text(
            '[batconf]\n'
            'default_env = "test"\n'
            '\n'
            '[test.battodo]\n'
            'actor = "a-writer"\n',
            encoding='utf-8',
        )
        # The value of the variable, and the name that the run reads.
        cases = {
            'an empty variable leaves the config file': ('', 'a-writer'),
            'the variable outranks the config file': ('agent', 'agent'),
        }
        for name, (value, expected) in cases.items():
            with (
                t.subTest(name),
                patch.dict(environ, {'BATTODO_ACTOR': value}),
            ):
                conf = get_config()
                t.assertEqual(conf.actor, expected)


class TimeZoneTests(TestCase):
    """Contract tests for battodo.conf.time_zone."""

    def setUp(t) -> None:
        # No config file of the host reaches the run: the working
        # directory and the user config directory are both empty.
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        t.addCleanup(chdir, getcwd())
        chdir(tmp.name)
        t.config_home = tmp.name

    def zone(t, name: str | None):
        """The zone of a run configured with `name`, or with none."""
        values = {'XDG_CONFIG_HOME': t.config_home}
        if name is not None:
            values['BATTODO_VIEW_TIME_ZONE'] = name
        with isolate_environ(values):
            conf = get_config()
            return time_zone(conf)

    def test_time_zone(t) -> None:
        with t.subTest('a named zone follows the season'):
            # A named zone, not a fixed offset: the local day stays
            # stable across daylight-saving changes.
            zone = t.zone('America/Los_Angeles')
            summer = datetime(2026, 8, 5, 0, 30, tzinfo=zone)
            winter = datetime(2026, 12, 5, 0, 30, tzinfo=zone)

            t.assertNotEqual(summer.utcoffset(), winter.utcoffset())
            t.assertEqual(summer.date(), date(2026, 8, 5))
            t.assertEqual(winter.date(), date(2026, 12, 5))

        with t.subTest('with no zone configured, the local zone answers'):
            zone = t.zone(None)
            ret = datetime(2026, 8, 5, tzinfo=zone).utcoffset()
            t.assertIsNotNone(ret)

        with t.subTest('an empty zone reads as none configured'):
            zone = t.zone('')
            ret = datetime(2026, 8, 5, tzinfo=zone).utcoffset()
            t.assertIsNotNone(ret)

        refusals = {
            'a name with no zone': 'Mars/Olympus',
            'a region and not a zone': 'America',
            'a path and not a name': '../etc/passwd',
        }

        for name, value in refusals.items():
            with t.subTest(name):
                with t.assertRaises(ValueError) as caught:
                    t.zone(value)

                t.assertEqual(
                    str(caught.exception),
                    f'unknown time zone in view.time_zone: {value!r}',
                )
