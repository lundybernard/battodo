"""The parts that the screens of the terminal UI share.

This is a widget module, as `screens.py` is.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any, ClassVar, NamedTuple, Protocol, cast

from textual.app import App, ComposeResult
from textual.binding import ActiveBinding, Binding, BindingType
from textual.containers import VerticalScroll
from textual.content import Content
from textual.events import Key
from textual.geometry import Offset, Size
from textual.message import Message
from textual.selection import Selection
from textual.style import Style
from textual.widget import Widget
from textual.widgets import Footer, Static
from textual.widgets._footer import FooterKey

from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .command_line import CommandScreen
from .edit import Edit
from .fresh_screen import bound
from .history_page import INDENT
from .key_table import TABLE, entry_keys, names, said
from .labels import HEADINGS
from .managing import Managing
from .outcome import Outcome
from .reopening import Reopening
from .session import Session
from .task_page import Block, Entry

# The home screen has no such key, because no screen is below it.
BACK = bound('back', 'app.pop_screen')
HELP = bound('help', 'help')
# The style of each kind of text inside a widget: the heading of a list or a
# task, the count of the rest of a list, the mark before an entry, the title
# of a block, the day, the headline and the writer of an event, and a due date
# that has passed. A string can name a colour of the theme. A colour needs its
# own background, or the cursor line can hide it. `auto` is white on a dark
# background, and black on a light one.
TONES: dict[str, Style | str] = {
    'heading': Style(bold=True),
    'rest': Style(dim=True),
    'mark': Style(dim=True),
    'block title': Style(bold=True, underline=True),
    'event day': Style(dim=True),
    'event headline': Style(bold=True),
    'event writer': Style(dim=True),
    'late': 'auto on $error-muted',
}


class PageScreen(CommandScreen):
    """One page of the last read of a session, in the pane of a subclass."""

    _pane: Widget
    # The actions that open a form for a task that the page shows.
    _forms: ClassVar[tuple[str, ...]] = ()
    _commands: ClassVar[Mapping[str, str]] = {
        # A page has no change to save or to drop.
        'save_and_leave': 'app.pop_screen',
        'quit_all': 'app.quit',
        'quit_and_drop': 'app.quit',
        'show_help': 'help',
    }
    # What the page says of the last key, if it can need more than one row.
    _hints: tuple[str, ...] = ()

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('read_again', 'read_again'),
        bound('banner_down', 'scroll_banner(1)'),
        bound('banner_up', 'scroll_banner(-1)'),
    ]

    class AddAsked(Message):
        """The user asks for the form of a new task, on `screen`."""

        def __init__(self, screen: 'PageScreen', addition: Addition) -> None:
            super().__init__()
            self.screen = screen
            self.addition = addition

    class EditAsked(Message):
        """The user asks for the form of an edit, on `screen`."""

        def __init__(self, screen: 'PageScreen', edit: Edit) -> None:
            super().__init__()
            self.screen = screen
            self.edit = edit

    class NoteAsked(Message):
        """The user asks for the form of a new note, on `screen`."""

        def __init__(
            self, screen: 'PageScreen', annotation: Annotation
        ) -> None:
            super().__init__()
            self.screen = screen
            self.annotation = annotation

    class ManageAsked(Message):
        """The user asks for the form that closes a task, on `screen`."""

        def __init__(self, screen: 'PageScreen', managing: Managing) -> None:
            super().__init__()
            self.screen = screen
            self.managing = managing

    class Asked(Message):
        """A close needs an answer first: the tick of a last subtask."""

        def __init__(self, screen: 'PageScreen', closing: Closing) -> None:
            super().__init__()
            self.screen = screen
            self.closing = closing

    class Ticked(Asked):
        """The user ticks a subtask on `screen`."""

    class ReopenAsked(Message):
        """The user asks on `screen` to open a ticked subtask again."""

        def __init__(self, screen: 'PageScreen', reopening: Reopening) -> None:
            super().__init__()
            self.screen = screen
            self.reopening = reopening

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def compose(self) -> ComposeResult:
        """The widgets of the screen."""
        # A screen can close before its widgets are complete, and a `Header`
        # of Textual then ends the program with a traceback.
        yield Static(self._title_line, id='title')
        yield self._pane
        yield KeyFooter()
        yield self._message_row
        yield self._command_line

    @property
    def _title_line(self) -> Content:
        """The name of the program, and the path of the source."""
        return self.app.format_title(self.app.title, self.app.sub_title)

    def on_screen_resume(self) -> None:
        """Show the page: another screen can have read the source again."""
        self.show()

    def action_read_again(self) -> None:
        """Read the source again, and show the page of the new read.

        The read runs here and in no worker: a read waits for no lock, and
        it takes about 20 ms for a journal of 1000 records.
        """
        self._session.read_again()
        self.show()
        self._answer('read_again')

    def refuse_paste(self) -> None:
        """Say that a paste changes nothing, and close the command line."""
        self._answer('command_paste' if self.is_commanding else 'page_paste')
        self.close_command()

    def refuse_keys(self) -> None:
        """Say that the keys for a form that is closed did nothing."""
        self._tell(HEADINGS['keys_dropped'])

    def _answer(self, row: str) -> None:
        """Say a row of `HEADINGS`, until the page takes another key."""
        self._remark(said(HEADINGS[row]))

    def accept(self) -> None:
        """Take the line of `_remark` away: the page took a key."""
        super().accept()
        if self._message_row.line == self._remarked:
            self._message_row.clear()
        self._drop_hints()

    def _drop_hints(self) -> None:
        """Take the hint away from the top of the page, if there is one."""
        if self._hints:
            self._hints = ()
            self.show()

    def takes(self, key: Key, *, after: float) -> bool:
        """Whether the page takes `key`, by the actions of `_forms`.

        The user can press a key for a form before the page shows its task.
        The tick of a subtask has a guard of its own. A key for a form counts
        only after the time `after`.
        """
        opens = key.key in names(*self._forms)
        return not opens or (self.is_fresh(key) and key.time > after)

    def _ask(
        self,
        change: Addition | Annotation | Edit | Managing | None,
        asked: Callable[['PageScreen', Any], Message],
    ) -> None:
        """Ask for the form of `change`, if the task is open and has an id."""
        if change:
            self._post(asked(self, change), change.refusal)

    def _post(self, asked: Message, refusal: str) -> None:
        """Ask the program for a form, or say why there is none."""
        if refusal:
            self._tell(refusal)
        else:
            self.post_message(asked)

    def _tell(self, hint: str) -> None:
        """Show a hint in the banner, until the user presses another key."""
        self._hints = (hint,)
        self.show()

    @property
    def _notices(self) -> tuple[str, ...]:
        """The hint, then what the session says of a write."""
        return (*self._hints, *self._session.notices)

    def show(self) -> None:
        """Show the page in the pane. Each screen has its own page."""

    def follow(self, outcome: Outcome) -> None:
        """Go to what a write changed. Each screen has its own way.

        The tick of a last subtask asks the user first.
        """
        if isinstance(outcome.asks, Closing):
            self.post_message(self.Asked(self, outcome.asks))

    def action_help(self) -> None:
        """Ask the program for the keys of the page."""
        self.post_message(HelpAsked(self))

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen.

        A key can arrive before the screen has its banner.
        """
        for banner in self.query(Banner):
            banner.scroll_relative(y=lines)


class HelpAsked(Message):
    """The user asks for the keys of `screen`.

    Textual names the handler after the class and what holds it, so the class
    stands in no screen: each kind of page posts it.
    """

    def __init__(self, screen: 'HelpedPage') -> None:
        super().__init__()
        self.screen = screen


class HelpedPage(Protocol):
    """A page, as the program reads it to show its help."""

    @property
    def kind(self) -> str:
        """The name of the page: a heading in `help_page.py`."""

    @property
    def command_help(self) -> Block:
        """The commands that do something on the page."""

    @property
    def is_active(self) -> bool:
        """Whether the page is the highest screen."""

    @property
    def active_bindings(self) -> Mapping[str, ActiveBinding]:
        """The binding that acts for each key."""


def titled_lines(title: str, entries: Iterable[Entry]) -> Content:
    """A title, then each entry on a line of its own."""
    lines = [Content.styled(title, TONES['block title'])]
    lines += [marked_line(entry) for entry in entries]
    return Content('\n').join(lines)


def marked_line(entry: Entry) -> Content:
    """An entry, with its mark in a style that no text has."""
    return Content.styled(entry.mark, TONES['mark']) + Content(entry.text)


class KeyFooter(Footer):
    """The bottom row of a screen. It scrolls sideways on a narrow screen."""

    # `FooterKey` and `_bindings_ready` are private names of Textual, so an
    # update of Textual can break this class, and with it each screen.

    def compose(self) -> ComposeResult:
        """The entries of the row, from left to right."""
        # Textual composes once before the screen knows its bindings.
        if self._bindings_ready:
            yield from self._entries(self._actions)

    def _entries(self, actions: Mapping[str | None, str]) -> ComposeResult:
        """An entry for each action of the row that has a key now."""
        # Each screen of the program has a `bottom_row`.
        for row in cast(Any, self.screen).bottom_row:
            if row in actions:
                yield self._entry(row, actions[row])

    @property
    def _actions(self) -> dict[str | None, str]:
        """The action of each active binding, by the name of its row."""
        return {
            each.binding.id: each.binding.action
            for each in self.screen.active_bindings.values()
        }

    def _entry(self, row: str, action: str) -> FooterKey:
        """The keys of an action and its word. A click presses the first."""
        keys = entry_keys(row)
        shown = '/'.join(key_text(self.app, key) for key in keys)
        entry = FooterKey(keys[0], shown, TABLE[row].label, action)
        return entry.data_bind(compact=Footer.compact)

    def watch_scroll_x(self, old_value: float, new_value: float) -> None:
        """Keep the target of the scroll with the view."""
        super().watch_scroll_x(old_value, new_value)
        keep_target(self)


def key_text(app: App[Any], key: str) -> str:
    """One key as the bottom row and the help show it."""
    return app.get_key_display(Binding(key, ''))


class ScrollArea(VerticalScroll):
    """A part of a screen that scrolls."""

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        """Keep the target of the scroll with the view."""
        super().watch_scroll_y(old_value, new_value)
        keep_target(self)


# Workaround for a fault of Textual:
# The next step of a scroll counts from its target, and Textual moves the view
# without the target in two cases. `PlainScrollTests` holds its guard tests.
# - A content gets smaller, or its view gets larger. When Textual clamps the
#   target of both axes, only `LineList` needs this function, without the
#   clamp.
# - A list takes its options again. When Textual resets the target, the clamp
#   alone is enough, with and without a running scroll.
# When Textual does both, remove the function and each watcher of a scroll
# that calls the function. A known limit: when a content gets smaller and
# larger again in one running scroll, the next step counts from the lowest
# clamp.
def keep_target(area: Widget) -> None:
    """Put the target of each axis where the view stands, or will stand."""
    for place, target in (
        ('scroll_x', 'scroll_target_x'),
        ('scroll_y', 'scroll_target_y'),
    ):
        end = getattr(area, place)
        if area.app.animator.is_being_animated(area, place):
            end = min(getattr(area, target), getattr(area, f'max_{place}'))
        setattr(area, target, end)


class TextScroll(ScrollArea):
    """A text that the keys scroll."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('down', 'scroll_down'),
        bound('up', 'scroll_up'),
        bound('first', 'scroll_home'),
        bound('last', 'scroll_end'),
        bound('page_down', 'page_down'),
        bound('page_up', 'page_up'),
    ]


class Banner(ScrollArea, can_focus=False):
    """The warnings and the refusal of a page. It is empty without one."""

    def __init__(self) -> None:
        super().__init__()
        self._text = Static(id='banner')

    def compose(self) -> ComposeResult:
        """The widget of the text."""
        yield self._text

    def show(self, text: str) -> None:
        """Show the text, or take no room without one."""
        self._text.update(Content(text))
        self._text.display = bool(text)


class IndentedText(Widget):
    """Lines that go on behind an indent where the screen is too narrow.

    So no part of a stored text starts where a line of the page starts.
    """

    def __init__(
        self,
        lines: Iterable['Line'],
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self._set_lines(lines)

    def _set_lines(self, lines: Iterable['Line']) -> None:
        """Take the lines. Their tabs expand here, and not at each read."""
        self._lines = tuple(line.expanded for line in lines)

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """The count of the lines on a screen of this width."""
        return self._text(width).get_height({}, max(width, 1))

    def render(self) -> Content:
        """The lines at the width of the widget."""
        return self._text(self.content_size.width)

    def _text(self, width: int) -> Content:
        """Each line on as many lines as it needs at this width."""
        return Content('\n').join(row.shown for row in self._rows(width))

    def _rows(self, width: int) -> Iterator['_Row']:
        """The parts of each line at this width."""
        for y, line in enumerate(self._lines):
            yield from line.rows(y, width)

    def get_selection(self, selection: Selection) -> tuple[str, str]:
        """The selected part of the lines, as they are before the wrap."""
        # Each read of the rows wraps every line again.
        rows = self._shown_rows
        start, end = (
            None if place is None else self._unwrapped(place, rows)
            for place in selection
        )
        return Selection(start, end).extract(self._unwrapped_text), '\n'

    def _unwrapped(self, place: Offset, rows: list['_Row']) -> Offset:
        """Where a place on the screen stands in the lines.

        A selection stays when the screen gets wider, so its place can stand
        below the last row. It is then the end of the lines.
        """
        if place.y < len(rows):
            return rows[place.y].unwrapped(place.x)
        return Offset(len(self._unwrapped_lines[-1]), len(self._lines) - 1)

    @property
    def _shown_rows(self) -> list['_Row']:
        """The rows at the width of the widget."""
        return list(self._rows(self.content_size.width))

    # Workaround for a fault of Textual:
    # `extract` drops an empty last line, so a line feed ends the text. When
    # `extract` of the locked Textual keeps an empty last line, join the lines
    # without the line feed at the end, and remove the guard test.
    @property
    def _unwrapped_text(self) -> str:
        """The lines as they are before the wrap, each with its line feed."""
        return '\n'.join(self._unwrapped_lines) + '\n'

    @property
    def _unwrapped_lines(self) -> list[str]:
        """The text of each line at the width of the widget."""
        return [
            line.whole(self.content_size.width).plain for line in self._lines
        ]


class Line(NamedTuple):
    """A line of a page: a mark, then a text. The mark never wraps.

    Each later part of the text stands behind `indent`. A line that `is_cut`
    has no later part: it loses the end of a long text.
    """

    text: Content
    mark: Content = Content('')
    indent: Content = Content(INDENT)
    is_cut: bool = False

    @property
    def expanded(self) -> 'Line':
        """The line with spaces for each tab of its text, as `wrap` puts them.

        A place on the screen counts these spaces.
        """
        return self._replace(text=self.text.expand_tabs())

    def whole(self, width: int) -> Content:
        """The line on a screen of this width, before the wrap."""
        return self.mark + self._text(width)

    def rows(self, y: int, width: int) -> Iterator['_Row']:
        """The parts of the line at this width. `y` is its place on the page."""
        text = self._text(width)
        first, *later = text.wrap(self._room(width))
        yield _Row(self.mark + first, Offset(0, y), Content(''))
        end = len(first.plain.rstrip())
        for part in later:
            # The wrap leaves out the spaces before a part.
            shown = part.plain.rstrip()
            start = text.plain.index(shown, end)
            end = start + len(shown)
            place = Offset(len(self.mark) + start, y)
            yield _Row(part, place, self.indent)

    def _text(self, width: int) -> Content:
        """The text that a screen of this width has room for."""
        if self.is_cut:
            return self.text.truncate(self._room(width), ellipsis=True)
        return self.text

    def _room(self, width: int) -> int:
        """The cells for the text: a character can take two of them."""
        return max(width - len(self.indent), 2)


class _Row(NamedTuple):
    """A part of a line, where it starts in the lines, and its indent."""

    part: Content
    start: Offset
    indent: Content

    @property
    def shown(self) -> Content:
        """The part, behind the indent."""
        return self.indent + self.part

    def unwrapped(self, x: int) -> Offset:
        """Where the character `x` of the row stands in the lines.

        A selection stays when the screen gets narrower, so `x` can stand
        behind the row. It is then the end of the row.
        """
        column = max(x - len(self.indent), 0)
        place = min(column, len(self.part))
        return self.start + (place, 0)


class BlockText(IndentedText):
    """The title of a block, and its entries.

    A long text goes on below its own start, so no part of it can read as a
    label. This needs a screen of 19 columns: on a smaller one, Textual wraps
    the lines again.
    """

    def __init__(self, block: Block, id: str) -> None:
        super().__init__(_block_lines(block), id=id)

    def show(self, block: Block) -> None:
        """Show another block, which can take another count of lines."""
        self._set_lines(_block_lines(block))
        self.refresh(layout=True)


def _block_lines(block: Block) -> Iterator[Line]:
    """Each line of the title, then a line for each entry."""
    for title in titled_lines(block.title, ()).split():
        yield Line(title, indent=Content(''))
    for entry in block.entries:
        indent = Content.styled(' ' * len(entry.mark), TONES['mark'])
        yield Line(
            Content(entry.text),
            mark=Content.styled(entry.mark, TONES['mark']),
            indent=indent,
            is_cut=entry.is_cut,
        )
