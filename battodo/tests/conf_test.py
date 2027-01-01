from dataclasses import dataclass
from datetime import UTC
from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel
from zoneinfo import ZoneInfoNotFoundError

from ..conf import (
    CONFIG_FILE_ENV_VAR,
    ConfigFile,
    FileSource,
    Namespace,
    RefusalError,
    TomlSource,
    current_time,
    get_config,
    time_zone,
)

SRC = 'battodo.conf'


class GetConfigTests(TestCase):
    """Unit tests for battodo.conf.get_config."""

    def setUp(t) -> None:
        patches = [
            'ConfigFile',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)

        @dataclass
        class ConfA:
            arg_1: str = 'dataclass_default_arg_1'
            arg_2: str = 'dataclass_default_arg_2'
            arg_3: str = 'dataclass_default_arg_3'

        @dataclass
        class ConfB:
            arg_1: str = 'dataclass_default_isodate'

        @dataclass
        class GlobalConfig:
            AModule: ConfA
            BModule: ConfB
            config_file: str = './GlobalConfig.toml'

        t.GlobalConfig = GlobalConfig

    @patch(f'{SRC}.NamespaceSource', autospec=True)
    @patch(f'{SRC}.EnvSource', autospec=True)
    def test_default_values(t, EnvSource, NamespaceSource):
        t.ConfigFile.return_value.source = None
        EnvSource.return_value = None

        CONF = get_config(t.GlobalConfig)

        t.assertEqual(CONF.AModule.arg_3, 'dataclass_default_arg_3')
        t.assertEqual(CONF.BModule.arg_1, 'dataclass_default_isodate')
        NamespaceSource.assert_not_called()

    def test_arg_cli_args(t):
        """CLI values are addressed by their dotted config path"""
        cli_args = Namespace(**{'battodo.AModule.arg_1': 'cli_arg_1'})

        conf = get_config(t.GlobalConfig, cli_args=cli_args)

        t.assertEqual(conf.AModule.arg_1, 'cli_arg_1')

    @patch(f'{SRC}.TomlSource', autospec=True)
    def test_arg_config_file(t, TomlSource):
        """The given config_file parameter is used for attribute lookups"""
        config_file = TomlSource.return_value

        conf = get_config(t.GlobalConfig, config_file=config_file)

        t.assertEqual(conf.AModule.arg_1, config_file.get.return_value)
        config_file.get.assert_called_with('arg_1', path='battodo.AModule')

    @patch(f'{SRC}.TomlSource', autospec=True)
    def test_arg_config_file_name(t, TomlSource):
        """The given config_file_name names the file ConfigFile reads"""
        source = TomlSource.return_value
        t.ConfigFile.return_value.source = source
        config_file_name = './test.config.toml'

        conf = get_config(t.GlobalConfig, config_file_name=config_file_name)

        t.ConfigFile.assert_called_with(
            name=config_file_name,
            config_env=None,
        )
        t.assertEqual(conf.AModule.arg_1, source.get.return_value)

    def test_arg_config_env(t):
        """The given config_env name is passed to ConfigFile"""
        config_env = 'configuration file environment'

        get_config(t.GlobalConfig, config_env=config_env)

        t.ConfigFile.assert_called_with(name=None, config_env=config_env)

    @patch(f'{SRC}.EnvSource', autospec=True)
    def test__getattr__missing_attribute(t, EnvSource):
        t.ConfigFile.return_value.source = None
        EnvSource.return_value = None

        conf = get_config(t.GlobalConfig)

        # The type is the whole fact: `getattr` with a default needs it.
        with t.assertRaises(AttributeError):
            _ = conf._sir_not_appearing_in_this_film


class ConfigFileTests(TestCase):
    """Unit tests for battodo.conf.ConfigFile.

    Where the config file is, and the source that reads it.
    """

    def setUp(t):
        # Only the variables ConfigFile reads go: a cleared environment
        # also hides the variable that selects the active mutant.
        patcher = patch.dict(environ)
        patcher.start()
        t.addCleanup(patcher.stop)
        for name in (CONFIG_FILE_ENV_VAR, 'XDG_CONFIG_HOME'):
            environ.pop(name, None)

        t.cf = ConfigFile(
            # Default: name=None,
            # Default: config_env=None,
        )
        t.cf_named = ConfigFile('/given.toml')

    def test_init(t):
        ret = ConfigFile('/given.toml', config_env='another-env')
        # The inputs are stored raw.
        t.assertEqual(ret._name, '/given.toml')
        t.assertEqual(ret._config_env, 'another-env')

    def test_named(t):
        with t.subTest('nothing names a file'):
            ret = t.cf._named
            t.assertIsNone(ret)

        with t.subTest('the given name'):
            ret = t.cf_named._named
            t.assertEqual(ret, '/given.toml')

        with patch.dict('os.environ', {CONFIG_FILE_ENV_VAR: '/env.toml'}):
            with t.subTest('the environment names one'):
                ret = ConfigFile()._named
                t.assertEqual(ret, '/env.toml')

            with t.subTest('the given name outranks the environment'):
                ret = ConfigFile('/given.toml')._named
                t.assertEqual(ret, '/given.toml')

    @patch(f'{SRC}.Path', autospec=True)
    def test_candidates(t, Path_):
        # The module holds the name, so the name is what stands in:
        # patching an attribute of `pathlib.Path` reaches every user of
        # it in the process.
        Path_.side_effect = Path
        Path_.home.return_value = Path('/user')
        Path_.cwd.return_value = Path('/project')

        with t.subTest('the user config directory is the XDG default'):
            ret = t.cf._candidates

            t.assertEqual(
                ret,
                (
                    Path('/project/battodo.toml'),
                    Path('/user/.config/battodo/config.toml'),
                ),
            )

        with (
            t.subTest('XDG_CONFIG_HOME names the user config directory'),
            patch.dict('os.environ', {'XDG_CONFIG_HOME': '/xdg'}),
        ):
            ret = ConfigFile()._candidates

            t.assertEqual(
                ret,
                (
                    Path('/project/battodo.toml'),
                    Path('/xdg/battodo/config.toml'),
                ),
            )

    def test_path(t):
        project, user = MagicMock(spec=Path), MagicMock(spec=Path)
        t.cf._candidates = (project, user)

        with t.subTest('no candidate exists'):
            project.is_file.return_value = False
            user.is_file.return_value = False

            ret = t.cf._path

            t.assertIsNone(ret)

        with t.subTest('the first candidate that exists wins'):
            user.is_file.return_value = True
            cf = ConfigFile()
            cf._candidates = (project, user)

            ret = cf._path

            t.assertEqual(ret, str(user))

        with t.subTest('a named file is never searched for'):
            project.is_file.reset_mock()
            user.is_file.reset_mock()

            ret = t.cf_named._path

            t.assertEqual(ret, '/given.toml')
            project.is_file.assert_not_called()
            user.is_file.assert_not_called()

    @patch(f'{SRC}.FileSource', autospec=True)
    @patch(f'{SRC}.TomlSource', autospec=True)
    def test_source(t, TomlSource, FileSource):
        with t.subTest('no file, no source'):
            t.cf._path = None

            ret = t.cf.source

            t.assertIsNone(ret)
            TomlSource.assert_not_called()

        with t.subTest('a file the search found is optional'):
            cf = ConfigFile()
            cf._path = '/project/battodo.toml'

            ret = cf.source

            t.assertEqual(ret, FileSource.return_value)
            FileSource.assert_called_once_with(
                '/project/battodo.toml', TomlSource.return_value
            )
            TomlSource.assert_called_with(
                '/project/battodo.toml',
                config_env=None,
                missing_file_option='ignore',
            )

        with t.subTest('a file the user named must exist'):
            FileSource.reset_mock()
            cf = ConfigFile('/given.toml', config_env='test')

            ret = cf.source

            t.assertEqual(ret, FileSource.return_value)
            FileSource.assert_called_once_with(
                '/given.toml', TomlSource.return_value
            )
            TomlSource.assert_called_with(
                '/given.toml',
                config_env='test',
                missing_file_option='error',
            )


class FileSourceTests(TestCase):
    """Unit tests for battodo.conf.FileSource."""

    def setUp(t) -> None:
        t.toml = Mock(spec_set=TomlSource, _raw_data={'battodo': {}})
        t.file_source = FileSource('/given.toml', t.toml)

    def test_get(t) -> None:
        with t.subTest('default parameters'):
            ret = t.file_source.get('item')

            t.assertIs(ret, t.toml.get.return_value)
            t.toml.get.assert_called_once_with('item', path=None)

        with t.subTest('the value that the file gives'):
            t.toml.reset_mock()

            ret = t.file_source.get('item', path='battodo.view')

            t.assertIs(ret, t.toml.get.return_value)
            t.toml.get.assert_called_once_with('item', path='battodo.view')

        for label, error in (
            ('raises RefusalError when batconf finds no default', KeyError),
            ('raises RefusalError when the default is no text', TypeError),
        ):
            with t.subTest(label):
                t.toml.reset_mock()
                t.toml.get.side_effect = error('batconf')

                with t.assertRaises(RefusalError) as caught:
                    t.file_source.get('item')

                t.assertEqual(
                    str(caught.exception),
                    "'/given.toml' names no environment: set default_env in "
                    'its table [batconf]',
                )

        with t.subTest('returns None when the file is empty'):
            t.toml.reset_mock(side_effect=True)
            t.toml._raw_data = {}

            ret = t.file_source.get('item')

            t.assertIsNone(ret)

        with t.subTest('reads the file when batconf lacks the private name'):
            t.toml.reset_mock()
            del t.toml._raw_data

            ret = t.file_source.get('item')

            t.assertIs(ret, t.toml.get.return_value)


class CurrentTimeTests(TestCase):
    """Unit tests for battodo.conf.current_time."""

    @patch(f'{SRC}.time_zone', autospec=True)
    @patch(f'{SRC}.datetime', autospec=True)
    def test_configured_zone(
        t, datetime: MagicMock, time_zone: MagicMock
    ) -> None:
        ret = current_time(sentinel.conf)

        t.assertIs(ret, datetime.now.return_value)
        datetime.now.assert_called_once_with(time_zone.return_value)
        time_zone.assert_called_once_with(sentinel.conf)


class TimeZoneTests(TestCase):
    """Unit tests for battodo.conf.time_zone."""

    ZoneInfo: MagicMock

    def setUp(t) -> None:
        patcher = patch(f'{SRC}.ZoneInfo', autospec=True)
        t.ZoneInfo = patcher.start()
        t.addCleanup(patcher.stop)

        t.conf = Mock(spec=['view'])
        t.conf.view = Mock(spec=['time_zone'])
        t.conf.view.time_zone = 'Another/Zone'

    def test_named(t) -> None:
        ret = time_zone(t.conf)

        t.assertIs(ret, t.ZoneInfo.return_value)
        t.ZoneInfo.assert_called_once_with('Another/Zone')

    @patch(f'{SRC}.datetime', autospec=True)
    def test_local(t, datetime: MagicMock) -> None:
        # A view without a time_zone attribute stands for an absent zone
        # and for an empty one.
        t.conf.view = Mock(spec=[])
        local = datetime.now.return_value.astimezone.return_value

        ret = time_zone(t.conf)

        t.assertIs(ret, local.tzinfo)
        datetime.now.assert_called_once_with(UTC)

    def test_unknown(t) -> None:
        refusals = {
            'a name the system has no zone for': ZoneInfoNotFoundError(
                'another-zone'
            ),
            'a name that is no zone key at all': ValueError('another-key'),
        }

        for name, error in refusals.items():
            with t.subTest(name):
                t.ZoneInfo.side_effect = error

                with t.assertRaises(RefusalError) as caught:
                    time_zone(t.conf)

                t.assertEqual(
                    str(caught.exception),
                    "unknown time zone in view.time_zone: 'Another/Zone'",
                )
                t.assertEqual(caught.exception.field, 'view.time_zone')
