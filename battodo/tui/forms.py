"""The form of the terminal UI: a widget module, as `screens.py` is."""

from collections.abc import Callable, Mapping
from functools import partial
from math import inf
from typing import Any, ClassVar
from weakref import WeakSet

from textual.app import ComposeResult
from textual.await_complete import AwaitComplete
from textual.binding import BindingType
from textual.content import Content
from textual.events import Key, Paste
from textual.geometry import Region
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Static

from .command_line import CommandScreen
from .form_box import FIELDS, FormScroll
from .form_event import is_free_tab, is_quit, is_text, key_name
from .form_field import FormRow, LineLabel
from .form_help import FormHelp
from .form_page import FormPage
from .form_rows import FormRows
from .fresh_screen import bound, wait_hint
from .held_key import HeldKey
from .help_page import FormHelpPage
from .key_table import BOTTOM_ROWS, command_row, names, said, shown_key
from .keys import FormKeys, Role
from .labels import HEADINGS
from .models import short_banner_text
from .outcome import Outcome
from .page_screen import (
    Banner,
    BlockText,
    KeyFooter,
    PageScreen,
    key_text,
)
from .session import Session
from .task_page import Block

# The role of a key shows that the key before it was a part of a paste.
_TEXT_ROLES = (Role.PASS_AFTER_BREAK, Role.BREAK, Role.LINE)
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
_REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class FormScreen(CommandScreen):
    """The form of `page`, for a change to what the screen `below` shows.

    The focus on a line is navigation mode, and the focus in its field is edit
    mode.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        bound(row, action) for row, action in _ACTIONS.items()
    ]
    _commands: ClassVar[Mapping[str, str]] = {
        'go_up': 'go_up',
        'drop': 'drop',
        'save_and_stay': 'save_and_stay',
        'save_and_leave': 'save_and_leave',
        'quit_all': 'quit_unchanged',
        'quit_and_drop': 'quit_and_drop',
        'show_help': 'help',
    }
    _commands_hint = 'form_commands'
    kind = 'form'
    # The key that waits for the text of a paste.
    _held: HeldKey | None = None
    # The same, for the last Enter that ran a command.
    _held_command: HeldKey | None = None
    # Whether the last key came too soon after that Enter, so nothing ran.
    _is_cut = False
    # Whether the last key can be a line break: a key of `save` is none.
    _ends = False
    # The place where a line break of a paste waits for the text after it.
    _broken: 'tuple[FormRow, object] | None' = None
    # What the last key asked for, `leave` or `quit`: only a second key of the
    # same action confirms it.
    _asked = ''
    # Whether the help opened in the pause after a question.
    _pauses = False
    # What the form said of the last undo or redo.
    _step_line = ''
    # Whether a key that the form does not take counts as one during a `:w`.
    # A refused write clears `stays` and leaves this mark, because the user
    # goes on in the form.
    _sent_to_stay = False
    # Whether the last wait for a paint was for the rows below the help. A key
    # that came before it is lost, so the next keys can mean something else.
    _uncovers = False
    # Whether the last write asked for one more save.
    _asks_save = False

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
        self._rows = FormRows(page.fields, self._receive)
        self._replaced = Static(Content(page.replaced), id='replaced')
        self._replaced.display = False
        self._reduced = Static(Content(_REDUCED), id='reduced')
        self._reduced.display = False
        self._keys = FormKeys()
        self._help = FormHelp(self._keys, self._commands)
        # The keys and the pastes that came through a row. A key can come to
        # the form alone, also while a line or a field has the focus: the key
        # before it can give the focus.
        self._received: WeakSet[Key | Paste] = WeakSet()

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
        yield self._help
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

    def on_input_changed(self) -> None:
        """Say how a field, or its list, differs from what the user typed.

        The question of a save goes with the first change, also if the user
        then types the old text again.
        """
        self._drop_question()
        self._replaced.display = self._rows.is_replaced
        self._reduced.display = self._rows.is_reduced

    def on_screen_resume(self) -> None:
        """Show the banner, which has no text at first."""
        self.show()

    def show(self) -> None:
        """Show what a write says, and never below the help."""
        self._help.close()
        self._banner.show(short_banner_text(self._session.notices))

    def takes_click(self, key: Key, after: float) -> bool:
        """Whether the user saw the bottom row `after` seconds before a click.

        The help has a row of its own, and a click on an open command line only
        closes the line.
        """
        return self._takes_all or self.is_fresh(key, after=after)

    @property
    def _takes_all(self) -> bool:
        """Whether the command line or the help takes each key and paste."""
        return self.is_commanding or self._help.is_open

    def refuse_click(self) -> None:
        """Say that a click on the bottom row came too soon.

        The line hides a question, so the question goes too.
        """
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
        command can stop it. Every other key that comes to the form alone does
        nothing.
        """
        if event in self._received:
            return
        if self._help.is_open or is_quit(event) or self._takes_command(event):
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
        if self._takes_all and event not in self._received:
            self._rows[0].takes(event)

    def _takes_command(self, key: Key) -> bool:
        """Whether a key that came to the form alone belongs to a command."""
        opens = key.key in names('command') and not self._edits
        return self.is_commanding or opens or self._holds_command

    @property
    def _holds_command(self) -> bool:
        """Whether the key that waits ended a command."""
        return self._held is not None and self._held is self._held_command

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
        if isinstance(event, Key):
            self._note(event)
        if not (self.is_active and self.is_fresh(event)):
            self._keep_stray(event)
            if self._sent_to_stay or self._uncovers:
                self._keys.note_missed(event.time)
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
        if self._is_cut:
            self.note_stray(event.time)
        if self._session.writes:
            self._keep_stray(event)
            if self._sent_to_stay:
                self._keys.note_missed(event.time)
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
                self._step_line,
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
        # The key that waited can start or end an edit, so this asks again.
        if not self._edits:
            goes_on = self._navigate(event, role)
        elif row.is_edited:
            goes_on = self._edit(row, event, role)
        else:
            # This event came to `row` before the edit of another row began.
            return False
        return goes_on and not (copied or is_free_tab(name, _ACTIONS))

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
        # The last command can be cut, and this one still runs.
        self._is_cut = False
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
            getattr(self, f'action_{action}')()
            self._held_command = self._held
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
        self._say('' if closes else self._help_line)
        if name in names('command'):
            self._keys.start_command(event.time)
            self.action_command()
        if is_quit(event) and not self._copy(name, row):
            self._quit_or_ask(name)
        # The question of a quit shows with the changed rows.
        if closes or self._asked:
            self._show_rows()

    @property
    def _help_line(self) -> str:
        """What the message row says while the help shows."""
        if self._rows.is_changed:
            return said(HEADINGS['form_covered'])
        return said(HEADINGS['form_covered_unchanged'])

    def _show_rows(self) -> None:
        """Take the help away, and a selection that would mark the rows.

        The time to read them starts when they show, as in a new form.
        """
        self.clear_selection()
        self._help.close()
        self._wait_for_paint(asks=self._pauses)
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
        name = key_name(event)
        # One of the moves opens the command line.
        self._keys.start_command(event.time)
        self._broken = None
        self._say(self._line_hint(event, role))
        # The key of the help can be a letter of a text too.
        if self._is_idle(event, role) or name in names('help'):
            self._keep_stray(event)
        if role is Role.SEND:
            self.action_send()
        elif role is Role.START:
            self.action_edit_line()
        for action, move in self._moves.items():
            if role is not Role.BREAK and name in names(action):
                move()
        return not (self._is_used(name, role) or is_text(event))

    def _line_hint(self, event: Key | Paste, role: Role) -> str:
        """What the form says of a key or a paste that does nothing.

        A key that stops a command can do something too.
        """
        if self._is_cut:
            return said(HEADINGS['command_cut'])
        if role is Role.BREAK and key_name(event) in names('save'):
            return self._page.save_again(said('{save}'))
        if self._is_idle(event, role):
            refusal = said(HEADINGS[self._refusal(event)])
            if role is Role.START or isinstance(event, Paste):
                return refusal
            return self._shown_line or refusal
        return ''

    def _is_idle(self, event: Key | Paste, role: Role) -> bool:
        """Whether a key or a paste that a line should take does nothing."""
        types = is_text(event) and not self._is_used(key_name(event), role)
        starts = role is Role.START and self._rows.has_choice
        return types or starts or role is Role.BREAK

    @property
    def _shown_line(self) -> str:
        """The line of an undo, a redo or a cut command, while it shows.

        A letter that does nothing leaves it on the last row, so that the user
        can read it.
        """
        if self._message_row.line in (
            self._step_line,
            said(HEADINGS['command_cut']),
        ):
            return self._message_row.line
        return ''

    def _refusal(self, event: Key | Paste) -> str:
        """The row of `HEADINGS` for a key or a paste that edits no field."""
        if self._rows.has_choice:
            return 'choose'
        return 'paste_refused' if isinstance(event, Paste) else 'edit_first'

    def _is_used(self, name: str, role: Role) -> bool:
        """Whether a key does something on a line, or waits to do so."""
        waits = role in (Role.SEND, Role.START, Role.BREAK)
        return waits or name in names(*self._moves)

    @property
    def _moves(self) -> dict[str, Callable[[], object]]:
        """What the keys of a row do on a line, but for a key that waits."""
        return {
            'down': self.action_next_field,
            'up': self.action_previous_field,
            'next_field': self.action_next_field,
            'previous_field': self.action_previous_field,
            'first': self.action_first_line,
            'last': self.action_last_line,
            'leave': self.action_leave,
            'leave_unchanged': self.action_leave_unchanged,
            'undo': self.action_undo,
            'redo': self.action_redo,
            'command': self.action_command,
            'help': self.action_help,
            **self._choice_moves,
        }

    @property
    def _choice_moves(self) -> dict[str, Callable[[], object]]:
        """What the keys of a row do on a line with a choice alone."""
        if not self._rows.has_choice:
            return {}
        return {
            'next_choice': self.action_next_choice,
            'previous_choice': self.action_previous_choice,
        }

    def action_help(self) -> None:
        """Show the help over the rows, and take the question of a save back.

        A key that stops a command opens nothing: the last row says that the
        command did not run. The help lists the keys of the line with the
        focus, so without a focus the first line gets it. A command can come
        while the help shows, and changes nothing then.
        """
        if not (self._help.is_open or self._is_cut):
            if self.focused is None:
                self.action_first_line()
            self._drop_question()
            self._pauses = self._keys.is_too_soon
            self._help.open(self._help_blocks)
            self._say(self._help_line)

    @property
    def _help_blocks(self) -> tuple[Block, ...]:
        """The keys of the line, those of a field, and the commands."""
        return (*self._help_page.blocks, self.command_help)

    @property
    def _help_page(self) -> FormHelpPage:
        """The help of the line with the focus, and of the fields."""
        return FormHelpPage(
            self._line_bindings,
            self._rows.field_bindings,
            partial(key_text, self.app),
        )

    @property
    def _line_bindings(self) -> list[str | None]:
        """The id of each binding that is active on the line."""
        return [each.binding.id for each in self.active_bindings.values()]

    def action_next_field(self) -> None:
        """Go to the next line, or from a field to the next field."""
        self._leave_field(lambda: self.focus_next(self._kind))

    def action_previous_field(self) -> None:
        """Go to the line before, or from a field to the field before."""
        self._leave_field(lambda: self.focus_previous(self._kind))

    def _leave_field(self, move: Callable[[], object]) -> None:
        """Do `move`, and name the changed field that loses the focus by it."""
        left = self._rows.edited
        move()
        if left and not left.is_edited and left.is_changed:
            self._say(self._not_saved(left))

    def _not_saved(self, row: FormRow) -> str:
        """What the form says of a changed field that a key leaves."""
        return HEADINGS['field_not_saved'].format(
            label=row.field.label, save=said('{save}')
        )

    @property
    def _kind(self) -> str | type[LineLabel]:
        """The widgets that a move goes to: a move changes no mode."""
        return FIELDS if self._edits else LineLabel

    def action_first_line(self) -> None:
        """Go to the first line."""
        self._rows[0].rest()

    def action_last_line(self) -> None:
        """Go to the last line."""
        self._rows[-1].rest()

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
        self._hold(self._rows.edit)

    def action_end_after_wait(self) -> None:
        """End the edit, unless the next key shows that this one was text."""
        self._hold(self.action_end_edit)

    def action_end_edit(self) -> None:
        """Go from a field to its line, and keep the text."""
        self._leave_field(self._rest)

    def _rest(self) -> None:
        """Put the focus on the line of the field that has it."""
        self.accept()
        self._rows.rest()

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
        self._is_cut = self._holds_command and role in _TEXT_ROLES
        if self._held and role in _TEXT_ROLES:
            self._held.drop()
            self._held = None
            self._drop_question()
            self._broken = (row, row.selection) if self._ends else None
        elif role is not Role.DROP:
            self._act()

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

    def action_go_up(self) -> None:
        """Do the same for a command, which names the one that drops.

        While the help shows, the command takes only the help away.
        """
        if self._help.is_open:
            self._say('')
            self._show_rows()
        else:
            self._go_unchanged(self.dismiss, 'go_up_refused')

    def action_drop(self) -> None:
        """Go back without a question, unless a key follows at once."""
        self._hold(self.dismiss)

    def action_quit_and_drop(self) -> None:
        """Quit without a question, unless a key follows at once."""
        self._hold(self._quit)

    def action_save_and_leave(self) -> None:
        """Send the form as the save key does, or go back without a change.

        A form that btodo can write without a change, such as a close, is sent.
        """
        if not self._rows.is_changed and self._filled.lack:
            self._hold(self.dismiss)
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
        self._step(self._rows.undo, 'undone', 'no_undo')

    def action_redo(self) -> None:
        """Repeat the edit that the last undo took back."""
        self._step(self._rows.redo, 'redone', 'no_redo')

    def _step(
        self, change: Callable[[], FormRow | None], done: str, none: str
    ) -> None:
        """Do `change`, and name the field that it changed, or say `none`.

        A key that the user typed in a field can come after the terminal lost
        the focus. No widget has the focus then, and the key does nothing.
        """
        if self.focused is None:
            return
        row = change()
        self._step_line = (
            HEADINGS[none] if row is None else self._step_hint(row, done)
        )
        self._say(self._step_line)

    def _step_hint(self, row: FormRow, done: str) -> str:
        """What the form says of a text that came back."""
        return HEADINGS[done].format(
            label=row.field.label,
            undo=said('{undo}'),
            redo=said('{redo}'),
        )

    def _take_back(self) -> None:
        """Take the question back: the last key was no answer to it."""
        if self._asked:
            self._asked = ''
            self._say('')

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen."""
        self._banner.scroll_relative(y=lines)

    def action_send(self, *, stays: bool = False) -> None:
        """Send the form, unless the next key shows that this one was text."""
        self._hold(partial(self._send, stays=stays))

    def _hold(self, action: Callable[[], object]) -> None:
        """Do `action` after the wait for the text of a paste."""
        self._held = HeldKey.start(self._keys.wait, action, self._act)

    def _act(self) -> None:
        """Do what waits, if anything does, and only once."""
        if self._held:
            self._help.close()
            held, self._held = self._held, None
            held.act()

    def _send(self, *, stays: bool) -> None:
        """Send the form, or say what it needs first."""
        if self._filled.lack is None:
            self._rows.mark(None)
            if self._session.begin(self._filled.change):
                self.stays = self._sent_to_stay = stays
                # The form takes no text from here on.
                self.post_message(self.Sent(self, self._filled.write))
            else:
                # The top names the write that runs.
                self.show()
        else:
            self._refuse(self._filled.lack.field)
            self._say(self._filled.lack.hint)
            self._drop_question()

    def _drop_question(self) -> None:
        """Take the question of a save back, and its text off the form.

        The next save then asks again, because it answers no shown question.
        """
        before = self._page
        self._page = before.unasked()
        if self._page is not before:
            self._banner.show('')

    @property
    def _filled(self) -> FormPage[Any]:
        """The page with the texts of the fields."""
        return self._page.filled(self._rows.texts)

    def _refuse(self, name: str | None) -> None:
        """Mark the field with this name, and leave the focus in no field."""
        self._rows.mark(name)
        self._rest()
        if self.focused is None:
            # The terminal would give the focus back to the field.
            self.action_first_line()

    def follow(self, outcome: Outcome) -> None:
        """Show the change of the next send, and mark the field of a refusal.

        The screen below follows the outcome too. A form can stay only if its
        task is still open.
        """
        self._asks_save = outcome.asks is not None
        self._page = self._filled.after(outcome)
        self._target.show(self._page.target)
        self.stays = self.stays and outcome.renewed is not None
        rewrites = self.stays and self._rows.rewrites(self._page.fields)
        # An undo can bring a text back over the one of another writer.
        forgets = self.stays and self._rows.renews_unchanged(self._page.fields)
        self._rows.show(self._page.fields)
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
