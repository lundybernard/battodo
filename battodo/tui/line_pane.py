"""The panes of the home page and of a list: a widget module."""

from collections.abc import Callable, Mapping
from functools import partial
from typing import ClassVar, Literal

from textual.containers import Vertical
from textual.content import Content
from textual.widget import Widget
from textual.widgets import Static

from .addition import Addition
from .key_table import said
from .labels import HEADINGS
from .line_list import CellRow, LineList
from .models import (
    COLUMNS,
    HomePage,
    Line,
    ListLine,
    ListPage,
    TaskLine,
    with_notices,
)
from .outcome import Outcome
from .page_message import AddAsked, ManageAsked, Request
from .page_screen import Banner
from .session import Answer, Session
from .task_page import TaskPage
from .task_pane import TaskPane

# The actions that open a form for a task that a page of lines shows.
_FORMS = ('tick', 'done', 'scratch')


class HomePane(Vertical):
    """The ranked view across the lists, one section per list."""

    # The page: a row of `BOTTOM_ROWS`, and a heading in `help_page.py`.
    kind = 'home'
    # Whether a key of the page can ask for a write.
    asks: ClassVar[Literal[True]] = True
    # Whether the page stays after its write is done: it shows more than one
    # task.
    stays = True
    # The row of `HEADINGS` that the message row keeps at the next key.
    kept_row = 'no_line'
    # The commands that are not the same on every page. No page is above this
    # one, so no command goes back.
    commands: ClassVar[Mapping[str, str]] = {
        'show_help': 'screen.help',
        'read_source': 'screen.read_again',
        'save_and_leave': "screen.act('how_to_quit')",
    }
    _every_list = False

    def __init__(self, session: Session) -> None:
        self._session = session
        self._table = LineTable(session, lambda: self._page)
        super().__init__(*self._table.widgets)
        # What the key of each row does: an action of the screen, or a method
        # that gives the screen its reply.
        self.actions: Mapping[str, str | Callable[[], _Reply]] = {
            **self._table.actions,
            'add': self._add,
            'every_list': self._show_every_list,
            'help': 'screen.help',
            'how_to_quit': partial(_said, 'how_to_quit'),
        }

    @property
    def forms(self) -> tuple[str, ...]:
        """The actions that open a form for a task that the page shows."""
        return self._table.forms

    @property
    def _page(self) -> HomePage:
        """The home page in the last read."""
        return HomePage(self._session.view, every_list=self._every_list)

    def _add(self) -> '_Reply':
        """Ask for the form of a new task in the list under the cursor."""
        return self._table.add(self._table.list_name)

    def _show_every_list(self) -> '_Reply':
        """Show each list that the view leaves out too, or hide it again.

        A refused read has no list to show. The top of the page says why.
        """
        self._every_list = not self._every_list
        self.show()
        if self._session.view.value is None:
            return ''
        return _said('every_list' if self._every_list else 'lists_of_view')

    def show(self) -> None:
        """Show the page, with its hint above the notices."""
        self._table.show()

    def opened(self, line: Line | None) -> '_Reply':
        """The page of a line that the user opens, or why there is none."""
        return self._table.opened(line)

    def updated(self, line: Line | None) -> '_Reply':
        """The form that updates the task of a line, or what `opened` gives."""
        return self._table.updated(line)

    def follow(self, outcome: Outcome) -> None:
        """Show the page of a new read, with the cursor on a new task."""
        self._table.follow(outcome)

    def tell(self, hint: str) -> None:
        """Show a hint in the banner, until the page takes another key."""
        self._table.tell(hint)

    def drop_hint(self) -> None:
        """Take the hint away from the top of the page, if there is one."""
        self._table.drop_hint()


class ListPane(Vertical):
    """One list in full, parked or not."""

    # Each of these has the meaning that it has in `HomePane`.
    kind = 'list'
    asks: ClassVar[Literal[True]] = True
    stays = True
    kept_row = 'no_line'
    commands: ClassVar[Mapping[str, str]] = {
        'show_help': 'screen.help',
        'read_source': 'screen.read_again',
    }

    def __init__(self, session: Session, list_name: str) -> None:
        self._session = session
        self._list_name = list_name
        self._table = LineTable(session, lambda: self._page)
        super().__init__(*self._table.widgets)
        self.actions: Mapping[str, str | Callable[[], _Reply]] = {
            **self._table.actions,
            # A new task goes to the list of the page, also without a line.
            'add': partial(self._table.add, list_name),
            'back': 'screen.leave',
            'help': 'screen.help',
        }

    @property
    def forms(self) -> tuple[str, ...]:
        """The actions that open a form for a task that the page shows."""
        return self._table.forms

    @property
    def _page(self) -> ListPage:
        """The page of the list in the last read."""
        return ListPage(self._session.view, self._list_name)

    def show(self) -> None:
        """Show the page, with its hint above the notices."""
        self._table.show()

    def opened(self, line: Line | None) -> '_Reply':
        """The page of a line that the user opens, or why there is none."""
        return self._table.opened(line)

    def updated(self, line: Line | None) -> '_Reply':
        """The form that updates the task of a line, or what `opened` gives."""
        return self._table.updated(line)

    def follow(self, outcome: Outcome) -> None:
        """Show the page of a new read, with the cursor on a new task."""
        self._table.follow(outcome)

    def tell(self, hint: str) -> None:
        """Show a hint in the banner, until the page takes another key."""
        self._table.tell(hint)

    def drop_hint(self) -> None:
        """Take the hint away from the top of the page, if there is one."""
        self._table.drop_hint()


# What a key or a line gives to the screen: a request to post, a pane to open,
# or a line for the message row, '' for none.
_Reply = Request | ListPane | TaskPane | str


class LineTable:
    """The widgets of a page of lines, and the replies that both panes give.

    Parameters
    ----------
    session : Session
        The source of the page.
    page : Callable[[], HomePage | ListPage]
        Gives the page of the last read.
    """

    # What the page says of the last key, if it can need more than one row.
    _hints: tuple[str, ...] = ()

    def __init__(
        self, session: Session, page: Callable[[], HomePage | ListPage]
    ) -> None:
        self._session = session
        self._page = page
        self._banner = Banner()
        self._heading = Static(id='heading')
        self._note = Static(id='note')
        self._lines = LineList()
        # What the key of each row does on both pages.
        self.actions: Mapping[str, str | Callable[[], _Reply]] = {
            'read_again': 'screen.read_again',
            'banner_down': 'screen.scroll_banner(1)',
            'banner_up': 'screen.scroll_banner(-1)',
            'tick': partial(self._manage, 'done'),
            'done': partial(self._manage, 'done'),
            'scratch': partial(self._manage, 'scratched'),
        }

    @property
    def widgets(self) -> tuple[Widget, ...]:
        """The widgets, from the top down."""
        columns = CellRow(column.name for column in COLUMNS)
        return (
            self._banner,
            self._heading,
            Static(columns, id='columns'),
            self._note,
            self._lines,
        )

    def _manage(self, outcome: str) -> _Reply:
        """Ask for the form that closes the task of the line, or say why not.

        The form shows `outcome` first. A task that is not open has no form.
        """
        if not isinstance(self._lines.line, TaskLine):
            return _said('task_first')
        return self._form(self._lines.line, outcome)

    def _form(self, line: TaskLine, outcome: str) -> _Reply:
        """Ask for the form of the task of `line`, at `outcome`."""
        page = TaskPage(self._session.view, line.key, Answer(()))
        managing = page.managing(outcome, self._session.today)
        if managing is None:
            return ''
        if managing.refusal:
            self.tell(managing.refusal)
            return ''
        return Request(ManageAsked, managing)

    def tell(self, hint: str) -> None:
        """Show a hint in the banner."""
        self._hints = (hint,)
        self.show()

    def show(self) -> None:
        """Fill the widgets with the page of the last read."""
        self._fill(self._page())

    def _fill(self, page: HomePage | ListPage) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(self._notices, page.banner))
        self._heading.update(Content(page.heading))
        self._note.update(Content(page.note))
        self._note.display = bool(page.note)
        self._lines.show(page.lines)

    @property
    def _notices(self) -> tuple[str, ...]:
        """The hint, then what the session says of a write."""
        return (*self._hints, *self._session.notices)

    def drop_hint(self) -> None:
        """Take the hint away, if there is one."""
        if self._hints:
            self._hints = ()
            self.show()

    @property
    def forms(self) -> tuple[str, ...]:
        """The actions that open a form.

        On the line of a list, an update opens the list.
        """
        if isinstance(self._lines.line, TaskLine):
            return ('update', *_FORMS)
        return _FORMS

    def add(self, list_name: str | None) -> _Reply:
        """Ask for the form of a new task, or say that no list gets it."""
        if list_name is None:
            return _said('no_line')
        return Request(AddAsked, Addition(list_name))

    @property
    def list_name(self) -> str | None:
        """The name of the list under the cursor, or None without a line."""
        return self._lines.line.list_name if self._lines.line else None

    def opened(self, line: Line | None) -> _Reply:
        """The page of `line`, or why there is none.

        A later key can fill the page before a message without a line arrives,
        and the text is then false.
        """
        if line is None:
            return '' if self._lines.line else _said('no_line')
        if isinstance(line, ListLine):
            return ListPane(self._session, line.list_name)
        return TaskPane(self._session, line.key)

    def updated(self, line: Line | None) -> _Reply:
        """The form of the task of `line`, or the page of a list."""
        if isinstance(line, TaskLine):
            return self._form(line, 'open')
        return self.opened(line)

    def follow(self, outcome: Outcome) -> None:
        """Show the page of a new read, with the cursor on a new task."""
        if outcome.written:
            self.show()
            self._lines.point(outcome.task_id)


def _said(row: str) -> str:
    """A row of `HEADINGS`, with the keys that it names."""
    return said(HEADINGS[row])
