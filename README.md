# BatTodo

Personal todo-list CLI (BAT ecosystem test-bed)

## Installation

Development environment (pixi manages the interpreter and tools):

```bash
pixi install
```

Or install the package on its own:

```bash
pip install -e .
```

Either way the CLI is available as `btodo`, or `btd` for short:

```bash
btodo --help
```

### Terminal UI

`btodo-tui` shows the lists in a terminal UI. It adds, changes and closes
tasks. Start it from a clone, in the environment that holds
[Textual](https://textual.textualize.io/):

```bash
pixi run --locked --environment tui btodo-tui
```

`btodo-tui --help` says where the lists come from, and does not start the UI.

It has four screens. The home screen shows what `btodo view` shows. From
there, the title of a list or its count of more tasks opens the list in full.
On a task, `enter` opens the form that updates it, and `l`, `→` or a click opens
its page: its fields, its description, its subtasks, and its notes. The history
of a task or of a subtask shows what each event changed, and the name and the
front end that the record gives. On each of the four, `?` shows every
key of that page. The line of keys at the bottom names only the keys that you
use most. A click on an entry presses its first key.

The last row of each page is the message row, below the line of the keys. It
holds one line about the last key, such as a wait or a hint, and it is empty
without one. A line that is wider than the screen ends in an ellipsis. A
refusal, a warning, and each message that can need more than one row stand at
the top of the page. A paste that the terminal marks changes nothing on a page,
and the message row says so.

At the first start, the home screen names the next step. If the directory is
no source, the top of the screen names `btodo init`. If the source has no list,
the screen shows `btodo list <list> create`, because the UI makes no list.
Press `ctrl+l` after either command. If no task is open, the screen names the
key that shows every list and the key that adds a task. A key that needs a list
or a task under the cursor says so where there is none.

| Key | Action |
| --- | --- |
| `j` or `↓` | move down |
| `k` or `↑` | move up |
| `g` or `home` | go to the first line |
| `G` or `end` | go to the last line |
| `pagedown` | move down by a page |
| `pageup` | move up by a page |
| `enter` | open the form that updates the task or subtask, or open the list |
| `l` or `→` | open the list or the task |
| `h` or `←` or `escape` or `q` | go back |
| `q` | on the home screen: say how to quit |
| `a` | on the home screen: show every list, a parked one too, or not |
| `space` | open the form of the task or subtask, or reopen a ticked subtask |
| `d` | on a task: open the form that closes it, as Complete |
| `x` | on a task: open the form that closes it, as scratched |
| `D` | on a task: open the form that closes the subtask under the cursor |
| `o` | open the form of a new task, or on a task that of a new subtask |
| `e` | on a task: open the form that changes it |
| `E` | on a task: open the form that changes the subtask under the cursor |
| `n` | on a task: open the form that adds a note to it |
| `N` | on a task: open the form of a note on the subtask under the cursor |
| `K` | on a task: open its history, the newest event first |
| `I` | on a task: open the history of the subtask under the cursor |
| `ctrl+↓` | scroll a long message at the top down |
| `ctrl+↑` | scroll a long message at the top up |
| `ctrl+l` | read the source again |
| `:` | type a command, then press enter to run it |
| `?` | show the keys of the page, or go back from them |
| `ctrl+q` or `ctrl+c` | quit. While text is selected, ctrl+c copies it |
| `y` | in a question: confirm it |
| `n` or `escape` or `q` | in a question: go back |

The key `q` goes up one page, as `h` does, and never ends the program. On the
home screen, it shows a line that names `ctrl+q` and `:q`. Both end the program.

Some terminals send the plain arrow for `ctrl+↓` and `ctrl+↑`. There the key
moves the cursor, and the message does not scroll.

On a task, the description of a subtask, open or ticked, stands in full below
its line. The cursor never stands on a description. If one is longer than the
screen, `pagedown` and `pageup` scroll through it.

On a task, the cursor stands on a line of its subtasks, at the start on the
first open one. Where no line is left to move to, the same keys scroll the
text: `j` on the last subtask goes on to the notes, and `k` on the first one
goes up to the fields. A second `G` goes to the end of the notes, and a second
`g` to the title. While the cursor stands above the screen, `k` scrolls up by
one line, so you can read the notes upward. While the cursor stands below the
screen, `j` scrolls down by one line. A click puts the cursor on a subtask. The
keys `d`, `x`, `e`, `n` and `K` act on the task of the page, not on the subtask
under the cursor. An `enter` opens the form of the subtask under the cursor, or
of the task of the page if it has no subtask. After a new read, the cursor
stands on the same subtask, or on the nearest one that is left.

On an open subtask, `enter` opens the form that updates it, with the state
`Open`. A `space` or a `D` opens the same form with the state `Complete`. The
form has the lines of the form of a task, and it names the subtask and the task
above it. To complete the subtask and change nothing else, press `space` and
then `ctrl+s`. The form then closes, the page stays, and the top names what was
done to the subtask. No key opens a scratched subtask again. A subtask that is
ticked or has no id opens no form by `enter` or `D`, and the top of the screen
says why. The rules of the form of a task, below, hold for this form too.

The form does not complete a subtask that has open subtasks of its own, so tick
those first. A scratch removes them too, and the form shows how many there are.

If a save would also complete the task of the page, the first `ctrl+s` writes
nothing. The top of the form names that task and each subtask between the two,
open or ticked, because the save records each of them. It counts the subtasks
that are removed, and says so if the task opens again. The next `ctrl+s`
completes them all, one second or more later. It writes nothing and asks again
if you changed a line after the question, if a save was refused or failed, or if
another program changed what the save would complete or remove. If another
program adds an open subtask, so that yours is not the last one, the save
completes yours alone and does not ask. A scratch completes no other task, so it
asks nothing.

To tick a subtask by one `space`, change `at_once=False` to `at_once=True` in
the row `'tick'` of `TABLE` in `battodo/tui/key_table.py`. A `D` still opens the
form. The rules of a tick below, up to the form of a task, are the rules of this
quick tick. The wait before a `space` counts also holds for a `space` on a
ticked subtask, for each value of `at_once`.

The quick tick completes the subtask under the cursor, and the page stays
open. A subtask that repeats is then open again, with its next due date. If the
tick would also complete the task of the page, the UI asks first. A `space`
ticks right after a key that moves the cursor or after another `space`, and only
if you pressed no other key in the last two seconds. The key that opened the
page counts as such a key, and so does a `space` on the line of a task. If a
`space` does not tick, the UI asks you to press it a second time, after one
second without a key. If you pressed any other key in the last two seconds, it
asks for two seconds without a key. So text that you type or paste by accident
ticks almost nothing. The line that asks takes one row, and a narrow screen cuts
its end. A `space` that you hold ticks one subtask, and a click never ticks. A
`space` during a write ticks nothing, so press it again after the write.

A `space` on a ticked subtask asks whether to open it again, with each ticked
task above it. A `y` opens it, and any other key writes nothing. A `space`
does not tick a subtask that has open subtasks. It neither ticks nor opens one
without an id. The top of the screen says why. If the screen does not show the
whole line under the cursor, `space` scrolls to it. A line that is taller than
the screen takes no tick until you make the window larger. If a new read moved
the cursor to another subtask, the first `space` only tells you so.

The question before the last tick also names the parent task. It counts the
subtasks that are removed, if the task repeats or if an open subtask stands
below a ticked one. If the subtask has another parent at the time of your `y`,
if a task between the two changed, or if the title, the repeat or a count of the
parent is not what the question showed, the UI writes nothing. It then asks
again, and the first line says that the task changed. If the subtask is not the
last open one any more, your `y` ticks it alone.

The question shows the list, the id, the full title, the due date and the
count of open subtasks of the subtask, and the name that the record gets: see
[The writer of a record](#the-writer-of-a-record). `y` ticks the subtask, and
`n`, `escape` or `q` goes back. The question takes no key pressed before
it showed. A `y` confirms after half a second without a key, or after a full
second if the last key was a `y` too. If yours comes sooner, the question asks
you to wait one second without a key, and then to press `y` again.

An `enter` on a task opens the form that updates it, with the state `Open`. A
`d` opens the same form with the state `Complete`, and an `x` with `scratched`.
The three keys work on the line of a task on the home screen and in a list. On
the page of a task, `d` and `x` do the same. A `space` does the
same as a `d` on such a line, and on the page of a task without a subtask. To
complete a task and change nothing else, press `d` and then `ctrl+s`. Until
that save, an `escape` or a `q` keeps the form open, and the message row says
that the close is not saved, and names the keys. An `escape` after that hint of
`escape` goes back without the close, and the page says that the close is not
saved. If another line is changed too, the form gives the hints of any other
changed form, and the page says nothing. If the state is `Open` and you changed
no other line, the first `escape` or `q` goes back. If an error hides whether a
save is done, each of these hints, and each hint of a quit, says that the result
is not known. Look at the task then, at the history of a subtask for its note,
or at the list for a new task, before you save again.

On the line of the state, `→` or `l` and `←` or `h` choose, and `enter` does
not. A close counts for the day in the field of the date. A note and details go
into the record of the close. If you typed a letter that did nothing in the two
seconds before `ctrl+s`, the form asks you to press `ctrl+s` again, because the
letter can be a part of a text for another window. A `q` that keeps the form
open is such a letter.

The first state, `Open`, closes nothing. It saves a new due date, a new
repeat, a note or details, as one record. The record counts for the day in the
field of the date, so you can save a change days after it happened. A note alone
is recorded as a note, and any other change as an update. An update that holds
only a new due date or a new repeat shows on the history page of the task under
its day, and the command `history` does not list it. A day alone is no change,
and the form does not save it. The form refuses a new due date or repeat
together with a close, because these are two records. Save the change first, and
then close the task.

If another program changed the task after the form showed it, `ctrl+s` writes
nothing. The top of the screen names each changed value that the form shows,
the old one and the new one. The next `ctrl+s` counts one second or more after
that message.

A close needs the id of the task, because two tasks can have the same title.
For a task without an id, the UI shows the command that gives it one. Before a
tick, the UI reads the subtask again. It refuses the tick if the title, the
list, the due date, the day of entry or the count of open subtasks changed.
The write can then wait up to five seconds for another `btodo`, and the UI
does not compare the task again after that wait. The UI does not see another
close of a repeating task if its dates and its count of open subtasks stay the
same, and it does not see one open subtask in place of another.

After a close, a line at the top of the screen names the action and the title of
the task. It names the day of the close if that is not the day of the save, and
says so if the day lies ahead. The page of the closed task closes. After a close
from a line, the home screen or the list stays, with the cursor on the next
line. The page of a repeating task stays, and the top shows the new due date and
the old one. On the home screen and in a list, the cursor stays on such a task.
For a task that stays open, the top names the changed fields, and says that a
note or details are added. It names the day as it does for a close. The screens
stay in use while the UI writes, and a quit waits for the end of the write. If
the write has a warning, an error, or the next date of a repeating task for you,
the UI shows it and stays open. A write that never returns leaves no key that
ends the program.

The form of a new task shows the list that gets the task, and the name that the
record gets. On the home screen, this is the list under the cursor. An `o`
opens the form at once, whatever key came before it, and so does each other key
that opens a form. The form has a field for the title, the due date, the
priority, the tags, the effort, the repeat and the description. Only the title
is needed. You can reach every field on a screen of 20 columns or more.

Every form has two modes. On a line, the label of a field has the focus, and no
key types a text. There, `↓` or `j` goes to the next line, `↑` or `k` to the
line before, `g` or `home` to the first line, and `G` or `end` to the last one.
In a field, you edit its text. The form of a new task, of a new subtask and of
a note opens in its first field, and the form of an edit opens on its first
line. On a line, `enter`, `e` or `i` starts the edit, and so does a click in
the field. If you type a letter that has no action there, or paste a text, the
form names `enter`. `ctrl+s` saves from a line and from a field. An `enter`
never saves a form. If a key takes you out of a field with a change that is not
saved, the last row of the screen names the field and `ctrl+s`.

On a line, `?` or the command `:h` shows the help of the form over its rows:
the keys of the line, those of a field, and the commands. `escape`, `q` or `?`
takes it away, and the keys that move or page scroll it. A `:` opens the
command line there too. `:q` quits as on a line: after a change, the help closes
and the form stays. `:h` leaves the help open. No other command does anything
there, and the message row says so. Every other key, a paste and a click on the
rows do nothing meanwhile.
The message row names the way back, and says so if a change waits. `ctrl+c` and
`ctrl+q` work as on a line. After the help, the form is as before, but a save
asks its question again. A key that comes before the rows show again does
nothing. A key right after such a key does nothing too, until a short pause,
and the message row says so. In a field, `?` is a character of your text: press
`escape` first, then `?`.

On a line, `u` or `ctrl+z` undoes the last edit of the form, and `ctrl+r` or
`ctrl+y` redoes the edit that you undid. One step is all that you change in a
field before you leave it. The cursor goes to the line of the field, and the
last row of the screen names it. A new change of a text ends the redo. An undo
changes only the open form, never the list or the journal. If a save writes
nothing because the task changed in the meantime, the form drops all steps, so
no undo brings back a text that another writer replaced. After another refusal,
the steps stay.

| Key in the form | Action |
| --- | --- |
| `↓`, `↑` | in a field of one line: go to the next field, or the one before |
| `enter` | on a line: edit its field |
| `e` or `i` | on a line: edit its field too |
| `→` or `l` | on a line with a choice: take the next one |
| `←` or `h` | on a line with a choice: take the one before |
| `enter` | in a field of one line: end the edit, and keep the text |
| `escape` | in each field: end the edit, and keep the text |
| `tab` | go to the next line or field |
| `shift+tab` | go to the line or the field before |
| `ctrl+s` | save, from any line or field |
| `escape` | on a line: go back. After a change, press it again after a second |
| `q` | on a line: go back, if nothing is changed |
| `u` or `ctrl+z` | on a line: undo the last edit of a field |
| `ctrl+r` or `ctrl+y` | on a line: redo the edit that you undid |
| `ctrl+↓` | scroll a long message at the top down |
| `ctrl+↑` | scroll a long message at the top up |
| `ctrl+c` or `ctrl+q` | quit. While text is selected, `ctrl+c` copies it |

Every letter is text in a field, so `q` goes back only from a line. If a change
is not saved, `q` keeps the form open, and the last row of the screen names
`ctrl+s` and `escape`. The form takes no key that you pressed before it showed.
In a field, a paste that the terminal marks goes into this field alone and
never adds the task. In a field of one line, each line break inside it becomes
a space. The next rules hold for a field of one line. A terminal without
bracketed paste sends a paste as single keys. There, an `enter` within 0.05
seconds of another key is a line break of the paste. A carriage return that
arrives alone counts as `enter`, and a line feed never does. If your own
`enter` comes that soon after a letter, the edit goes on, and the form asks
you to press `enter` again. The same time holds for `ctrl+s`, on every line
and in every field. A `ctrl+s` that you hold saves once. A click on the line of
the keys does nothing in the first half second of a form, and in the first half
second after its help. The last row of the screen then says to wait. A question
in the message row goes, so its key asks again. A question that shows above the
form stays in view.

If you changed a field, the first `ctrl+c` or `ctrl+q` does not quit. The form
that updates a task asks too while `Complete` or `scratched` shows. The form
says that a change is not saved, and a second press quits without it. After a
save with an unknown result, these hints say so instead, and do not name
`ctrl+s`. A key that you hold counts as one press, so wait a second before you
press the same key again. After this hint, a `ctrl+c` or a `ctrl+q` quits, and
an `escape` on a line shows the hint of `escape`. After the hint of `escape`,
only an `escape` goes back, and a `ctrl+c` or a `ctrl+q` shows the hint of a
quit. A change from one hint to the other keeps your text. Any other key takes
the hint away, and the form asks again.

While the UI writes, the form stays open and takes no text. Then the cursor
stands on the new task, if the screen shows it, and the line at the top holds
its id. After a refusal, the form stays open with your text, and a `!` marks
the field. If an error leaves open whether the task is in the list, the UI
says so and does not add the task again by itself.

On a task, `o` opens the same form for a new subtask. The form names the task
and its list, and it has no priority, because a subtask takes none. The new
subtask becomes the last one directly below the task of the page, wherever the
cursor stands. A task without an id opens no form, and the UI shows the command
that gives it one. After the write, the page stays open with the cursor on the
new subtask. The first `space` of a quick tick there ticks nothing, and the
page asks you for a second one. When you send the form, the UI reads the task
again. If the task is not open any more, the UI writes nothing. If its title or
its list changed before this read, the UI writes nothing either: the form shows
the new ones, and a `ctrl+s` a second or more later adds the subtask there. If
they change between this read and the write, the task still gets the subtask, by
its id, and the message names the task as the UI read it.

An `o` that you type by accident opens this form, also inside a text, and its
title takes the rest of the line. The `enter` of the line only ends the edit,
so the line adds no subtask. The list screens do the same with a new task. To
drop the text, leave the form: see `escape` in the table above.

On a task, `e` opens a form with the title, the due date, the priority, the
tags, the effort, the repeat and the description of the task of the page. The
write takes only the fields that you change, and each other field stays as it
is. An empty due date, tags, effort, repeat or description field clears it,
and so does the word `None`, as on the command line. A new repeat leaves the
due date as it is, until the next completion. The form takes no title and no
priority away. A save without a change writes nothing. After the write, the
page stays open, and the line at the top names each field that you changed,
with its new text. Of a description, it shows the first line. A task without
an id opens no form.

In a form, the description is a box of several lines. The cursor starts at the
end of the text. While you edit the box, `↑` and `↓` move between its lines,
`enter` starts a line, `escape` ends the edit, and `ctrl+s` saves. A paste
keeps its line breaks. A list keeps no blank line and no indent of a
description: if you type one, the form says so, and the save leaves it out. If
you write or change a description, each tab in it becomes spaces, up to the
next column that is a multiple of four, counted in characters. After a wide
character, the box can show another number of spaces. A stored description can
hold a character that the box shows as a line break, such as a form feed. In
the form of `e` or `E`, a change of the description makes a line break of it,
and a note of the form says so before. A line that the list would read as
something else, such as `- [ ] a step`, is refused. In the box, `ctrl+z` and
`ctrl+y` undo and redo a part of what you typed. On a line, an undo takes a
whole edit of the box back.

An `E` opens the same form for the subtask under the cursor, without the
priority, because a subtask takes none. The write changes that subtask alone,
by its id, and the cursor then stands on it. A ticked subtask, a subtask
without an id and a task without a subtask open no form, and the screen says
why. If a new read moved the cursor to another subtask, the first `E` only
tells you so.

Text that you type into the wrong window can open this form. The form opens on
a line, so the text changes nothing there, unless an `e`, an `i` or an `enter`
in it starts an edit. The field then takes the text that follows. No typed line
saves the form.

When you send this form, the UI reads the task again. If the title, the list,
the due date, the priority, the tags, the effort, the repeat or the description
changed, the UI writes nothing. The fields that you did not change then show
the new values, your own texts stay, and a save a second or more later writes
them. The message names each field that you both changed, with the value that
your text would replace. It puts a `/` between the lines of a description. Of a
value over 28 characters, each `/` and its two spaces included, it shows only
the start and the end. This comparison runs before the write takes the lock of
the source, and the write can wait some seconds for the lock. The UI does not
see a change by another writer in that time, and your text replaces it if both
changed the same field. The journal keeps it.

On a task, `n` opens a form for a new note. The form names the task and its
list, and it has one field of one line, because a note holds no line break. A
note without a text is not saved. The save writes the note to the journal and
changes no field of the task, as [`note` on the command line](#notes-on-a-task)
does. The page of the task and its history then show the note. A saved note
stays, because no command takes a note back. A task without an id opens no
form. If the task is closed, or if its title or its list changed, the UI does
what it does for a new subtask, and your text stays in the form. A line that
you type by accident can open this form too, and it adds no note.

An `N` opens the same form for the subtask under the cursor. After the save,
the cursor stands on that subtask. The page shows no note of a subtask: its
history does. A ticked subtask, a subtask without an id and a task without a
subtask open no form, and the screen says why. If a new read moved the cursor
to another subtask, the first `N` only tells you so.

An `I` opens the history of the subtask under the cursor, open or ticked, with
its notes and its changes. The history of the task does not show them. `h` or
`escape` goes back to the same subtask. A subtask without an id and a task
without a subtask open no history, and the screen says why. If a new read moved
the cursor to another subtask, the first `I` only tells you so.

A field shows one `�` for each character that a screen cannot show, and the
form tells you so. The stored text keeps the character itself. The form
refuses a new or changed text that holds a control character, but it takes the
tabs and the line breaks of a description. In a paste, a character that ends a
line, such as a form feed, becomes a line break in a description. In another
field it becomes a space, or nothing at the end of the paste. A copy or a cut
takes the `�`, but from a description it takes the character itself.

A character that would show nothing, or that would change how the terminal
shows the text, appears as `�`. A joined emoji appears as its parts in a row.
A joiner inside a word of an Arabic or Indic script is left out, and a
non-joiner there stays. Textual measures some spacing marks as zero cells. A
line in such a script can be cut at the right edge, and on a list its due
date can move or leave the screen.

A crash report of Textual prints local variables, and these can hold the text
of a task. Read a report before you share it.

The lock file holds the versions of Textual and its dependencies that a
security review covers, so the lock is the supported start. An install of
the extra `tui` through pip or uv takes versions of the other packages that
the review does not cover. The installs above do not include Textual, and
`btodo` does not need it. There, `btodo-tui` prints one line that gives the
command above, and exits 1.

#### The command line

A `:` on a page, or on a line of a form, opens the command line over the
message row. In a field of a form, a `:` is a character of your text. Type a
command and press `enter`:

| Command | What it does |
| --- | --- |
| `:w` | save a change, and stay in the form |
| `:x` or `:wq` | save a change, and go back. At home, say how to quit |
| `:q` or `:qa` | quit |
| `:q!` or `:qa!` | quit, and drop a change |
| `:e` or `:edit` | on a page: read the source again |
| `:h` or `:help` | show the keys of the page |

`:q` quits on every page and in every form. If something in the form is
changed, `:q` leaves the form open, and the message row names the command that
drops the change: `:q!`, which asks nothing. In the form that updates a task,
the state `Complete` or `scratched` is such a change from the start. No command
drops a change and goes back: a second `escape` does. `:h` shows the help of
the form, and does not change the form.

`:x` and `:wq` do what `ctrl+s` does in the form, with the same refusals and
the same questions. A form without a change goes back, and btodo writes
nothing. In the form that updates a task, `:x` closes the task if `Complete`
or `scratched` shows, also if you changed no line. If `Open` shows and you
changed no other line, `:x` goes back, and btodo writes nothing. A page has
nothing to save or to drop, so there `:x` and `:wq` do what the key `q` does,
and `:q!` does what `:q` does. `:w` does nothing on a page, and says so.

`:w` saves in the same way, and the form of an edit then stays open. The top of
the screen names each saved field with its new text, and the message row says
that the change is saved. From then on, the form compares with the saved texts:
`:q` quits and `escape` goes back without a question, and a second `:w` without
a new change writes nothing and says so. A `u` after `:w` still takes the last
edit back. The form is then changed again, and the next save writes that text.
The undo steps stay, unless another writer changed a field of the task
meanwhile. If a field shows another text after the `:w` than you typed, such as
a date with its hyphens or a description without its blank lines, `ctrl+s`
counts after 1 second, and a command that saves asks for a second `enter` until
then.

You can type on while the write of `:w` runs. The form keeps the keys, and does
them in their order after the write. A `ctrl+q` behind other keys waits its turn
too. The keys do nothing:

- if btodo refuses the write, or has a message for you;
- if a field then shows another text;
- if a key closes the form or its help, or makes it ask;
- after a click on another line, in another field or on the bottom row, a paste,
  or if the terminal is not in front at the end of the write;
- if keys come too fast, too many keys come, or a key waits too long.

The message row then says so. Wait a moment, and type the last keys again. If
the form is closed, the top of the page says so: open the form again first.

Some forms close after `:w`, as after `:x`. The write of a new task, a new
subtask or a new note makes it, so a second save would make it again. The form
that updates a task closes too, also where the task stays open. If btodo cannot
read the task again after the write, the form closes and the top says why. The
keys that you typed meanwhile then do nothing, on the form or on the page. The
top says so, unless you only held the key that saved. For a moment after the
last of these keys, with the line or without it, a page ticks nothing and opens
no form that changes a task.

While the line is open, it takes every key but `ctrl+q` and `ctrl+c`, so no
letter acts on the page, and none changes a line of the form. An `escape`
closes the line and runs nothing, and so does a `backspace` where no letter is
left, an `enter` without a command, a click, or a paste that the terminal
marks. The next click acts again. In a form, `ctrl+s` closes the line too, and
saves the form.

A command needs its exact name. For another text, the message row says
`Unknown command ':foo'. Press : to see the commands.` A question has no
command line.

A `:q` waits for the end of a write, as `ctrl+q` does. A command that quits,
saves or drops does not run if its `enter` comes within 0.05 seconds of another
key, or if all its letters come that fast, because a paste can look so. The
command then stays, and the line asks you to press `enter` again. A command that
you change after the question is a new command: the question goes, and the new
command can ask again. In a form, a key within 0.05 seconds after the `enter` of
`:w`, `:x`, `:wq`, `:q!` or `:qa!` stops the command. The message row says so,
unless that key goes back, quits, or opens the line again. If a write closes the
page while you type a command, the text goes on in the page below, and the line
asks for a second `enter` there too. If the end of a write opens a question, the
question closes the line.

In the form that updates a task, a save within 2 seconds after the `enter` of a
command asks for the save key once more, unless that command sent the form. So
does a `ctrl+s` within 2 seconds after the last key of a command that is still
open, because that save drops the command. The letters of a command that you
close by an `escape`, a click or a `backspace` count too, so a save within 2
seconds asks once more. An `escape` right after the `:` costs nothing.

In the same form, `:w`, `:x` and `:wq` ask for a second `enter` in two cases: a
letter that did nothing came within 2 seconds before the `:`, or the state is
`scratched` and you changed nothing else. The line then names the task and the
state. The second `enter` counts after 1 second.

To change the name of a command, or to give it a second one, change its line in
`COMMANDS` in `battodo/tui/key_table.py`.

#### Change the display

This table names the place of each kind of change in `battodo/tui/`:

| Change | Place |
| --- | --- |
| a key, or the word beside it | its line in `TABLE` in `key_table.py` |
| what the line of keys shows, and its order | `BOTTOM_ROWS` in `key_table.py` |
| the name of a command | its line in `COMMANDS` in `key_table.py` |
| the label of a field | its line in `LABELS` in `labels.py` |
| the heading `Description` or `Subtasks` | the same line in `LABELS` |
| another heading of a task or of a form | `HEADINGS` in `labels.py` |
| a question, or the heading of a history | `HEADINGS` in `labels.py` |
| the next step on an empty home screen | `HEADINGS` in `labels.py` |
| the text for a key without a line | `HEADINGS` in `labels.py` |
| the headline of an event in a history | `HEADLINES` in `labels.py` |
| the width of the labels | `LABEL_WIDTH` in `labels.py` |
| a colour, a border or another size | the rule in `tui.tcss` |
| bold or dim text inside a widget | `TONES` in `page_screen.py` |
| a column of a list | its line in `COLUMNS` in `models.py` |
| the space between two columns | `GAP` in `models.py` |
| the colour of one cell of a list | `tone=` in `COLUMNS`, a name in `TONES` |
| the order of the parts of a page | `compose` in `pane_screen.py` |
| the order inside a page of lines | `LineTable.widgets` in `line_pane.py` |
| the order inside the page of a task | `compose` in `task_pane.py` |
| the order inside a form | `compose` in `fields_pane.py` |
| the order of a label and its field | `FormRow.compose` in `form_field.py` |
| the order inside a question | `compose` in `question_screen.py` |
| the order inside the history of a task | `compose` in `history_pane.py` |
| the place of the line of keys | a `Footer` rule with `dock` in `tui.tcss` |
| the style of the message row | the `MessageRow` rule in `tui.tcss` |
| the description below a subtask | `SubtaskRow.show` in `task_text.py` |
| a block or a field of a task | `task_page.py` |
| a field of a form | `form_page.py` |
| the lines of a form, or the states of a task | `form_table.py` |
| another text of the history of a task | `history_page.py` |
| a heading or the columns of the help | `help_page.py` |
| the message row in the help of a form | `HEADINGS` in `labels.py` |
| the keys that close or scroll the help of a form | `form_help.py` |
| the commands in the help of a form | `FORM_HELP_COMMANDS` in `key_table.py` |
| the rows that lead the help of a form | `_FIRST` in `help_page.py` |

A line of `TABLE` starts with the keys of an action. To complete a task with
`c`, change `('d',)` to `('c',)` in the line `done`. To save with a second key,
change `('ctrl+s',)` to `('ctrl+s', 'f2')` in the line `save`. The line of
keys, the help, the hints and the waits before a change then follow. The help
shows every key, and the words of the line that say what the action does. The
line of keys and the hints name the first key. With `shown=2`, as in the lines
`open` and `back`, the line of keys names the first two. Only the hint after an
answer that comes too soon names the key that you pressed. A character that is
no letter needs the name that Textual gives it, such as `question_mark`. Some
keys always work, such as `pagedown`. To page down with `ctrl+f` too, write
`('ctrl+f',)` in place of `()` in the line `page_down`.

The help lists the commands of the page below its keys, and the help of a form
those of the form, then those that act in the help itself. Each line comes from
`COMMANDS` in `key_table.py`: the names of a command, and the words that say
what it does. To type `:quit` for `:q` too, change `('q', 'qa')` to
`('q', 'qa', 'quit')` in the row `quit_all`. The command line and the help then
follow. Commands that do the same on a page share one line, with the words of
the first one in `COMMANDS`. A command that does nothing there has no line.
After a change of the words, `test_help` in `tests/tui/look_test.py` and
`test_commands` in `tests/tui/help_test.py` need the new ones. After a change of
a name or of the words, change the table of commands above too: no test reads
it. After a change of `FORM_HELP_COMMANDS`, change the row `help_commands` of
`HEADINGS` too: it is the hint behind an empty `:` in that help. `test_content`
in `tests/tui/form_help_test.py` and the tests in
`tests/tui/form_help_command_test.py` name the commands of the list.

`BOTTOM_ROWS` has one row for each screen, and a form has three: `form` for a
line, `field` for the edit of a field, and `form_help` for its help. A row holds
names of lines of `TABLE`, from left to right, and no key, so a new key shows
without a change of the row. To see `k Up` on the home screen, add `'up'` to the
row `home`. A row has room for 80 columns, so another entry can have to go. To
move `? Help` to the right, move `'help'` to the end of each row. An action that
has no key at the moment shows nothing. `_PAIRS` names each entry with the key
of a second action, as `e/E Edit`.

After a change of a row, put the new entries in `tests/tui/bottom_row_test.py`
and the new page in `tests/tui/look_test.py`: no other test holds them.
`tests/tui/shipped_keys_test.py` fails if a row names an action that its screen
does not have.

After a change of a key, `tests/integration/key_readme_test.py` fails and
prints the new row for the table of keys above. No test reads the prose, so
look there for the old key. `tests/tui/shipped_keys_test.py` fails if two
actions of a page have the same key, if Textual does not know the name of a
key, if the line of keys is wider than 80 columns, if `left` does not go back,
or if `right` does not open the line under the cursor. It also names the keys of
the history, the new read and the long message, so a change of one of these
needs the new key there.

The `tone` of a column reads a name in `TONES` from the row of a task, or `''`
for a plain cell. An overdue date has the tone `late`. To colour a priority
of 0, add the first line to `TONES`, and replace the line `P` of `COLUMNS`
with the others:

```python
'zero': 'auto on $warning-muted',
Column(
    'P',
    4,
    lambda row: f'{row.priority:.1f}',
    right=True,
    tone=lambda row: '' if row.priority else 'zero',
),
```

Give a colour its own background, as here: the cell then stays readable on the
line of the cursor.

A new line of `COLUMNS` adds a column to the header and to each task. This
one shows the tags in 12 cells:

```python
Column('TAGS', 12, lambda row: ', '.join(row.task.tags)),
```

`tests/tui/look_test.py` holds a page of each kind of screen as painted text.
A change of the text or of its place fails there. Compare the two pages in
the message, and put the new page in the file. After a change of a line of
`LABELS`, `HEADINGS` or `HEADLINES`, only `battodo/tui/tests/labels_test.py`
fails: put the new text there. Keep `{count}` in a line whose name ends with
`_many`. Of the forms, `look_test.py` holds only that of a new task. A change
of a column also fails the tests that hold a row of a list.

No test holds a colour, so look at the page. `tests/tui/theme_test.py` holds
only that you can read a refusal, a hint and an overdue date in each theme of
Textual. It fails if one of them has too little contrast. The terminal picks
the colours of an ANSI theme, so the test fails there if a text has the colour
of its background, or if a refusal is not the reverse of the page.
`TEXTUAL_THEME` names the theme, as in `TEXTUAL_THEME=textual-light btodo-tui`.
The default is `textual-dark`, and a wrong name gives the default without a
message.

`pixi run tui` runs the tests of the terminal UI.

## Usage

By default, each change records the name of your account in the journal,
permanently. To record another name, set `BATTODO_ACTOR` first: see
[The writer of a record](#the-writer-of-a-record).

```bash
btodo init              # start a new source in the configured directory
btodo list chores create  # make a list; the first one too
btodo view              # open items for the currently active categories
btodo view --top 10     # ten items a category, rather than the default five
btodo view --all        # every open item, and every category, active or not
btodo view --format json  # the same view as JSON, for agents
btodo list chores add 'Renew the parking permit' --due 2026-10-01
btodo task permit show  # one task: its fields, description and subtasks
btodo task permit add 'Find the old sticker'  # a subtask
btodo task permit add 'Check the mail' --repeat 7d  # it repeats
btodo task permit update -p 2 --due 2026-10-15  # new field values
btodo task permit update --description 'Bring the old permit.'
btodo task permit update --list errands  # move it, its subtasks with it
btodo task permit update --repeat 90d  # set or change its repeat
btodo task permit update --repeat None  # and clear it again
btodo task permit note 'Called the office'  # a note; the task does not change
btodo task permit done  # complete the task and log it to completed.md
btodo task permit done --date 2026-10-01  # log it under the day it finished
btodo task permit done --scratch --note 'Moved'  # log it as SCRATCHED
btodo task 3usdig update --due 2026-11-01  # reopen a closed task by its id
btodo task permit history  # closes, reopens and attributes, newest first
btodo completed month   # the DONE records since the first of the month
btodo backfill          # one-time migration: stamp [ADDED:today] where missing
btodo skill             # the agent manual, as this install holds it
```

A command on one task or one list names it first: `btodo task <selector>
<command>`, `btodo list <list> add`
([ADR 0032](docs/decisions/0032-commands-by-task-and-list.md)). The order
of the words matters: `btodo task update done` closes the task that
matches `update`. The flat commands, such as `btodo show permit`, exit 2
and write nothing.
[SKILL.md](battodo/SKILL.md#old-command-lines) lists each one beside its
new form.

`None` is the clear token of `update`: `--loe None`, `--due None`,
`--repeat None` and `--tags None` remove that field, and
`--description None` the description
([ADR 0028](docs/decisions/0028-update-repeat.md)). `-p` has
no clear form. A new repeat leaves the due date alone and applies from
the next completion. An option that names what the task already holds
changes nothing, and the journal records only what changed. An update of
an open task with nothing left to change and no attribute exits 1; a
reopen still opens the task.

A subtask can repeat as well. Its `done` moves its due date on and
leaves it open, so its parent stays open too. `done` on the parent
exits 1 and names the repeating subtask until its repeat is cleared
([ADR 0029](docs/decisions/0029-subtask-repeat.md)).

`--help` after a command lists its options: `btodo view --help`,
`btodo task permit update --help`.
[SKILL.md](battodo/SKILL.md) states the rules and the refusals of each command
for an agent.

A write takes no text with a control character, such as a tab. The one
exception is the line feed between the lines of a description. Where a source
already holds a control character, a text output prints `�` in its place, by
the same filter as `btodo-tui`
([ADR 0047](docs/decisions/0047-control-characters-stop-at-the-door.md)). A
message that quotes a text shows an escape instead. The list files and
`completed.md` keep each stored character exactly, so a program that prints
these files shows it raw.

Items are ordered by a rank computed from the file and the clock —
priority as a multiplier, scaled by how near its due date is and by how
long the item has waited. Nothing is written to keep that current; see
[ADR 0005](docs/decisions/0000-project-bootstrap/0005-computed-rank.md)
and [ADR 0026](docs/decisions/0026-due-date-factor.md).

A task with subtasks ranks by the earliest date in its block: its own
`DUE`, or that of an open subtask at any depth. `view` shows that date,
and marks the date of a subtask with `(+)`, as in `OVERDUE (+)`. The file
keeps the `DUE` of the task as written.

A view shows every open item. A recurring task shows from the day it is
rescheduled: it ranks low while its due date is far off and climbs as
the date comes near. `done` moves its `[ADDED:]` to the completion day,
so its wait starts again; its `[ID:]` and its history stay.

The source directory needs the history that `btodo init` starts. Each
other command that reads the source refuses a directory without one
([ADR 0031](docs/decisions/0031-history-file-marks-a-source.md)).

Every markdown file in the source directory with an `## Open` heading
is a list. An `## Open` line inside fenced code is an example, not a
heading, so a guide to the format can sit beside the lists. `btodo`
skips a file whose name starts with a dot, or is blank before `.md`.
After the import of a source, its journal holds the lists instead, and
an edit of a list file by hand does not count. Create, retitle and park a
list by command instead:

```bash
btodo list garden create --title 'The garden'
btodo list garden update --title 'Garden and yard' --parked yes
```

`create` also makes the first list of an empty source. While a source has
list files that are not imported yet, both commands refuse.

`--parked yes` takes a list out of views, and btodo writes
`<!-- battodo:parked -->` in its file as a sign. The journal holds the
state, so the text of an open task never parks its list
([ADR 0042](docs/decisions/0042-parked-state-of-a-list-is-a-field.md)).
Before the import, a comment that starts with `battodo:parked` parks a
list, on a line that belongs to no task under `## Open`. A parked list
stays discoverable, so migrations still reach it, and it stays out of
`--all` too — opting out is not a time window.

### Attributes on a write

`add`, `update` and `done` take `--attrs` and `--note`. The
journal event of the task the command names records them in
`payload.attrs`
([ADR 0020](docs/decisions/0019-event-attributes/0020-event-attribute-map.md)).

```bash
btodo task permit done --attrs 'confirmation=A1B2C3, place=Main St, Suite 4'
btodo task permit done --note 'Renewed online'
btodo task permit update --attrs 'status=processing' --date 2026-09-22
```

`--attrs` takes `key=value` segments, and a value may hold commas and
`=`: the first example records `place` as `Main St, Suite 4`.
`--note TEXT` records the attribute `note`.
[SKILL.md](battodo/SKILL.md#attributes-and-notes) states the grammar and the
inputs that btodo refuses before it writes anything.

`update` records attributes alone too, and `update --date` gives the day
that a change is for, when you enter it late. `history` lists a reopen,
and an update with attributes, under that day
([ADR 0063](docs/decisions/0063-update-takes-a-day.md)).

`done` also writes the attributes on the record it adds to
`completed.md`, as one JSON block after the fields:

```text
2026-10-01 | errands | DONE | Renew the permit [attrs:{"cost": "45.00"}]
```

`btodo completed` shows them after the title as `key=value` pairs, and
`--format json` gives each entry an `attrs` object, empty where the
record carries none.

### Notes on a task

`note` records a note on an open task between its writes
([ADR 0023](docs/decisions/0019-event-attributes/0023-note-event.md)).

```bash
btodo task permit note 'Waiting on the office'
btodo task permit note 'Called the office' --attrs 'contact=Sam, ext. 4'
btodo task permit note --attrs 'quote=45.00'
btodo task permit note 'Paid the fee' --date 2026-10-09
```

`TEXT` enters as the key `note`, beside the `--attrs` grammar above,
and btodo never splits it. The note goes on a `TaskAnnotated` event on the
stream of the task, and the task does not change. btodo first stamps
an `[ID:]` on a task that has none, and the echoed line shows it.
[SKILL.md](battodo/SKILL.md#attributes-and-notes) lists the calls that `note`
refuses.

`note --date` gives the day that the note is for, when you record it late,
and `history` lists the note under that day
([ADR 0065](docs/decisions/0065-note-takes-a-day.md)).

### Reopen a task

`done` closes a task; `update` on its `[ID:]` reopens it
([ADR 0025](docs/decisions/0025-reopen-by-update.md)). The task keeps
its id, so `history` reads its whole life as one task.

```bash
btodo task permit done --date 2026-10-01
btodo task 3usdig update --due 2026-11-01  # back in its list, open
btodo task 3usdig update --list errands    # or back in another list
btodo task 3usdig update --with-subtasks   # and its subtasks open too
```

`update` reaches an open task first. When none answers the selector, it
reaches a closed task in the journal, by the rule of `history`. The
task comes back last in the open section of its list, with the fields,
title and description it closed with and the changes the update names.
With no option, it comes back unchanged. Its subtasks come back checked
off; `--with-subtasks` opens them. A closed subtask opens with each
closed task above it, and its siblings stay as they are.

The completed log keeps the record of each closing, and a later `done`
adds a new one under the same id.

`update --list <list>` also moves an open top-level task to another
list, its description and subtasks with it. The journal records the
move as the list the task left and the list it joined.

### History of a task

`history` lists the completions, scratches and reopens of one task,
and every other event that carries attributes, from the journal
([ADR 0022](docs/decisions/0019-event-attributes/0022-history-command.md)).

```bash
btodo task permit done --date 2026-09-01
btodo task permit note 'Waiting on the office'
btodo task permit done --date 2026-10-01 \
  --attrs 'confirmation=A1B2C3, place=Main St, Suite 4'
btodo task permit history
```

```text
Renew the parking permit [ID:3usdig]
  2026-10-11  TaskAnnotated
    note=Waiting on the office
  2026-10-01  TaskCompleted
    confirmation=A1B2C3
    place=Main St, Suite 4
  2026-09-01  TaskCompleted
```

The selector is the `[ID:]` of the task, or a case-insensitive part of
its current title. It reads the journal, not the lists, so a finished
one-shot task stays in reach. A selector that is empty or names no task
is refused. A selector that names several is refused, and the message
names each candidate on a line of its own: its id, the day of its last
event and its title, newest first. Entries run newest first: by day, and
on one day the later event in the journal comes first. A completion
falls on the day it is for, a note, an update or a reopen with `--date`
falls on that day, and any other event on the local day it was recorded.
Each attribute follows on a line of its own, in recorded order.
`--format json` gives the same document. A completion made by hand edit
writes no event, so `history` does not list it.

### Machine-readable output

`btodo view --format json` writes the same selection to stdout as a
JSON document, so an agent never has to scrape the table:

```json
{
  "date": "2026-08-05",
  "active": ["career", "events", "study", "work"],
  "categories": [
    {
      "name": "work",
      "hidden": 2,
      "tasks": [
        {
          "list": "work",
          "id": "k3x9",
          "title": "File the quarterly report",
          "rank": 10.29,
          "priority": 2.0,
          "loe": 3,
          "due": "2026-08-07",
          "earliest_due": "2026-08-07",
          "added": "2026-05-10",
          "repeat": null,
          "tags": ["admin"],
          "subtasks": 1
        }
      ]
    }
  ]
}
```

Fields carry the stored values verbatim: `due` is the date as written,
never an `OVERDUE`/`TODAY` label, and an absent field is `null`.
`earliest_due` is the date that the table shows. It repeats `due` unless
the date of an open subtask takes its place.
`priority` is `P` folded on to the 0–5 multiplier scale (ADR 0005) —
the number the text view prints in its `P` column. `rank` is rounded
for display; each task array is already in rank order, so read the
order rather than re-sorting by the number. `subtasks` counts open
children. `hidden` is how many of the category's open items were left
out — `0` means the array is the whole of it, and anything higher means
`--all`, or a larger `--top`, will show more. `list` names the list
that holds each task, as `show --format json` does.

The schema grows by addition only: new keys may appear, existing ones
keep their meaning.

## Configuration

A value comes from the first source that carries it: a command-line
argument, then an environment variable, then a config file, then the
built-in default. Every value is a string, which is all the environment
can hold; the command that reads one decodes it.

A command input, such as a selector or `--date`, is not configuration:
it comes from the command line only
([ADR 0024](docs/decisions/0024-cli-inputs-config-and-command.md)).

- `source_dir` — the directory the lists are read from. `~/todo`.
- `actor` — the name that each new record of the journal gives its writer.
  Empty, which takes the name of your account; see
  [The writer of a record](#the-writer-of-a-record).
- `view.top` — how many items a category shows. `5`, and `--top` on the
  command line overrides it.
- `view.all` — whether `view` shows every open item and every category,
  as `--all` does: `true` or `false`. `false`, and `--all` on the
  command line shows them all whatever `view.all` holds. Any other
  value stops `view` with exit 1.
- `loglevel` — the level records are logged at. `ERROR`, and
  `--verbose` or `--debug` on the command line overrides it.
- `format` — the form `view`, `show` and `completed` write: `text` or
  `json`. `text`, and `--format` on the command line overrides it.
- `view.rank_due_curve` — the curve the due date scales a rank by.
  `-30:0.5, -7:1.0, 0:2.0, 14:4.0`.
- `view.time_zone` — the zone of the clock that sets today and the
  hour, such as `America/Los_Angeles`. Empty, which reads the zone of
  the system.
- `view.windows` — the hours at which each category shows. Empty, so
  every category shows at every hour.
- `view.always_active` — the categories that show outside their
  windows. Empty.

`view.rank_due_curve` is a comma-separated list of `days:factor` points.
`days` counts like a launch countdown: a negative day is before the due
date, `0` is the due date, and a positive day is past it. Between two
points the factor runs in a straight line. Before the first point it
holds the first factor, and after the last point it holds the last
factor. Each point names a day of its own, and a factor is a number of
0 or more. A task takes a factor of 1 when neither it nor an open subtask
has a due date. The default ranks a task a month or more ahead at half, a
week ahead at 1, due today at 2, and two weeks late at 4. A value that
does not decode stops the command with exit 1 and names the bad point.

`view.windows` names categories separated by `;`, each as
`<category>=<window>`, with more windows after commas. A window is
`<days> <start>-<end>`: one day or a run of days (`sat`, `mon-fri`,
`sat-sun`; three letters, in any case), then whole hours on a 24-hour
clock, the end hour excluded. A category with windows shows while one
of them is open, and a category with none always shows.
`view.always_active` is a comma-separated list of categories. The
header of `view` names the categories open now; with none open, it
names the day and the time alone. An unknown zone, or a window that
does not decode, stops the command with exit 1 and names the field and
the bad value.

btodo carries no schedule of its own
([ADR 0018](docs/decisions/0016-property-refactor/0018-schedule-and-timezone-config.md)).
A config file sets one, such as this working week:

```toml
[personal.battodo.view]
time_zone = "America/Los_Angeles"
windows = "work=mon-fri 9-17; chores=mon-fri 17-21, sat-sun 10-20"
always_active = "study, career, events"
```

An environment variable is the config path in caps:

```bash
export BATTODO_VIEW_TOP=10
```

A config file names an environment, then holds the same paths under it:

```toml
[batconf]
default_env = "personal"

[personal.battodo]
source_dir = "~/todo"

[personal.battodo.view]
top = "10"
```

### Where the config file lives

`btodo` runs from any directory, so it reads the first config file it
finds of:

1. the path given to `--conf`,
2. the path in `$BATTODO_CONFIG_FILE`,
3. `./battodo.toml`, for a checkout that keeps its own lists,
4. `$XDG_CONFIG_HOME/battodo/config.toml`, or
   `~/.config/battodo/config.toml` when that variable is unset.

Finding none is normal: defaults and environment variables answer on
their own. `btodo` reads only the first file that it finds, also when that
file is empty: it does not go on to the next one. With an empty file, or one
with comments alone, the defaults and the environment variables apply.
Without `--env`, any other file with no `default_env` stops `btodo` and
`btodo-tui` with exit 1 and a message that names the file.
`example.config.toml` is the file to copy into place, and `--env NAME` picks
an environment from whichever file is read. The order is
[ADR 0015](docs/decisions/0015-config-file-location.md).

### A source for each environment

Keep the lists of a development checkout and of a staging copy apart by
giving each its own table:

```toml
[batconf]
default_env = "dev"

[dev.battodo]
source_dir = "/path/to/dev/todo"

[staging.battodo]
source_dir = "/path/to/staging/todo"
```

```bash
btodo view                # default_env: the dev lists
btodo --env staging view  # the staging lists
```

`BATTODO_SOURCE_DIR` wins over both, so unset it before you rely on
`--env`. Two setups fall back to `~/todo` without a word: `--env` when
btodo finds no config file or an empty one, and an environment whose battodo
table leaves `source_dir` out or empty. In an environment that holds no
battodo table, btodo runs on the defaults, exits 0, and prints one log line
of the configuration library that does not name the source. With a config
file that is not empty, a misspelled environment stops with exit 1.

The item was `view.source_dir`, and the variable
`BATTODO_VIEW_SOURCE_DIR`. btodo refuses both old names, because a run
that ignores one reads `~/todo`
([ADR 0033](docs/decisions/0033-source-dir-at-the-top-level.md)).

### The writer of a record

Each change adds a record to the journal, and the record names its writer
([ADR 0038](docs/decisions/0034-library-door/0038-writer-and-front-end.md)).
The name is a label. btodo checks only its form, so the name does not
prove who made a change. The history page of the terminal UI shows it.
`agent` on an old record names nobody. Without `actor`, btodo records the
name of your account. The journal is permanent, so the name stays in it
and in every copy of it. Set another name before the first change:

```bash
export BATTODO_ACTOR=me
```

- A new name starts with the next change. The records before it keep the
  old name, and btodo has no command that takes a name out.
- With no `actor` in the config file, an empty value does not hide your
  account: btodo then records its name. Pick a word, such as `me`.
- In a config file, write the value in quotes. `false` does not switch the
  name off there: btodo then records your account.
- btodo reads one config file, and one environment table of that file. A
  run that reads another file or table does not find the `actor` that you
  set. The variable covers every run that has it in its environment.
- A `battodo.toml` in the working directory takes the place of your own
  file in `~/.config/battodo`, unless the run names a config file. Its
  `actor` is then the recorded name, and without one btodo records your
  account. A `BATTODO_ACTOR` that is not empty outranks every file.
- Do not put `actor` in a config file that you commit or share. Everyone
  who uses that file writes under your name.

A name holds 1 to 64 ASCII letters, digits or `._@+-`, and starts with a
letter, a digit or `_`. Under any other name, a change stops with exit 1
and writes nothing, and a view still works. An account without a name of
that form is recorded as `uid:<number>`. With `--debug`, each change prints
the name that it records, and whether you configured it.

## Development

### Pointing btodo at a different source

The source directory defaults to `~/todo`. Override it through batconf's
environment source — the variable is the config path in caps:

```bash
export BATTODO_SOURCE_DIR=/path/to/battodo/sandbox/todo
btodo view
```

That is the intended dev loop: work against a copy, never the live
lists. Clone them with `cp -rL` — `~/todo` is a symlink, so plain
`cp -r` copies the link and every "sandbox" write lands on real data.
Verify the target is a real directory (`ls -ld`) before running anything
that mutates.

A config file sets the same value; see
[Configuration](#configuration).

Tasks run through pixi, in isolated environments.

```bash
pixi run tests        # the fast gate: lint, typecheck, and the five suites below
pixi run matrix       # the suites but the TUI suite, on each supported Python
pixi run unit         # unit suite under coverage, gated at 100%
pixi run integration  # integration suite only
pixi run behavioral   # behavioral suite only
pixi run cli          # CLI suite only
pixi run tui          # TUI suite under coverage, gated at 100%
pixi run test         # unit suite only, no coverage, no gate
pixi run typecheck    # mypy
pixi run lint         # ruff check + ruff format --check
```

Two tasks name a phase of a PR: `test-module <module>` runs one test
module, and `check` runs the same tasks as `tests` at each commit. The
final review runs `matrix`, the property tests with the `ci` profile,
`mutate`, and `scripts/check-install.sh`. `final-check` runs the first
three of these gates.

Tests are stdlib `unittest`. Unit tests live beside the code they cover,
under `battodo/**/tests/`.

### Importing the lists into the journal

The owner of a source runs this script one time, when the journal becomes
the authority
([ADR 0012](docs/decisions/0008-journal-authority/0012-optional-per-project-tool.md)).
Do the dry run first. It prints each change and writes nothing:

```bash
pixi run -- scripts/import_lists.py <source>
pixi run -- scripts/import_lists.py <source> --write --backup <new-dir>
```

- The script holds the lock of the source until it ends. A `btodo` command
  that writes waits for the lock, and it refuses only when the wait ends
  first. An editor or a sync tool takes no lock, so a change that one makes
  during the run can be lost.
- Put the backup outside a directory that a sync tool copies.
- Where a refusal names a line, edit at or below that line by hand, then run
  again.
- After a stop during the write, run again with a new backup directory. If
  that run refuses the journal, restore the backup first: delete `.journal/`
  in the source, then copy the backup over it.

### Moving the day of old records to `date`

A close from before `date` holds its day in the payload key `completed_on`
([ADR 0064](docs/decisions/0064-one-field-for-the-day-of-an-entry.md)). The
owner of a source runs this script one time to rename the key. Do the dry run
first. It prints how many records change and writes nothing:

```bash
pixi run -- scripts/migrate_day_key.py <source>
pixi run -- scripts/migrate_day_key.py <source> --write --backup <new-dir>
```

Before the write, make sure of three conditions:

- Every host that reads the journal runs a btodo that knows `date`. An older
  one shows the day of the write in place of the day of a close.
- Nothing writes to the source during the run. The script holds the lock of
  the source, but an editor or a sync tool takes no lock.
- The file sync is idle, and the journal is the same on every host. Write down
  its digest. Then pause the file sync on every host until you have checked the
  new journal.

Do the run on one host only. Keep the backup, and each other copy of the
source, below a directory that only you can read.

The script changes only that key. It names each line that it cannot change,
and leaves that line as it is. It copies the directory `.journal/` to the
backup first, and it checks the new journal after the write. Where the check
fails, it puts the backup back. It keeps a journal that fails this check in the
backup directory, under the name `log.jsonl.failed`. A second run changes
nothing.

To go back:

1. Pause the file sync on every host first.
2. Check that the backup is complete: its digest is that of the journal before
   the run.
3. Copy `log.jsonl` from the backup over `.journal/log.jsonl`. Do not keep the
   old file time. The copy loses each record that btodo wrote after the run.
