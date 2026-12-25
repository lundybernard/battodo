"""Contract tests for the session of the terminal UI on a real directory."""

from unittest import TestCase

from battodo.conf import get_config
from battodo.tui.session import Session
from tests.environment import SOURCE_VAR, isolate_environ
from tests.sources import empty_dir


class SessionTests(TestCase):
    """Contract tests for battodo.tui.session.Session."""

    def test_source_dir(t) -> None:
        home = empty_dir(t).resolve()
        lists = home / 'lists'
        lists.mkdir()
        (home / 'link').symlink_to(lists)
        for label, name in (
            ('a directory', str(lists)),
            ('a directory below the home directory', '~/lists'),
            ('a link to a directory', '~/link'),
        ):
            with t.subTest(label):
                values = {'HOME': str(home), SOURCE_VAR: name}
                t.enterContext(isolate_environ(values))
                session = Session(get_config())

                ret = session.source_dir

                t.assertEqual(ret, lists)
