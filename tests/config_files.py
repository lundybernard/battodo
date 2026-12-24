"""The config files that the tests write, and the directories of the search.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from os import chdir, getcwd
from pathlib import Path
from unittest import TestCase

from tests.environment import isolate_environ
from tests.sources import empty_dir


def enter_search_dirs(t: TestCase) -> tuple[Path, Path, Path]:
    """Point the config search at empty directories until the test ends.

    Return their root, the working directory, and the user config directory.
    """
    root = empty_dir(t)
    project = root / 'project'
    project.mkdir()
    config_home = root / 'config'

    # The search reads the working directory and the environment.
    t.addCleanup(chdir, getcwd())
    chdir(project)
    values = {'XDG_CONFIG_HOME': str(config_home)}
    t.enterContext(isolate_environ(values))
    return root, project, config_home


def write_config(path: Path, source_dir: str) -> str:
    """Write a config file at `path` that names `source_dir`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '[batconf]\n'
        'default_env = "test"\n'
        '\n'
        '[test.battodo]\n'
        f'source_dir = "{source_dir}"\n'
    )
    return str(path)
