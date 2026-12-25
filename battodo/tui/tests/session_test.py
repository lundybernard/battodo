from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import Session

SRC = 'battodo.tui.session'


class SessionTests(TestCase):
    """Unit tests for battodo.tui.session.Session."""

    def setUp(t) -> None:
        t.session = Session(sentinel.conf)

    @patch(f'{SRC}.source_path', autospec=True)
    def test_source_dir(t, source_path: MagicMock) -> None:
        configured = Mock(spec=Path)
        source_path.return_value = configured

        ret = t.session.source_dir

        source_path.assert_called_once_with(sentinel.conf)
        expanded = configured.expanduser.return_value
        t.assertIs(ret, expanded.resolve.return_value)
