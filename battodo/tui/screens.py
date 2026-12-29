"""The screens of lines: a widget module, which imports Textual.

A widget takes text as `Content`, which reads no markup. A page has passed
each text through the filter.
"""

from collections.abc import Iterable, Mapping, Sequence
from itertools import zip_longest
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.css.styles import RulesMap
from textual.message import Message
from textual.strip import Strip
from textual.style import Style
from textual.visual import RenderOptions, Visual
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from .addition import Addition
from .fresh_screen import bound
from .key_table import TABLE
from .labels import HEADINGS
from .models import (
    COLUMNS,
    GAP,
    HomePage,
    Line,
    ListLine,
    ListPage,
    TaskLine,
    column_widths,
    position_after,
    position_of_task,
    with_notices,
)
from .outcome import Outcome
from .page_screen import BACK, HELP, TONES, Banner, PageScreen, keep_target
from .session import Answer, Session
from .task_page import TaskPage
from .task_screen import TaskScreen

# The id of the key that the home screen shows for the row `quit`.
SHOWN_QUIT = 'shown_quit'


class LineScreen(PageScreen):
    """A page of lines. The user can add a task, or manage that of a line."""

    BINDINGS: ClassVar[list[BindingType]] = [
        # A footer of 80 columns has no room for `tick`, `done` and `scratch`.
        bound('tick', "manage('done')", show=False),
        bound('add', 'add'),
        bound('done', "manage('done')", show=False),
        bound('scratch', "manage('scratched')", show=False),
    ]

    # The page shows more than one task.
    stays = True
    _forms = ('tick', 'done', 'scratch')
    _pane: 'LinePane'

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self._pane = LinePane()

    def on_screen_resume(self) -> None:
        """Take the last line away: it is about a key from before."""
        self._message_row.clear()

    def action_manage(self, outcome: str) -> None:
        """Ask for the form that closes the task of the line, or say why not.

        The form shows `outcome` first.
        """
        line = self._pane.line
        if isinstance(line, TaskLine):
            page = TaskPage(self._session.view, line.key, Answer(()))
            managing = page.managing(outcome, self._session.today)
            self._ask(managing, self.ManageAsked)
        else:
            self._answer('task_first')

    def action_add(self) -> None:
        """Ask the program for the form, or say that no list gets the task."""
        if self._target is None:
            self._refuse_no_line()
        else:
            self.post_message(self.AddAsked(self, Addition(self._target)))

    def _refuse_no_line(self) -> None:
        """Say that a key has no line to act on."""
        self._message_row.say(HEADINGS['no_line'])

    @property
    def _target(self) -> str | None:
        """The name of the list that a new task goes to."""
        return self._pane.list_name

    def follow(self, outcome: Outcome) -> None:
        """Show the page of a new read, with the cursor on a new task."""
        if outcome.written:
            self.show()
            self._pane.point(outcome.task_id)
        super().follow(outcome)

    def on_option_list_option_selected(
        self, event: OptionList.OptionSelected
    ) -> None:
        """Open what the line under the cursor names.

        A second key press can arrive before the new screen does, and it
        opens nothing.
        """
        # The list can show other lines than at the key press, so the position
        # in the event can name a wrong line. The option holds its line.
        if self.is_active and isinstance(event.option, LineOption):
            self._open(event.option.line)

    def _open(self, line: Line) -> None:
        """Open the list or the task that `line` names."""
        # A click on a line is no key, so it leaves the hint of the last one.
        self._drop_hints()
        if isinstance(line, ListLine):
            self.app.push_screen(ListScreen(self._session, line.list_name))
        else:
            self.app.push_screen(TaskScreen(self._session, line.key))

    def on_line_list_no_line(self) -> None:
        """Say why a key opened nothing.

        A later key can fill the page before this message arrives, and the
        text is then false.
        """
        if self._pane.list_name is None:
            self._refuse_no_line()


class HomeScreen(LineScreen):
    """The ranked view across the lists, one section per list."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('every_list', 'every_list'),
        HELP,
        bound('how_to_quit', 'how_to_quit', show=False),
        # Only the first key: Textual copies a selected text with `ctrl+c`,
        # and a binding of the screen would take that key.
        Binding(
            TABLE['quit'].names[0],
            'app.quit',
            TABLE['quit'].label,
            id=SHOWN_QUIT,
        ),
    ]

    kind = 'home'
    # No page is above this one.
    _commands: ClassVar[Mapping[str, str]] = {
        **LineScreen._commands,
        'go_up': 'how_to_quit',
        'drop': 'how_to_quit',
        'save_and_leave': 'how_to_quit',
    }
    _every_list = False

    def show(self) -> None:
        """Show the home page in the pane."""
        page = HomePage(self._session.view, every_list=self._every_list)
        self._pane.show(page, self._notices)

    def action_every_list(self) -> None:
        """Show each list that the view leaves out too, or hide it again.

        A refused read has no list to show. The top of the page says why.
        """
        self._every_list = not self._every_list
        self.show()
        if self._session.view.value is not None:
            self._answer('every_list' if self._every_list else 'lists_of_view')

    def action_how_to_quit(self) -> None:
        """Name the key that ends the program: no page is above this one."""
        self._answer('how_to_quit')


class ListScreen(LineScreen):
    """One list in full, parked or not."""

    BINDINGS: ClassVar[list[BindingType]] = [BACK, HELP]

    kind = 'list'

    def __init__(self, session: Session, list_name: str) -> None:
        super().__init__(session)
        self._list_name = list_name

    @property
    def _target(self) -> str:
        """The list of the screen, also where it has no line."""
        return self._list_name

    def show(self) -> None:
        """Show the page of the list."""
        page = ListPage(self._session.view, self._list_name)
        self._pane.show(page, self._notices)


class LinePane(Vertical):
    """A page of lines: its banner, its heading, and its table."""

    def __init__(self) -> None:
        super().__init__()
        self._banner = Banner()
        self._heading = Static(id='heading')
        self._note = Static(id='note')
        self._lines = LineList()

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        yield self._heading
        yield Static(CellRow(column.name for column in COLUMNS), id='columns')
        yield self._note
        yield self._lines

    def show(self, page: HomePage | ListPage, notices: Iterable[str]) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(notices, page.banner))
        self._heading.update(Content(page.heading))
        self._note.update(Content(page.note))
        self._note.display = bool(page.note)
        self._lines.show(page.lines)

    @property
    def line(self) -> Line | None:
        """The line under the cursor, or None without one."""
        return self._lines.line

    @property
    def list_name(self) -> str | None:
        """The name of the list under the cursor, or None without a line."""
        return self.line.list_name if self.line else None

    def point(self, task_id: str) -> None:
        """Put the cursor on the line of a task, if a line shows it."""
        self._lines.point(task_id)


class LineList(OptionList):
    """The lines of a page, with a cursor on one of them."""

    BINDINGS: ClassVar[list[BindingType]] = [
        # A footer of 80 columns has no room for this key.
        bound('down', 'cursor_down', show=False),
        bound('up', 'cursor_up'),
        bound('first', 'first'),
        bound('last', 'last'),
        bound('open', 'select'),
        # Textual binds `right` to a scroll. As a key of `bound`, it would
        # move `Open` to the start of the footer.
        Binding(','.join(TABLE['open'].fixed), 'select', show=False),
    ]

    class NoLine(Message):
        """The user opens the line under the cursor, and there is none."""

    def action_select(self) -> None:
        """Open the line under the cursor, or tell the screen of none."""
        if self.line is None:
            self.post_message(self.NoLine())
        else:
            super().action_select()

    def show(self, lines: Sequence[Line]) -> None:
        """Show `lines`, and keep the cursor on its line."""
        position = self._position_in(lines)
        self.set_options(LineOption(line) for line in lines)
        self.highlighted = position
        self.reveal()

    def reveal(self) -> None:
        """Scroll to the cursor, after a line above has changed the height."""
        self.call_after_refresh(self.scroll_to_highlight)

    def on_resize(self) -> None:
        """Keep the cursor on the screen: a scroll can run before a layout."""
        self.reveal()

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        """Keep the target of the scroll with the view."""
        super().watch_scroll_y(old_value, new_value)
        keep_target(self)

    def _position_in(self, lines: Sequence[Line]) -> int:
        """Where the cursor stands in `lines`: on the first one at the start."""
        if self.line is None:
            return 0
        return position_after(lines, self.line, self.highlighted or 0)

    @property
    def line(self) -> Line | None:
        """The line under the cursor, or None without one."""
        option = self.highlighted_option
        return option.line if isinstance(option, LineOption) else None

    def point(self, task_id: str) -> None:
        """Put the cursor on the line of a task, if a line shows it."""
        self.highlighted = position_of_task(
            self._all_lines, task_id, self.highlighted
        )

    @property
    def _all_lines(self) -> list[Line]:
        """The line of each option, from the top down."""
        return [
            option.line
            for option in self.options
                if isinstance(option, LineOption)
        ]  # fmt: skip


class LineOption(Option):
    """One option of a `LineList`, with the line that it shows."""

    def __init__(self, line: Line) -> None:
        super().__init__(_line_visual(line))
        self.line = line


def _line_visual(line: Line) -> Visual:
    """The line as an option of a `LineList`, a heading in bold."""
    if isinstance(line, ListLine):
        tone = 'heading' if line.heading else 'rest'
        return Content.styled(line.text, TONES[tone])
    return CellRow(line.cells, line.tones)


class CellRow(Visual):
    """One cell for each of COLUMNS, on one line of the width it gets.

    Each of `tones` is a name in TONES, or '' for a cell in the plain style.
    A row without `tones` is plain.
    """

    def __init__(
        self, cells: Iterable[str], tones: Iterable[str] = ()
    ) -> None:
        self._raw_cells = tuple(cells)
        self._tones = tuple(tones)

    def render_strips(
        self,
        width: int,
        height: int | None,
        style: Style,
        options: RenderOptions,
    ) -> list[Strip]:
        """The line, each cell cut or padded to the width of its column."""
        content = self._content(width)
        return content.render_strips(width, height, style, options)

    def _content(self, width: int) -> Content:
        """The cells side by side on a line of `width` cells."""
        cells = [
            cell.right(size, ellipsis=True)
            if column.right
            else cell.truncate(size, ellipsis=True, pad=True)
            for cell, column, size in zip(
                self._cells, COLUMNS, column_widths(width)
            )
        ]
        return Content(' ' * GAP).join(cells)

    @property
    def _cells(self) -> list[Content]:
        """The text of each cell, in its tone."""
        return [
            Content.styled(text, TONES[tone] if tone else '')
            for text, tone in zip_longest(self._raw_cells, self._tones)
        ]

    def get_optimal_width(self, rules: RulesMap, container_width: int) -> int:
        """The whole width of the container."""
        return container_width

    def get_height(self, rules: RulesMap, width: int) -> int:
        """One line, whatever the width."""
        return 1
