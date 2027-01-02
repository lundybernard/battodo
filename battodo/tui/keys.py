"""What a key means by its time: in a form, in a command, and for a tick.

This module imports no Textual. Each time is in seconds.
"""

from dataclasses import dataclass
from enum import Enum, auto
from math import inf

from .key_table import names

# A key that the user holds comes again within this time. The first repeat is
# the late one: a common delay is 0.66 seconds. `FormKeys.ask` gives the user
# the same time to read.
REPEAT = 1.0
# A key confirms a question, and an Enter counts after the save of a form,
# only after this time without another key. A click on the save key of a form
# counts only this long after the form shows. A key that opens a form does not
# wait for it.
QUIET = 0.5
# A letter that did nothing can be a part of a text, so a save soon after it
# asks for the key again.
_STRAY = 2.0
# A terminal that does not mark a paste sends it as keys, and each of them
# comes within this time after the one before it.
_BURST = 0.05
# The actions that start the edit of a line.
_START = ('edit_line', 'edit_line_key')
# The actions that wait for the text of a paste.
_WAITING = ('save', 'end_line', *_START)
# The actions that no key of a text does on a line.
_STEPS = ('undo', 'redo')
# The name that Textual gives a line feed.
_LINE_FEED = 'ctrl+j'
# The actions that can come right before a tick: those that move the cursor,
# and the tick itself.
_BEFORE_TICK = ('down', 'up', 'first', 'last', 'tick')
# No tick comes within this time after any other key.
_TEXT_PAUSE = 2.0


class Role(Enum):
    """What the form does with a key."""

    # The field, or the program, takes the key.
    PASS = auto()
    # The same, and the key before was a line break of a paste.
    PASS_AFTER_BREAK = auto()
    # A key that saves sends the form, but for a BREAK or a PASS_AFTER_BREAK
    # within the wait.
    SEND = auto()
    # The key saves too soon after a stray letter: the form asks for it again.
    AGAIN = auto()
    # The key starts the edit of a line, under the same condition.
    START = auto()
    # The key ends the edit of a line, under the same condition.
    END = auto()
    # The key is a line break of a paste, or a key that waits, undoes or
    # redoes and can be a part of one.
    BREAK = auto()
    # A repeat of a held key does nothing, and so does a key that would send
    # the form too soon after `ask`.
    DROP = auto()
    # The key starts a line in a field with several lines.
    LINE = auto()


class FormKeys:
    """The keys that a form or a command line gets, in the order of time."""

    _last_name = ''
    _last_time = -inf
    # Whether the last key was a repeat. The first repeat of a held key comes
    # late, and the later ones can come as fast as the keys of a paste.
    _repeats = False
    # Whether the last key started an edit, or repeats the key that did. An
    # Enter that the user holds would start lines in a description.
    _starts = False
    # Whether the last key closed the help, or repeats the key that did. The
    # user can still hold it, and a line has a use for it too.
    _closes = False
    # No key sends the form before this time.
    _send_from = -inf
    # Whether the next Enter can run a command: one of its letters came apart
    # from the key before it, or the user read that one more Enter runs it.
    _is_typed = False
    # Whether an Enter came for the command as it stands. If the line is still
    # open, it asks for one more.
    _is_asked = False
    # When the last letter that did nothing came, until a save asks again.
    _stray_time = -inf
    # When the last key came that the form did not take.
    _missed_time = -inf
    # Whether such a letter came soon before the key that opened the command
    # line: the letters of a command that saves do not count.
    _follows_stray = False
    # When the last Enter came for which the open line asked once more before
    # a save.
    _held_back = -inf

    @property
    def wait(self) -> float:
        """How long a key that waits does so for the text of a paste."""
        return _BURST

    def ends_wait(self, time: float) -> bool:
        """Whether a key comes after the wait that began with the last key.

        The timer of the wait can be late. The time of a key does not depend
        on it.

        Parameters
        ----------
        time : float
            The time of the key press.
        """
        return time - self._last_time >= _BURST

    def note_stray(self, time: float) -> None:
        """Keep a letter that did nothing: the next save can ask again.

        Parameters
        ----------
        time : float
            The time of the letter.
        """
        self._stray_time = time

    def role(
        self,
        name: str,
        time: float,
        *,
        edits: bool = True,
        lines: bool = False,
        once: bool = False,
    ) -> Role:
        """What the next key does.

        No user presses a key within the wait, so each one belongs to a paste.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        edits : bool
            Whether the focus is in a field, and not on the line of one.
        lines : bool
            Whether the field of the key holds several lines.
        once : bool
            Whether a repeat of this key does nothing, as for each key that
            waits or goes back.
        """
        last_name, pause = self._last_name, time - self._last_time
        self._last_name, self._last_time = name, time
        again = name == last_name and pause < REPEAT
        self._starts = self._starts and again
        self._closes = self._closes and again
        asked = _asked(name, edits=edits, lines=lines)
        if asked is Role.LINE:
            return Role.DROP if self._starts else Role.LINE
        waits = asked is not Role.PASS
        leaves = not edits and name in names('leave')
        steps = not edits and name in names(*_STEPS)
        repeats = again and (once or waits or leaves or self._closes)
        holds, self._repeats = repeats and self._repeats, repeats
        if holds:
            return Role.DROP
        if name == _LINE_FEED or ((waits or steps) and pause < _BURST):
            # The Enter that ends the edit can follow at once: it is no
            # repeat of a line break.
            self._last_name = _LINE_FEED
            return Role.BREAK
        if repeats or (asked is Role.SEND and self.is_too_soon):
            return Role.DROP
        if asked is Role.SEND and time - self._stray_time < _STRAY:
            # The next save can follow at once: it is no repeat of this one.
            self._last_name, self._stray_time = '', -inf
            return Role.AGAIN
        if waits:
            self._starts = asked is Role.START
            return asked
        breaks = last_name in (*names(*_WAITING), _LINE_FEED)
        after_break = breaks and pause < _BURST
        return Role.PASS_AFTER_BREAK if after_break else Role.PASS

    def note_missed(self, time: float) -> None:
        """Keep the time of a key that came while the form took none.

        Parameters
        ----------
        time : float
            The time of the key press.
        """
        self._missed_time = max(self._missed_time, time)

    def follows_missed(self, time: float) -> bool:
        """Whether a key goes on with keys that the form did not take.

        Without the first keys, the next ones can mean something else, so
        such a key counts as missed too.

        Parameters
        ----------
        time : float
            The time of the key press.
        """
        follows = time - self._missed_time < QUIET
        if follows:
            # The key can be older than the line that asks for the pause.
            self.note_missed(time)
        return follows

    def start_command(self, time: float) -> None:
        """Forget the last command: its next key comes after this time.

        Parameters
        ----------
        time : float
            The time of the key that opens the command line.
        """
        self._last_time = time
        self._is_typed = self._is_asked = False
        self._follows_stray = time - self._stray_time < _STRAY
        self._held_back = -inf

    def note_command(self, name: str, time: float, *, types: bool) -> bool:
        """Keep a key of a command, and say whether it can run the command.

        Only a command with a guard needs the answer. The first Enter does not
        count if it can be a part of a paste. The line then asks for one more,
        so a later Enter counts after a pause. A key that changes the command
        starts the guard again.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        types : bool
            Whether the key adds a character to the command.
        """
        is_apart = time - self._last_time >= _BURST
        role = self.role(name, time)
        if name not in names('end_line'):
            if self._is_asked and (types or name == 'backspace'):
                # The key starts a new command, as the `:` that opens the line.
                self._is_typed = self._is_asked = False
            else:
                self._is_typed = self._is_typed or (types and is_apart)
            # The key takes the question off the line: a save asks again.
            self._held_back = -inf
            return False
        runs = role is Role.END and self._is_typed
        # An Enter that runs nothing is a line break, so the next one is no
        # repeat of it.
        self._last_name = _LINE_FEED
        self._is_typed = self._is_asked = True
        if time - self._held_back < REPEAT:
            # The Enter can come from a key that the user holds.
            self._held_back = time
            return False
        return runs

    def saves(self, *, asks: bool) -> bool:
        """Whether a command that saves does so at its last key.

        If not, the line of the command asks for one more Enter.

        Parameters
        ----------
        asks : bool
            Whether the form asks once before each save by a command.
        """
        asks = (asks or self._follows_stray) and not self._has_asked
        if asks or self.is_too_soon:
            self._held_back = self._last_time
            return False
        self._stray_time = -inf
        return True

    @property
    def _has_asked(self) -> bool:
        """Whether the open line shows the question before a save."""
        return self._held_back > -inf

    @property
    def is_too_soon(self) -> bool:
        """Whether the last key came in the pause after a question."""
        return self._last_time < self._send_from

    def end_command(self, name: str) -> None:
        """Keep the key that closed the command line.

        A repeat of a held key then does nothing on the line of a form.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        """
        self._last_name = name

    def note_help(self, name: str, time: float, *, closes: bool) -> bool:
        """Keep a key of the help of a form, and say whether it closes the help.

        A key that closes does nothing as a repeat of the last key, and nothing
        where it can be a part of a paste. The key alone then counts at once.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        closes : bool
            Whether the help closes by this key.
        """
        pause = time - self._last_time
        again = name == self._last_name and pause < REPEAT
        in_paste = closes and pause < _BURST and not again
        self._last_name, self._last_time = '' if in_paste else name, time
        self._closes = closes and not (again or in_paste)
        return self._closes

    @property
    def last_time(self) -> float:
        """The time of the last key."""
        return self._last_time

    def ask(self, time: float) -> None:
        """Give the user the time to read what another save does.

        Parameters
        ----------
        time : float
            The time at which the form shows it.
        """
        self._send_from = time + REPEAT


def _asked(name: str, *, edits: bool, lines: bool) -> Role:
    """What a key asks for, without the keys around it."""
    if edits and lines and name in ('enter', _LINE_FEED):
        return Role.LINE
    if name in names('save'):
        return Role.SEND
    if edits and name in names('end_line'):
        return Role.END
    if not edits and name in names(*_START):
        return Role.START
    return Role.PASS


class Press(Enum):
    """What the page of a task does with a key."""

    # The page takes the key.
    PASS = auto()
    # The key that ticks can be a part of a text: the user must press it again.
    WAIT = auto()
    # A repeat of a held key that ticks does nothing.
    DROP = auto()


class TickKeys:
    """The guard of a tick (ADR 0044): every key of the program passes here.

    A key ticks after a key that moves the cursor, after another tick, or after
    an Enter on another page. No Enter opens the page of a task. No other key
    can come within the 2 seconds before it, and no key at all within the time
    of a paste.
    """

    # When the last key that can be a part of a text came.
    _text_time = -inf
    # The key before the last one.
    _before: '_Noted'

    def __init__(self) -> None:
        self._last = _Noted()

    def note(
        self, name: str, time: float, page: object, *, typed: bool
    ) -> None:
        """Keep a key as the last one.

        Parameters
        ----------
        name : str
            The name that Textual gives the key.
        time : float
            The time of the key press.
        page : object
            The screen that gets the key. An Enter opened a page if the next
            key goes to another screen.
        typed : bool
            Whether the key comes from the keyboard. A click on the footer
            sends a key too.
        """
        self._before = self._last
        self._last = _Noted(name, time, page, typed)
        if not (self._opens or self._before.name in names(*_BEFORE_TICK)):
            self._text_time = self._before.time

    def note_text(self, time: float) -> None:
        """Keep what is a text for sure, such as a marked paste.

        Parameters
        ----------
        time : float
            The time of the text.
        """
        self._last = _Noted(time=time)

    @property
    def _opens(self) -> bool:
        """Whether the key before the last one is an Enter that opened."""
        return self._before.name == 'enter' and self._turns

    @property
    def _turns(self) -> bool:
        """Whether the last two keys go to two screens."""
        return self._before.page is not self._last.page

    @property
    def press(self) -> Press:
        """What the page does with the last key."""
        if self._last.name not in names('tick'):
            return Press.PASS
        if not self._last.typed:
            return Press.WAIT
        if self._repeats:
            return Press.DROP
        return Press.PASS if self._follows and self._pauses else Press.WAIT

    @property
    def _repeats(self) -> bool:
        """Whether the last key comes from a key that the user holds."""
        return self._before.name == self._last.name and self._gap < REPEAT

    @property
    def _gap(self) -> float:
        """The time between the last two keys."""
        return self._last.time - self._before.time

    @property
    def _follows(self) -> bool:
        """Whether the key before allows a tick."""
        moves = self._before.name in names(*_BEFORE_TICK)
        return self._opens or (moves and not self._turns)

    @property
    def follows_text(self) -> bool:
        """Whether the last key comes within 2 seconds after a text."""
        return self._last.time - self._text_time < _TEXT_PAUSE

    @property
    def _pauses(self) -> bool:
        """Whether the last key can be no part of a paste, and of no text."""
        return self._gap >= _BURST and not self.follows_text


@dataclass(frozen=True)
class _Noted:
    """One key that `TickKeys` keeps, by the parameters of `note`.

    The defaults stand for no key, and an empty name for a text.
    """

    name: str = ''
    time: float = -inf
    page: object = None
    typed: bool = True
