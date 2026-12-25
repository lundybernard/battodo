"""What the tests of the form for a new task read of the program.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from textual.widgets import Input

from battodo.tui.app import TodoApp
from battodo.tui.forms import FormScreen


def forms(app: TodoApp) -> int:
    """The count of the forms that stand on the stack of screens."""
    return sum(isinstance(each, FormScreen) for each in app.screen_stack)


def typed(app: TodoApp) -> list[str]:
    """The text of each field of the form, from the top down."""
    return [field.value for field in app.screen.query(Input)]


def focused(app: TodoApp) -> int:
    """The position of the field that has the focus, or -1."""
    fields = list(app.screen.query(Input))
    focus = app.screen.focused
    return fields.index(focus) if isinstance(focus, Input) else -1
