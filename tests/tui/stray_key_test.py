"""Unit tests for a letter that comes to the program behind an open form."""

from unittest import TestCase
from unittest.mock import Mock

from textual.events import Key

from battodo.tui.app import TodoApp
from battodo.tui.forms import FormScreen


class StrayKeyTests(TestCase):
    """Unit tests for battodo.tui.app.TodoApp._keep_stray."""

    def test__keep_stray(t) -> None:
        # The next save of the form then asks for the key again.
        form, letter = Mock(spec=FormScreen), Key('a', 'a')
        app = Mock(spec=TodoApp, _top=form, _command_page=None)

        TodoApp._keep_stray(app, letter)

        form.note_stray.assert_called_once_with(letter.time)
