"""The application that the tests of the terminal UI drive.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from unittest import TestCase
from unittest.mock import Mock, patch

from battodo.conf import get_config
from battodo.tui.app import TodoApp
from battodo.tui.session import Session
from tests.config_files import enter_search_dirs
from tests.environment import CLOCK, NOW, SOURCE_VAR, isolate_environ


def todo_app(t: TestCase, source: str, **settings: str) -> TodoApp:
    """The application on the directory `source`, at the time `NOW`.

    Each of `settings` is an item of the view configuration, such as `top`.
    """
    _, _, config_home = enter_search_dirs(t)
    values = {'XDG_CONFIG_HOME': str(config_home), SOURCE_VAR: source}
    for name, value in settings.items():
        values[f'BATTODO_VIEW_{name.upper()}'] = value
    t.enterContext(isolate_environ(values))
    # A test with subtests builds several applications, and `autospec`
    # refuses a clock that is patched already.
    clock = Mock(spec=['now'], now=Mock(spec=['__call__'], return_value=NOW))
    t.enterContext(patch(CLOCK, clock))
    return TodoApp(Session(get_config()))
