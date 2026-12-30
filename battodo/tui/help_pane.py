"""The pane of the help of a page: a widget module, as `screens.py` is."""

from collections.abc import Mapping
from typing import ClassVar, Literal

from textual.containers import Vertical

from .help_page import HelpPage
from .models import short_banner_text
from .page_screen import Banner, BlockText, TextScroll
from .session import Session
from .task_page import Block


class HelpPane(Vertical):
    """The keys and the commands of the page below."""

    # The page: a row of `BOTTOM_ROWS`.
    kind = 'help'
    # Whether a key of the page can ask for a write.
    asks: ClassVar[Literal[False]] = False
    # Whether the page stays after its write is done.
    stays = False
    # What the key of each row does: a method of the pane, or of the screen. A
    # new read would change the page below, so the help has no key for it.
    actions: ClassVar[Mapping[str, str]] = {
        'banner_down': 'screen.scroll_banner(1)',
        'banner_up': 'screen.scroll_banner(-1)',
        'back': 'screen.leave',
        'help': 'screen.leave',
    }
    # The commands that are not the same on every page.
    commands: ClassVar[Mapping[str, str]] = {'show_help': 'screen.say_help'}

    def __init__(
        self, session: Session, page: HelpPage, commands: Block
    ) -> None:
        self._session = session
        self._banner = Banner()
        text = TextScroll(
            BlockText(page.block, id='help'),
            BlockText(commands, id='commands'),
        )
        super().__init__(self._banner, text)

    def show(self) -> None:
        """Show the notices of a write, which can end below the help."""
        self._banner.show(short_banner_text(self._session.notices))
