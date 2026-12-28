"""The form of the terminal UI: a widget module, as `screens.py` is."""

from asyncio import TimerHandle, get_running_loop
from collections.abc import Callable
from math import inf
from typing import Any, ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.content import Content
from textual.events import Key, Paste
from textual.message import Message
from textual.widgets import Static

from .form_box import FormBox
from .form_field import AnyField, FormRow
from .form_page import FormPage
from .key_table import names, said, shown_key
from .keys import FormKeys, Role
from .models import with_notices
from .outcome import Outcome
from .page_screen import (
    Banner,
    BlockText,
    FreshScreen,
    KeyFooter,
    PageScreen,
    ScrollArea,
    bound,
    wait_hint,
)
from .session import Session

# The role of a key shows that the save before it was a part of a paste.
_TEXT_ROLES = (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE)
# A paste stands in the row of the keys under this name.
_PASTE = 'paste'
_AGAIN = 'press {leave} again to drop what you typed'
# It names the key that the user pressed.
_QUIT_AGAIN = 'a change is not saved: press {key} again to quit without it'
_REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class FormScreen(FreshScreen[None]):
    """The form of `page`, for a change to what the screen `below` shows."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('leave', 'leave'),
        bound('form_banner_down', 'scroll_banner(1)', show=False),
        bound('form_banner_up', 'scroll_banner(-1)', show=False),
    ]
    # What the form says of the last key, below the notices of a write.
    _hint = ''
    # The same of a key that came too soon.
    _wait = ''
    # The save that waits for the text of a paste.
    _held: TimerHandle | None = None
    # Whether the last key can be a line break: a key of `save` is none.
    _ends = False
    # The place where a line break of a paste waits for the text after it.
    _broken: 'tuple[AnyField, object] | None' = None
    # What the last key asked for, `leave` or `quit`: only a second key of the
    # same action confirms it.
    _asked = ''
    # The last key that came through a field. A key can come to the form alone,
    # also while a field has the focus: the key before it can give the focus.
    _received: Key | None = None

    class Sent(Message):
        """The user sends the form on `screen`: `work` writes its change."""

        def __init__(
            self, screen: 'FormScreen', work: Callable[[], Outcome]
        ) -> None:
            super().__init__()
            self.screen = screen
            self.work = work

    def __init__(
        self,
        page: FormPage[Any],
        session: Session,
        below: PageScreen,
        note: Callable[[Key], object],
    ) -> None:
        super().__init__()
        self._page = page
        self._session = session
        self._below = below
        # The program keeps each key by this call.
        self._note = note
        self._banner = Banner()
        self._target = BlockText(page.target, id='target')
        self._rows = [FormRow(field, self._receive) for field in page.fields]
        self._replaced = Static(Content(page.replaced), id='replaced')
        self._replaced.display = False
        self._reduced = Static(Content(_REDUCED), id='reduced')
        self._reduced.display = False
        self._keys = FormKeys()

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A form that is too high scrolls."""
        yield self._banner
        with FormScroll():
            yield self._target
            yield from self._rows
            yield self._replaced
            yield BlockText(self._page.writer, id='writer')
        # A save leaves out what this line names, so it never scrolls away.
        yield self._reduced
        yield KeyFooter()

    def on_input_changed(self) -> None:
        """Say how a field, or its list, differs from what the user typed."""
        self._replaced.display = any(row.is_replaced for row in self._rows)
        self._reduced.display = any(
            row.field.reduces(row.text) for row in self._rows
        )

    def on_screen_resume(self) -> None:
        """Show the banner, which has no text at first."""
        self.show()

    def show(self) -> None:
        """Show what a write says, and the hint of the form."""
        notices = with_notices(self._session.notices, '')
        self._banner.show(self._hint, wait=self._wait, above=notices)

    def on_key(self, event: Key) -> None:
        """Give the focus back to a field: without it, a letter could quit.

        The key only does that, and takes the question back. After a focus
        report of the terminal, Textual gives the focus back itself, and the
        first key counts. A key that quits does the same as in a field.
        """
        if event is self._received:
            return
        if _quits(event):
            if not self._rows[0].takes(event):
                event.stop()
        elif self.focused is None:
            event.stop()
            if self.is_fresh(event):
                self._take_back()
                self.focus_next()

    def on_text_area_changed(self) -> None:
        """Say the same of a field with several lines."""
        self.on_input_changed()

    def _receive(self, field: 'AnyField', event: Key | Paste) -> bool:
        """Do what a key or a paste in `field` stands for.

        The answer says whether the field, or the program, goes on with a
        key. A key can still wait for the field after the form is gone.
        """
        if isinstance(event, Key):
            self._received = event
            self._note(event)
        if not (self.is_active and self.is_fresh(event)):
            return False
        name = event.key if isinstance(event, Key) else _PASTE
        pressed = shown_key(name)
        copied = _quits(event) and self._copy(name, field)
        quits = _quits(event) and not copied
        if not (quits or name in names('leave')):
            self._take_back()
        role = self._keys.role(
            name,
            event.time,
            lines=field.has_lines,
            once=quits and self._asked == 'quit',
        )
        if self._held and role in _TEXT_ROLES:
            self._held.cancel()
            self._held = None
            self._broken = (field, field.selection) if self._ends else None
        elif role is not Role.DROP and self._held:
            self._send()
        if self._session.writes:
            return quits
        if role is Role.DROP:
            if self._asked:
                wait = self._counted(wait_hint(pressed))
                self._say('', wait)
            return False
        self._ends = name not in names('save')
        self._end_line(field, event, role)
        # The bindings would run after the keys that wait for the field.
        if name in names('leave'):
            self.action_leave()
            return False
        if quits:
            return self._gives_up('quit', _QUIT_AGAIN.format(key=pressed))
        key = said('{save}' if field.has_lines else '{save_line}')
        self._say(self._page.save_again(key) if role is Role.BREAK else '')
        if role is Role.SEND:
            self.action_send()
            return False
        if isinstance(event, Paste):
            field.put(event.text)
        if role is Role.LINE:
            field.put('\n')
        return not copied and role not in (Role.BREAK, Role.LINE)

    def _copy(self, name: str, field: 'AnyField') -> bool:
        """Copy the selected text, if the key `name` does so before it quits.

        The binding would run after the keys that wait for the field. One of
        them can end the selection, and the key would then quit.
        """
        if self.active_bindings[name].binding.action == 'quit':
            return False
        selected = field.selected_text if field is self.focused else ''
        text = selected or self.get_selected_text()
        if text is None:
            return False
        self.app.copy_to_clipboard(text)
        return True

    def _end_line(
        self, field: 'AnyField', event: Key | Paste, role: Role
    ) -> None:
        """Put a space for the last line break, if `event` is more text.

        A click can move the cursor away from the line break, and no space
        follows then. Every key but a tab drops the line break: the text after
        a tab of a paste still comes to the same field. In a field with several
        lines, a line break never waits.
        """
        here = (field, field.selection)
        is_text = isinstance(event, Paste) or event.is_printable
        if is_text and self._broken == here and not field.has_lines:
            field.put(' ')
        if not (isinstance(event, Key) and event.key == 'tab'):
            is_break = role is Role.BREAK and self._ends
            self._broken = here if is_break else None

    def _say(self, hint: str, wait: str = '') -> None:
        """Show `hint` or `wait`, or none, in place of the last one."""
        if (hint, wait) != (self._hint, self._wait):
            self._hint, self._wait = hint, wait
            self.show()

    def action_leave(self) -> None:
        """Go back, or ask for a second key before a typed text goes."""
        if self._gives_up('leave', said(_AGAIN)):
            self.dismiss()

    def _gives_up(self, action: str, hint: str) -> bool:
        """Whether a typed text can go. If it cannot, show `hint`.

        It can go only while the hint of the same `action` stands.
        """
        if self._asked == action or not self._is_changed:
            return True
        self._asked = action
        self.accept()
        self._say(hint)
        return False

    @property
    def _is_changed(self) -> bool:
        """Whether the user would lose a text with the form."""
        return any(row.is_changed for row in self._rows)

    def _take_back(self) -> None:
        """Take the question back: the last key was no answer to it."""
        if self._asked:
            self._asked = ''
            self._say('')

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen."""
        self._banner.scroll_relative(y=lines)

    def action_send(self) -> None:
        """Send the form, unless the next key shows that this one was text."""
        # A timer of Textual can skip its only call on a busy machine.
        self._held = get_running_loop().call_later(self._keys.wait, self._send)

    def _send(self) -> None:
        """Send the form, or say what it needs first."""
        if self._held:
            self._held.cancel()
            self._held = None
        if self._filled.lack is None:
            self._mark(None)
            # The form takes no text from here on.
            self._session.begin(self._filled.change)
            self.post_message(self.Sent(self, self._filled.write))
        else:
            self._mark(self._filled.lack.field)
            self._say(self._filled.lack.hint)

    @property
    def _filled(self) -> FormPage[Any]:
        """The page with the texts of the fields."""
        return self._page.filled(
            {row.field.name: row.text for row in self._rows}
        )

    def _mark(self, name: str | None) -> None:
        """Mark the field with this name alone, and put the focus on it."""
        for row in self._rows:
            row.mark(refused=row.field.name == name)

    def follow(self, outcome: Outcome) -> None:
        """Show the change of the next send, and mark the field of a refusal.

        The screen below follows the outcome too.
        """
        self._page = self._filled.after(outcome)
        self._target.show(self._page.target)
        for row, field in zip(self._rows, self._page.fields):
            row.field = field
            row.fill(field.text)
        self._below.follow(outcome)
        if not outcome.written:
            self._mark(outcome.field)
        if outcome.asks:
            # The user has not seen the new target yet.
            self._shown_at = inf
            self.call_after_refresh(self._ask_again)

    def _ask_again(self) -> None:
        """Take keys again, and a save only after a time to read."""
        self._take_keys()
        self._keys.ask(self._shown_at)


def _quits(event: Key | Paste) -> bool:
    """Whether `event` is a key that quits: a field types a letter."""
    return (
        isinstance(event, Key)
        and event.key in names('quit')
        and not event.is_printable
    )


class FormScroll(ScrollArea, can_focus=False):
    """The part of a form that scrolls. The focus stays on the fields."""

    def on_resize(self) -> None:
        """Keep the cursor of a box on the screen: a note can take lines."""
        for box in self.query(FormBox):
            box.reveal_cursor()
