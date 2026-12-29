"""The screen of the help of a page: a widget module, as `screens.py` is."""

from collections.abc import Mapping
from typing import ClassVar

from textual.binding import BindingType
from textual.containers import Vertical

from .fresh_screen import bound
from .help_page import HelpPage
from .models import short_banner_text
from .page_screen import Banner, BlockText, PageScreen, TextScroll
from .session import Session
from .task_page import Block


class HelpScreen(PageScreen):
    """The keys and the commands of the page below."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('back', 'leave'),
        bound('help', 'leave'),
    ]
    _commands: ClassVar[Mapping[str, str]] = {
        **PageScreen._commands,
        'go_up': 'leave',
        'drop': 'leave',
        'save_and_leave': 'leave',
        'show_help': 'say_help',
    }

    kind = 'help'

    def __init__(
        self, session: Session, page: HelpPage, commands: Block
    ) -> None:
        super().__init__(session)
        self._banner = Banner()
        text = TextScroll(
            BlockText(page.block, id='help'),
            BlockText(commands, id='commands'),
        )
        self._pane = Vertical(self._banner, text)

    def show(self) -> None:
        """Show the notices of a write, which can end below the help."""
        self._banner.show(short_banner_text(self._session.notices))

    def action_leave(self) -> None:
        """Go back, unless the page below shows already."""
        if self.is_active:
            self.app.pop_screen()

    def action_say_help(self) -> None:
        """Say that the page is the help already."""
        self._answer('help_shows')

    def check_action(
        self, action: str, parameters: tuple[object, ...]
    ) -> bool:
        """Take no key for a new read: it would change the page below."""
        return action != 'read_again'
