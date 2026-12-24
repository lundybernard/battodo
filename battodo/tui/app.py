"""The text user interface: the ranked view beside the page of one task."""

from datetime import date
from typing import ClassVar

from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Header, Static

from .forms import AddForm, CloseForm
from .session import RankedTask, Ranking, Refusal, Session, Subtask, TodoItem

# How often the screen reads the lists again, for the writes of others.
REFRESH_SECONDS = 5.0


class TodoApp(App[None]):
    """The application, on the lists of one session."""

    TITLE = 'battodo'
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def get_default_screen(self) -> Screen[None]:
        """The first screen: the ranked view."""
        return RankedScreen(self._session)


class RankedScreen(Screen[None]):
    """The ranked view on the left, and the task at its cursor on the right."""

    BINDINGS: ClassVar = [
        ('a', 'add', 'Add'),
        ('d', 'close', 'Done or scratch'),
        ('v', 'switch_view', 'Short or full'),
        ('r', 'read', 'Refresh'),
        ('q', 'app.quit', 'Quit'),
    ]
    # Textual does not load the `CSS` of the first screen.
    DEFAULT_CSS = """
    #ranking { width: 3fr; }
    #status { height: auto; padding: 0 1; }
    #task { width: 2fr; border-left: solid $primary; padding: 0 1; }
    """

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._show_all = False
        self._ranking: Ranking | None = None
        self._item: TodoItem | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield RankingTable(id='ranking', cursor_type='row')
            with VerticalScroll(id='task', can_focus=False):
                yield Static(id='page')
        yield Static(id='status')
        yield Footer()

    def on_mount(self) -> None:
        self._table.add_columns('List', 'Rank', 'Due', 'Title')
        self.action_read()
        self.set_interval(REFRESH_SECONDS, self.action_read)

    def action_add(self) -> None:
        """Open the form that adds a task."""
        try:
            lists = self._session.lists
        except Refusal as refusal:
            self._show_status(str(refusal))
            return
        if not lists:
            self._show_status('There is no list.')
            return
        selected = self._selected
        list_name = lists[0]
        # The list of the row can be gone since the last read.
        if selected is not None and selected.list_name in lists:
            list_name = selected.list_name
        form = AddForm(self._session, lists, list_name)
        self.app.push_screen(form, self._show_written)

    def action_close(self) -> None:
        """Open the form that closes the task on the page."""
        # The page can trail the cursor by one event.
        self._read_page()
        if self._item is None:
            self._show_status('There is no task to close.')
            return
        form = CloseForm(self._session, self._item)
        self.app.push_screen(form, self._show_written)

    def _show_written(self, written: str | None) -> None:
        """Show what a form wrote, and the lists as they are after it."""
        if written is not None:
            self._show_status(written)
            self.action_read()

    def _show_status(self, text: str) -> None:
        """Show one message below the lists."""
        self.query_one('#status', Static).update(Content(text))

    def action_switch_view(self) -> None:
        """Switch between the short view and every task."""
        self._show_all = not self._show_all
        self.action_read()

    def action_read(self) -> None:
        """Read the view and the open task again, and draw what changed."""
        try:
            ranking = self._session.ranking(show_all=self._show_all)
        except Refusal as refusal:
            self.sub_title = str(refusal)
            return
        hidden = ranking.hidden
        view = 'every task' if self._show_all else 'short view'
        self.sub_title = f'{hidden} more: press v' if hidden else view
        if ranking != self._ranking:
            self._draw(ranking)
        self._read_page()

    def _draw(self, ranking: Ranking) -> None:
        """Fill the table, with the cursor on the task that it was on."""
        selected, row = self._selected, self._table.cursor_row
        before = selected and (selected.list_name, selected.selector)
        self._ranking = ranking
        self._table.clear()
        for task in self._tasks:
            self._table.add_row(*TaskRow(task, ranking.day).cells)
        same = [
            index
            for index, task in enumerate(self._tasks)
                if (task.list_name, task.selector) == before
        ]  # fmt: skip
        self._table.move_cursor(row=same[0] if same else row)

    @property
    def _table(self) -> DataTable[Text]:
        """The table of the ranked view."""
        return self.query_one('#ranking', DataTable)

    @property
    def _tasks(self) -> tuple[RankedTask, ...]:
        """The task of each row, in order."""
        return self._ranking.tasks if self._ranking else ()

    @property
    def _selected(self) -> RankedTask | None:
        """The task at the cursor, or None in an empty view."""
        row = self._table.cursor_row
        return self._tasks[row] if row < len(self._tasks) else None

    @on(DataTable.RowHighlighted)
    def _read_page(self) -> None:
        """Read the task at the cursor, and show its page."""
        self._item = None
        page = 'No open task.'
        if self._selected is not None:
            try:
                self._item = self._session.item(self._selected.selector)
                page = TaskPage(self._item).text
            except Refusal as refusal:
                page = str(refusal)
        self.query_one('#page', Static).update(Content(page))


class RankingTable(DataTable[Text]):
    """The rows of the ranked view, with Vim keys beside the arrow keys."""

    # One label for the four keys keeps the footer within 80 columns.
    MOVE = Binding.Group('Move', compact=True)
    BINDINGS: ClassVar = [
        Binding('j', 'cursor_down', 'Down', group=MOVE),
        Binding('k', 'cursor_up', 'Up', group=MOVE),
        Binding('g', 'scroll_top', 'First', group=MOVE),
        Binding('G', 'scroll_bottom', 'Last', group=MOVE),
    ]


class TaskRow:
    """One task as the cells of a table row.

    Each cell is a `Text`, because the table reads a string as markup.
    """

    def __init__(self, task: RankedTask, day: date) -> None:
        self._task = task
        self._day = day

    @property
    def cells(self) -> tuple[Text, ...]:
        """The list, the rank, the due label and the title."""
        return (
            Text(self._task.list_name),
            Text(f'{self._task.rank:.1f}', justify='right'),
            self._due,
            Text(f'{self._task.title}{self._badge}'),
        )

    @property
    def _due(self) -> Text:
        """The due label, in a color once the day is here."""
        label = self._task.due_label(self._day)
        styles = {'OVERDUE': 'bold red', 'TODAY': 'bold yellow'}
        return Text(label, style=styles.get(label, ''))

    @property
    def _badge(self) -> str:
        """The count of the open subtasks, if there are any."""
        return f' (+{self._task.subtasks})' if self._task.subtasks else ''


class TaskPage:
    """One task as text: its fields, its description and its subtasks."""

    def __init__(self, item: TodoItem) -> None:
        self._item = item

    @property
    def text(self) -> str:
        """The blocks of the page, with a blank line between them."""
        blocks = (
            self._item.title,
            self._fields,
            self._item.description,
            '\n'.join(outline(self._item.subtasks)),
        )
        return '\n\n'.join(block for block in blocks if block)

    @property
    def _fields(self) -> str:
        """One labelled line per field that the task holds."""
        fields = (
            ('list', self._item.list_name),
            ('due', self._item.due),
            ('repeat', self._item.repeat),
            ('effort', self._item.loe),
            ('tags', ', '.join(self._item.tags) or None),
            ('added', self._item.added),
            ('rank', f'{self._item.rank:.1f}'),
            ('priority', f'{self._item.priority:.1f}'),
            ('id', self._item.task_id),
        )
        return '\n'.join(
            f'{label:<10}{value}'
            for label, value in fields
                if value is not None
        )  # fmt: skip


def outline(subtasks: tuple[Subtask, ...], indent: str = '') -> list[str]:
    """One line per subtask, with its own subtasks indented below it."""
    lines = []
    for subtask in subtasks:
        mark = 'x' if subtask.done else ' '
        due = f'  {subtask.due}' if subtask.due else ''
        lines.append(f'{indent}[{mark}] {subtask.title}{due}')
        lines.extend(outline(subtask.subtasks, f'{indent}  '))
    return lines
