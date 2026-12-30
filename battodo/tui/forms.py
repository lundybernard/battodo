"""The form of the terminal UI: a widget module, as `screens.py` is."""

from collections.abc import Callable, Mapping
from functools import partial
from math import inf
from time import monotonic
from typing import Any, ClassVar
from weakref import WeakSet

from textual.app import ComposeResult
from textual.await_complete import AwaitComplete
from textual.binding import BindingType
from textual.events import Key, Paste
from textual.geometry import Region
from textual.message import Message
from textual.widget import Widget

from .command_line import CommandScreen
from .fields_pane import FieldsPane
from .form_event import is_free_tab, is_quit, is_text, key_name
from .form_field import FormRow
from .form_help import FormHelp
from .form_page import FormPage
from .form_rows import FormRows
from .fresh_screen import bound, wait_hint
from .held_key import KeyWait
from .kept_keys import KeptKeys
from .key_table import BOTTOM_ROWS, command_row, names, said, shown_key
from .keys import FormKeys, Role
from .labels import HEADINGS
from .line_key import LineKey
from .models import short_banner_text
from .outcome import Outcome
from .page_message import PageBelow
from .page_screen import KeyFooter
from .session import Session

# The action of each row of the key table that `FormScreen` binds.
_ACTIONS = {
    'next_field': 'next_field',
    'previous_field': 'previous_field',
    'form_banner_down': 'scroll_banner(1)',
    'form_banner_up': 'scroll_banner(-1)',
}
_AGAIN = 'press {leave} again to drop what you typed'
# It names the key that the user pressed.
_QUIT_AGAIN = 'a change is not saved: press {key} again to quit without it'


class FormScreen(CommandScreen):
    """The form of `page`, for a change to what the screen `below` shows.

    The focus on a line is navigation mode, and the focus in its field is edit
    mode.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        bound(row, action) for row, action in _ACTIONS.items()
    ]
    _commands: ClassVar[Mapping[str, str]] = {
        'save_and_stay': 'save_and_stay',
        'save_and_leave': 'save_and_leave',
        'quit_all': 'quit_unchanged',
        'quit_and_drop': 'quit_and_drop',
        'show_help': 'help',
    }
    _commands_hint = 'form_commands'
    kind = 'form'
    # Whether the last key can be a line break: a key of `save` is none.
    _ends = False
    # The place where a line break of a paste waits for the text after it.
    _broken: 'tuple[FormRow, object] | None' = None
    # What the last key asked for, `leave` or `quit`: only a second key of the
    # same action confirms it.
    _asked = ''
    # Whether a key that the form does not take counts as one during a `:w`.
    # A refused write clears `stays` and leaves this mark, because the user
    # goes on in the form.
    _sent_to_stay = False
    # Whether the last wait for a paint was for the rows below the help. A key
    # that came before it is lost, so the next keys can mean something else.
    _uncovers = False
    # Whether the last write asked for one more save.
    _asks_save = False
    # Whether the form lost a key since its last write began.
    loses_keys = False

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
        below: PageBelow,
        note: Callable[[Key], object],
        drop: Callable[[Key], object],
    ) -> None:
        super().__init__()
        self._page = page
        self._session = session
        self._below = below
        # The program keeps each key by this call.
        self._note = note
        # It then counts as a text a key that the form did not take.
        self._drop = drop
        self._rows = FormRows(page.fields, self._receive)
        self._keys = FormKeys()
        # The keys and the pastes that come during a `:w`.
        self._kept = KeptKeys[Key | Paste](key_name, apart=self._keys.wait)
        self._help = FormHelp(self._keys, self._rows, self._commands)
        # What a key asks for acts on the rows, so the help closes first.
        self._key_wait = KeyWait(self._keys, self._help.close)
        self._fields = FieldsPane(page, self._rows, self._help)
        # The keys and the pastes that came through a row. A key can come to
        # the form alone, also while a line or a field has the focus: the key
        # before it can give the focus.
        self._received: WeakSet[Key | Paste] = WeakSet()

    def compose(self) -> ComposeResult:
        """The widgets of the screen, from the top down."""
        yield self._fields
        yield KeyFooter()
        yield self._message_row
        yield self._command_line

    def on_mount(self) -> None:
        """Edit the first field at once, if the page asks for it."""
        if self._page.starts_in_edit:
            self._rows[0].edit()

    def watch_focused(self) -> None:
        """Tell the rows of each move of the focus: a click passes no key.

        While the terminal has no focus, no widget has it, and an edit goes on
        after that.
        """
        if self.focused is not None:
            self._rows.note_focus()
            self._kept.note_place(self.focused)
            if self._kept.is_cut:
                self._drop_kept()

    def on_input_changed(self) -> None:
        """Say how a field, or its list, differs from what the user typed.

        The question of a save goes with the first change, also if the user
        then types the old text again.
        """
        self._drop_question()
        self._fields.note_changes()

    def on_screen_resume(self) -> None:
        """Show the banner, which has no text at first."""
        self.show()

    def show(self) -> None:
        """Show what a write says, and never below the help."""
        self._help.close()
        self._fields.show_banner(short_banner_text(self._session.notices))

    def takes_click(self, key: Key, after: float) -> bool:
        """Whether the user saw the bottom row `after` seconds before a click.

        The help has a row of its own, and a click on an open command line only
        closes the line. A key that waits for a write can change what the row
        shows, so no click counts behind it.
        """
        return not self._kept.waits and (
            self._takes_all or self.is_fresh(key, after=after)
        )

    @property
    def _takes_all(self) -> bool:
        """Whether the command line or the help takes each key and paste."""
        return self.is_commanding or self._help.is_open

    def refuse_click(self) -> None:
        """Say that a click on the bottom row came too soon.

        The line hides a question, so the question goes too. The keys that wait
        for a write are lost: the click came behind them.
        """
        self._kept.cut()
        if self._kept.is_cut:
            self._drop_kept()
        self._take_back()
        if self._message_row.line == said(HEADINGS['save_after_text']):
            # The next save asks this again.
            self.note_stray(self._keys.last_time)
        self._say(said(HEADINGS['early_click']))

    def on_key(self, event: Key) -> None:
        """Give the focus back to a line: without it, a letter could quit.

        The key only does that, and takes the question back. After a focus
        report of the terminal, Textual gives the focus back itself, and the
        first key counts. A key that quits does the same as in a field, and
        the command line and the help take their keys. A key right after a
        command can stop it. A key of a write waits for its end. Every other
        key that comes to the form alone does nothing.
        """
        if event in self._received:
            return
        if self._takes_alone(event):
            self._rows[0].takes(event)
        else:
            event.stop()
            self._keep_stray(event)
            if self.focused is None and self.is_fresh(event):
                self._take_back()
                self.action_next_field()

    def on_paste(self, event: Paste) -> None:
        """Give an open command line, or the help, a paste that no line got.

        A paste of a line comes here too.
        """
        takes = self._takes_all or self._kept.is_open
        if takes and event not in self._received:
            self._rows[0].takes(event)

    def _takes_alone(self, key: Key) -> bool:
        """Whether the form takes a key that no line and no field got."""
        return (
            self._kept.is_open
            or self._help.is_open
            or is_quit(key)
            or self._takes_command(key)
        )

    def _takes_command(self, key: Key) -> bool:
        """Whether a key that came to the form alone belongs to a command."""
        opens = key.key in names('command') and not self._edits
        return self.is_commanding or opens or self._key_wait.is_command

    def _keep_stray(self, event: Key | Paste) -> None:
        """Keep an event that did nothing, if it is a text."""
        if is_text(event):
            self.note_stray(event.time)

    def note_stray(self, time: float) -> None:
        """Keep the time of a letter that did nothing, here or on the page below.

        A save soon after it asks for the key again. Only a form that can
        close a task needs this: a typed text can open that form.
        """
        if self._page.closes:
            self._keys.note_stray(time)

    def on_text_area_changed(self) -> None:
        """Say the same of a field with several lines."""
        self.on_input_changed()

    def _receive(self, row: FormRow, event: Key | Paste) -> bool:
        """Do what a key or a paste in `row` stands for.

        The answer says whether the row, or the program, goes on with a key.
        A key can still wait for the row after the form is gone.
        """
        self._received.add(event)
        self._end_wait(event)
        if self._keeps(event):
            return False
        return self._take(row, event)

    def _end_wait(self, event: Key | Paste) -> None:
        """Do what waits before a key that comes after the wait.

        `_settle` does so for a paste and for a key that quits: the key still
        quits if the form closes.
        """
        is_typed = isinstance(event, Key) and not is_quit(event)
        if is_typed and self._keys.ends_wait(event.time):
            self._key_wait.act()

    def _keeps(self, event: Key | Paste) -> bool:
        """Keep an event of a `:w`, to do it after the write.

        A key that quits goes to the program if no key waits before it: the
        program then ends after the write, and no later key acts.
        """
        if not self._kept.is_open:
            return False
        if is_quit(event) and not self._kept.waits:
            self._drop_kept()
            return False
        self._kept.add(event)
        if isinstance(event, Paste):
            self._kept.cut()
        if self._kept.is_cut:
            self._drop_kept()
        else:
            self._say(HEADINGS['keys_wait'])
        return True

    def _drop_kept(self) -> None:
        """Lose each key that still waits, and keep no more of them."""
        lost = self._kept.end()
        for event in lost:
            if isinstance(event, Key):
                self._note(event)
            self._lose(event)
        if lost:
            self._say_lost()

    def _say_lost(self) -> None:
        """Say that the last keys did nothing, and wait for a pause.

        The user can type on until the line shows, so the pause starts there.
        """
        self.loses_keys = True
        self._keys.note_missed(monotonic())
        self._say(said(HEADINGS['key_in_write']))

    def _take(self, row: FormRow, event: Key | Paste) -> bool:
        """Do what `_receive` says, once the form has the event."""
        if isinstance(event, Key):
            self._note(event)
        if not (self.is_active and self.is_fresh(event)):
            self._lose(event)
            if self._sent_to_stay or self._uncovers:
                self._keys.note_missed(event.time)
            if is_quit(event) and not self.is_active:
                # The key before it closed the form.
                self._quit()
            return False
        name = key_name(event)
        if self.is_commanding:
            if not is_quit(event) and name not in names('save'):
                self._type_command(event)
                return False
            self._drop_command()
        if self._help.is_open:
            self._take_in_help(row, event)
            return False
        copied = is_quit(event) and self._copy(name, row)
        quits = is_quit(event) and not copied
        leaves = name in names('leave') and not self._edits
        if not (quits or leaves):
            self._take_back()
        role = self._keys.role(
            name,
            event.time,
            edits=self._edits,
            lines=row.has_lines,
            once=quits and self._asked == 'quit',
        )
        self._settle(row, role)
        if self._key_wait.is_cut:
            self.note_stray(event.time)
        if self._session.writes:
            self._lose(event)
            if self._sent_to_stay:
                self._keys.note_missed(event.time)
            # A repeat of the key that saves is no other key.
            if role is not Role.DROP and not copied:
                self.loses_keys = True
            return quits
        # The key that waited can also close the form, or end the program.
        if not (self.is_active and self.is_fresh(event)):
            if quits:
                self._quit()
            return False
        if role is Role.DROP:
            # An empty row says nothing of the key, and neither does the line
            # of an undo.
            silent = name in names('save') and self._message_row.line in (
                '',
                self._rows.step_line,
            )
            if self._asked or leaves or silent:
                self._say(self._counted(wait_hint(shown_key(name))))
            return False
        if role in (Role.AGAIN, Role.BREAK) and name in names('save'):
            self._drop_question()
        if not quits and self._keys.follows_missed(event.time):
            self._keep_stray(event)
            lost = 'key_in_write' if self._sent_to_stay else 'key_too_soon'
            self._say(said(HEADINGS[lost]))
            return False
        if role is Role.AGAIN:
            self._end_line(row, event, role)
            self._say(said(HEADINGS['save_after_text']))
            return False
        if quits:
            self._broken = None
            self._quit_or_ask(name)
            return False
        if self._rows.is_left(row) and role is Role.START:
            # The key would edit another line than the one it came to.
            return False
        # The key that waited can start or end an edit, so this asks again.
        if not self._edits:
            goes_on = self._navigate(event, role)
        elif row.is_edited:
            goes_on = self._edit(row, event, role)
        else:
            # This event came to `row` before the edit of another row began.
            self._type_behind(event, role)
            return False
        return goes_on and not (copied or is_free_tab(name, _ACTIONS))

    def _type_behind(self, event: Key | Paste, role: Role) -> None:
        """Type a letter in the field that a key before it opened.

        The letter came to another line. No field that a click opened takes it.
        A paste, or a key that is no letter, does nothing here, so the field
        takes no letter behind it.
        """
        row = self._rows.edited
        if not (row and row.takes_letters):
            return
        if not (isinstance(event, Key) and event.is_printable):
            row.refuse_letters()
        elif self._edit(row, event, role):
            row.put(event.character or '')

    def _lose(self, event: Key | Paste) -> None:
        """Keep an event that the form did not take, also for the page below."""
        self._keep_stray(event)
        if isinstance(event, Key):
            self._drop(event)

    def _quit_or_ask(self, name: str) -> None:
        """Quit by the key `name`, or ask for it again after a change."""
        if self._gives_up('quit', _QUIT_AGAIN.format(key=shown_key(name))):
            self._quit()

    def _type_command(self, event: Key | Paste) -> None:
        """Give a key to the command line, and run the command that it ends.

        The action runs in this call, so the next key comes after it. A paste
        closes the line, and runs nothing.
        """
        name = key_name(event)
        runs = self._keys.note_command(name, event.time, types=is_text(event))
        if isinstance(event, Paste):
            self.close_command()
            self._keep_stray(event)
            self._say(said(HEADINGS['command_paste']))
            return
        last_text = self.typed
        # A command that the help does not take says so at its first Enter.
        action = self.take_command(
            event,
            runs=runs or command_row(self.typed) not in self._active_commands,
        )
        ends = name in names('end_line')
        # The key can close the line, and the letters then did nothing.
        if ends or last_text or self.typed:
            self.note_stray(event.time)
        if ends and not self.is_commanding:
            self._keys.end_command(name)
        if action:
            self._key_wait.run_command(getattr(self, f'action_{action}'))
        if ends and self.is_commanding:
            # The command asks for one more Enter.
            self._drop_question()

    @property
    def _active_commands(self) -> Mapping[str, str]:
        """The commands of the help while it shows, or those of the form."""
        return self._help.commands if self._help.is_open else self._commands

    @property
    def _active_hint(self) -> str:
        """The row of `HEADINGS` that names the same commands."""
        return 'help_commands' if self._help.is_open else self._commands_hint

    def _take_in_help(self, row: FormRow, event: Key | Paste) -> None:
        """Give a key or a paste to the help: none goes on to a row.

        A key that quits does what it does on a line, and copies first too.
        """
        name = key_name(event)
        self._keep_stray(event)
        closes = self._help.take(event)
        self._say('' if closes else self._help.line)
        if name in names('command'):
            self._keys.start_command(event.time)
            self.action_command()
        if is_quit(event) and not self._copy(name, row):
            self._quit_or_ask(name)
        # The question of a quit shows with the changed rows.
        if closes or self._asked:
            self._show_rows()

    def _show_rows(self) -> None:
        """Take the help away, and a selection that would mark the rows.

        The time to read them starts when they show, as in a new form.
        """
        self.clear_selection()
        self._help.close()
        self._wait_for_paint(asks=self._help.pauses)
        # A key before this paint is no key during a write.
        self._sent_to_stay, self._uncovers = False, True

    def get_widget_at(self, x: int, y: int) -> tuple[Widget, Region]:
        """The widget of a click: the help takes those on the rows below it.

        A click can come before the screen has painted the help.
        """
        widget, region = super().get_widget_at(x, y)
        covers = self._help.is_open and y < self.query_one(KeyFooter).region.y
        if covers and self._help not in widget.ancestors_with_self:
            return self._help, self._help.region
        return widget, region

    def get_focusable_widget_at(self, x: int, y: int) -> Widget | None:
        """Keep the row with the focus, and give the widget of a click."""
        self._rows.note_click()
        return super().get_focusable_widget_at(x, y)

    def _drop_command(self) -> None:
        """Close the command line for a key that saves or quits.

        The keys of the command did nothing then, so a save soon after them
        asks again.
        """
        self.close_command()
        self.note_stray(self._keys.last_time)

    @property
    def bottom_row(self) -> tuple[str, ...]:
        """The actions of a line, of a field in edit mode, or of the help."""
        if self._help.is_open:
            return BOTTOM_ROWS['form_help']
        return BOTTOM_ROWS['field'] if self._edits else super().bottom_row

    @property
    def _edits(self) -> bool:
        """Whether the focus is in a field, and not on the line of one."""
        return self._rows.edited is not None

    def _edit(self, row: FormRow, event: Key | Paste, role: Role) -> bool:
        """Do what a key or a paste does in the field of `row`.

        The answer says whether the field, or the program, goes on with a key.
        """
        name = key_name(event)
        self._ends = name not in names('save')
        self._end_line(row, event, role)
        self._say(self._edit_hint(name, role))
        # The bindings would run after the keys that wait for the row.
        if name in names('end_edit'):
            self.action_end_edit()
            return False
        if role is Role.SEND:
            self.action_send()
            return False
        if role is Role.END:
            self.action_end_after_wait()
            return False
        if isinstance(event, Paste):
            row.put(event.text)
        if role is Role.LINE:
            row.put('\n')
        return role not in (Role.BREAK, Role.LINE)

    def _edit_hint(self, name: str, role: Role) -> str:
        """What the form says of a key that it takes as a part of a paste."""
        if role is not Role.BREAK:
            return ''
        if name in names('save'):
            return self._page.save_again(said('{save}'))
        return said(HEADINGS['end_again'])

    def _navigate(self, event: Key | Paste, role: Role) -> bool:
        """Do what a key or a paste does on a line: it types no text.

        The answer says whether the program goes on with a key, such as one
        that scrolls the form.
        """
        key = self._line_key(event, role)
        # One of the actions opens the command line.
        self._keys.start_command(event.time)
        self._broken = None
        self._say(self._line_hint(key))
        # The key of the help can be a letter of a text too.
        if key.is_idle or 'help' in key.actions:
            self._keep_stray(event)
        for action in key.actions:
            getattr(self, f'action_{action}')()
        return not (key.is_used or key.is_text)

    def _line_key(self, event: Key | Paste, role: Role) -> LineKey:
        """A key or a paste on the line that has the focus."""
        return LineKey(
            key_name(event),
            role,
            is_text=is_text(event),
            is_paste=isinstance(event, Paste),
            has_choice=self._rows.has_choice,
        )

    def _line_hint(self, key: LineKey) -> str:
        """What the form says of a key or a paste that does nothing.

        A key that stops a command can do something too.
        """
        if self._key_wait.is_cut:
            return said(HEADINGS['command_cut'])
        if key.role is Role.BREAK and key.name in names('save'):
            return self._page.save_again(said('{save}'))
        if key.is_idle:
            refusal = said(HEADINGS[key.refusal])
            if key.role is Role.START or key.is_paste:
                return refusal
            return self._shown_line or refusal
        return ''

    @property
    def _shown_line(self) -> str:
        """The line of an undo, a redo or a cut command, while it shows.

        A letter that does nothing leaves it on the last row, so that the user
        can read it.
        """
        if self._message_row.line in (
            self._rows.step_line,
            said(HEADINGS['command_cut']),
        ):
            return self._message_row.line
        return ''

    def action_help(self) -> None:
        """Show the help over the rows, and take the question of a save back.

        A key that stops a command opens nothing: the last row says that the
        command did not run. A command can come while the help shows, and
        changes nothing then.
        """
        if not (self._help.is_open or self._key_wait.is_cut):
            self._drop_question()
            self._say(self._fields.open_help())

    def action_next_field(self) -> None:
        """Go to the next line, or from a field to the next field."""
        self._report(self._fields.next_field())

    def _report(self, hint: str) -> None:
        """Show what the pane says, or keep the last line if it says nothing."""
        if hint:
            self._say(hint)

    def action_previous_field(self) -> None:
        """Go to the line before, or from a field to the field before."""
        self._report(self._fields.previous_field())

    def action_first_line(self) -> None:
        """Go to the first line."""
        self._fields.first_line()

    def action_last_line(self) -> None:
        """Go to the last line."""
        self._fields.last_line()

    def action_next_choice(self) -> None:
        """Take the next choice, or stay at the last one."""
        self._rows.choose(1)
        self._drop_question()

    def action_previous_choice(self) -> None:
        """Take the choice before, or stay at the first one."""
        self._rows.choose(-1)
        self._drop_question()

    def action_edit_line(self) -> None:
        """Edit the line, unless the next key shows that this one was text."""
        self._key_wait.hold(partial(self._edit_from, self.focused))

    def _edit_from(self, line: Widget | None) -> None:
        """Edit `line`, unless a click moved the focus during the wait."""
        if self.focused is line:
            self._rows.edit()

    def action_end_after_wait(self) -> None:
        """End the edit, unless the next key shows that this one was text."""
        self._key_wait.hold(self.action_end_edit)

    def action_end_edit(self) -> None:
        """Go from a field to its line, and keep the text."""
        self.accept()
        self._report(self._fields.rest())

    def _copy(self, name: str, row: FormRow) -> bool:
        """Copy the selected text, if the key `name` does so before it quits.

        The binding would run after the keys that wait for the row. One of
        them can end the selection, and the key would then quit.
        """
        if self.active_bindings[name].binding.action == 'quit':
            return False
        text = row.selected_text or self.get_selected_text()
        if text is None:
            return False
        self.app.copy_to_clipboard(text)
        return True

    def _settle(self, row: FormRow, role: Role) -> None:
        """Do what the key before asked for, or end it as a line break.

        A key that does nothing leaves the timer to run.
        """
        if self._key_wait.settle(role):
            self._drop_question()
            self._broken = (row, row.selection) if self._ends else None

    def _end_line(self, row: FormRow, event: Key | Paste, role: Role) -> None:
        """Put a space for the last line break, if `event` is more text.

        A click can move the cursor away from the line break, and no space
        follows then. Every key but a tab drops the line break: the text after
        a tab of a paste still comes to the same row. In a field with several
        lines, a line break never waits.
        """
        here = (row, row.selection)
        if is_text(event) and self._broken == here and not row.has_lines:
            row.put(' ')
        if not (isinstance(event, Key) and event.key == 'tab'):
            is_break = role is Role.BREAK and self._ends
            self._broken = here if is_break else None

    def _say(self, hint: str) -> None:
        """Show `hint`, or none, in place of the last one."""
        self._message_row.say(hint)

    def action_leave(self) -> None:
        """Go back, or ask for a second key before a typed text goes."""
        if self._gives_up('leave', said(_AGAIN)):
            self.dismiss()

    def _gives_up(self, action: str, hint: str) -> bool:
        """Whether a typed text can go. If it cannot, show `hint`.

        It can go only while the hint of the same `action` stands.
        """
        if self._asked == action or not self._rows.is_changed:
            return True
        self._asked = action
        self.accept()
        self._say(hint)
        return False

    def dismiss(self, result: None = None) -> AwaitComplete:
        """Go back, and take a line along that asks for one more save.

        The save key does nothing on the page below.
        """
        if self._asks_save:
            self._session.drop_messages()
        return super().dismiss(result)

    def action_leave_unchanged(self) -> None:
        """Go back, but only without a change: the key asks no question."""
        self._go_unchanged(self.dismiss, 'form_not_saved')

    def action_quit_and_drop(self) -> None:
        """Quit without a question, unless a key follows at once."""
        self._key_wait.hold(self._quit)

    def action_save_and_leave(self) -> None:
        """Send the form as the save key does, or go back without a change.

        A form that btodo can write without a change, such as a close, is sent.
        """
        if not self._rows.is_changed and self._filled.lack:
            self._key_wait.hold(self.dismiss)
        else:
            self._send_by_command(stays=False)

    def action_save_and_stay(self) -> None:
        """Send the form as the save key does, and keep it open."""
        self._send_by_command(stays=True)

    def _send_by_command(self, *, stays: bool) -> None:
        """Send the form, or ask first.

        The command can belong to a text for another window.
        """
        if self._keys.saves(asks=self._filled.is_bare_scratch):
            self.action_send(stays=stays)
        else:
            # A key before this question shows is no key during a write.
            self._sent_to_stay = False
            self._ask_command(self._filled.save_question)
            self._wait_for_paint()

    def action_quit_unchanged(self) -> None:
        """Quit as the key does, but only without a change.

        A command is no answer to the question of that key.
        """
        self._go_unchanged(self._quit, 'quit_refused')

    def _quit(self) -> None:
        """End the program. The keys that still wait do nothing."""
        self._shown_at = inf
        self.app.call_next(self.app.action_quit)

    def _go_unchanged(self, go: Callable[[], object], refusal: str) -> None:
        """Do `go`, or show the row `refusal`: a change is not saved.

        The refusal of a command in the help shows with the changed rows.
        """
        if not self._rows.is_changed:
            go()
            return
        self._say(said(HEADINGS[refusal]))
        if self._help.is_open:
            self._show_rows()

    def action_undo(self) -> None:
        """Take the last edit of a line back."""
        self._report(self._fields.undo())

    def action_redo(self) -> None:
        """Repeat the edit that the last undo took back."""
        self._report(self._fields.redo())

    def _take_back(self) -> None:
        """Take the question back: the last key was no answer to it."""
        if self._asked:
            self._asked = ''
            self._say('')

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen."""
        self._fields.scroll_banner(lines)

    def action_send(self, *, stays: bool = False) -> None:
        """Send the form, unless the next key shows that this one was text."""
        self._key_wait.hold(partial(self._send, stays=stays))

    def _send(self, *, stays: bool) -> None:
        """Send the form, or say what it needs first."""
        if self._filled.lack is None:
            self._rows.mark(None)
            if self._session.begin(self._filled.change):
                self.stays = self._sent_to_stay = stays
                self.loses_keys = False
                if stays:
                    self._kept.start(self.focused)
                else:
                    self._kept.cut()
                # The form takes no text from here on.
                self.post_message(self.Sent(self, self._filled.write))
            else:
                # The top names the write that runs.
                self.show()
        else:
            self._refuse(self._filled.lack.field)
            self._say(self._filled.lack.hint)
            if self._filled.lack.field:
                # The user did not see this line before the next kept key.
                self._kept.cut()
            self._drop_question()

    def _drop_question(self) -> None:
        """Take the question of a save back, and its text off the form.

        The next save then asks again, because it answers no shown question.
        """
        before = self._page
        self._page = before.unasked()
        if self._page is not before:
            self._fields.show_banner('')

    @property
    def _filled(self) -> FormPage[Any]:
        """The page with the texts of the fields."""
        return self._page.filled(self._rows.texts)

    def _refuse(self, name: str | None) -> None:
        """Mark the field with this name, and leave the focus in no field."""
        self.accept()
        self._fields.refuse(name)

    def follow(self, outcome: Outcome) -> None:
        """Show the change of the next send, and mark the field of a refusal.

        The screen below follows the outcome too. A form can stay only if its
        task is still open.
        """
        self._asks_save = outcome.asks is not None
        typed = self._rows.texts
        self._page = self._filled.after(outcome)
        self.stays = self.stays and outcome.renewed is not None
        rewrites = self.stays and self._rows.rewrites(self._page.fields)
        # An undo can bring a text back over the one of another writer.
        forgets = self.stays and self._rows.renews_unchanged(self._page.fields)
        self._fields.show(self._page)
        self._below.follow(outcome)
        if self.stays:
            self._rows.show_written()
            self._say(HEADINGS['form_saved'])
        if not outcome.written:
            self._refuse(outcome.field)
        if outcome.asks or forgets:
            self._rows.forget()
        if outcome.asks or rewrites:
            self._wait_for_paint()
        changes = outcome.messages or self._rows.texts != typed
        self._follow_kept(acts=self.stays and not changes)

    def _follow_kept(self, *, acts: bool) -> None:
        """Do the keys that came during the write, or none of them.

        They act only on a form that shows what the user left there.
        """
        if self._kept.is_open and acts:
            self.call_next(self._replay)
        else:
            self._drop_kept()
        if self._sent_to_stay and self.loses_keys:
            # The line of the write took the place of this one.
            self._say_lost()

    async def _replay(self) -> None:
        """Do the keys that wait, each one as the form does a new key."""
        self._kept.note_place(self.focused)
        await self._kept.replay(self._act_kept)
        if self._kept.is_cut:
            self._drop_kept()

    async def _act_kept(self, event: Key | Paste) -> bool:
        """Do a kept key, and say whether it acted.

        It waits for the end of another write that a key before it started. It
        never acts on a form that is closed, or that the user did not see.
        """
        self._end_wait(event)
        if self._session.writes:
            self._say(HEADINGS['keys_wait'])
            return False
        is_shown = self.is_active and self.is_fresh(event)
        if self._kept.is_cut or not is_shown:
            self._kept.cut()
            return False
        row = self._rows.focused or self._rows[0]
        if self._take(row, event):
            await self._go_on(row, event)
        ends = key_name(event) in names('end_line')
        if self._asked or (ends and self.is_commanding):
            # The user did not see the question before the next key.
            self.close_command()
            self._take_back()
            self._kept.cut()
            self._say_lost()
        return True

    async def _go_on(self, row: FormRow, event: Key | Paste) -> None:
        """Do what the row or the program does with a key.

        Each key acts here at once, so no letter overtakes a key with a
        binding.
        """
        binding = self.active_bindings.get(key_name(event))
        if isinstance(event, Key) and event.is_printable:
            row.put(event.character or '')
        elif binding:
            await self.app.run_action(binding.binding.action, binding.node)

    def _wait_for_paint(self, *, asks: bool = True) -> None:
        """Take no key until the user sees what the next save does.

        With `asks`, a save then waits for the time to read a question.
        """
        self._shown_at, self._uncovers = inf, False
        self.call_after_refresh(self._ask_again if asks else self._take_keys)

    def _ask_again(self) -> None:
        """Take keys again, and a save only after a time to read."""
        self._take_keys()
        self._keys.ask(self._shown_at)
