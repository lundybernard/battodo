"""The screen of the keys of a page: a widget module, as `screens.py` is."""

from typing import ClassVar

from textual.binding import BindingType
from textual.containers import Vertical

from .fresh_screen import bound
from .help_page import HelpPage
from .models import short_banner_text
from .page_screen import Banner, BlockText, PageScreen, TextScroll
from .session import Session


class HelpScreen(PageScreen):
    """The keys of the page below."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('back', 'leave'),
        bound('help', 'leave', show=False),
    ]

    def __init__(self, session: Session, page: HelpPage) -> None:
        super().__init__(session)
        self._banner = Banner()
        text = TextScroll(BlockText(page.block, id='help'))
        self._pane = Vertical(self._banner, text)

    def show(self) -> None:
        """Show the notices of a write, which can end below the help."""
        self._banner.show(short_banner_text(self._session.notices))

    def action_leave(self) -> None:
        """Go back, unless the page below shows already."""
        if self.is_active:
            self.app.pop_screen()

    def check_action(
        self, action: str, parameters: tuple[object, ...]
    ) -> bool:
        """Take no key for a new read: it would change the page below."""
        return action != 'read_again'
