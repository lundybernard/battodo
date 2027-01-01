"""The line of a list that the tests of the terminal UI look at.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from textual.app import App

from battodo.tui.line_list import LineList
from battodo.tui.models import COLUMNS, TaskLine

# The title is the one column without a width, whatever its heading.
_TITLE = [column.width for column in COLUMNS].index(None)


def cursor_title(app: App[None]) -> str:
    """The title of the task under the cursor, or the text of another line.

    A test of the cursor then does not depend on the other columns.
    """
    line = app.screen.query_one(LineList).line
    if line is None:
        return ''
    return line.cells[_TITLE] if isinstance(line, TaskLine) else line.text
