# 0053 — The command line never has the focus

Status: Accepted
Date: 2026-12-29

## Context

A user of vim types `:` and a command to leave a page or the program. The
terminal UI takes such commands on a line of its own, over the message row.

A page acts on single letters. A letter of a command that reaches the page can
open a form, and an `enter` can open a task. A user types a command fast, so
several keys can wait before the program handles the first one. Each of them
then belongs to the command, and none to the page.

The keys of a page stand in one table, which the user edits. The commands need
the same: the user can add a name or change one, and a command and the key for
the same thing do the same.

## Decision

**The program gives each key to the open command line, and the command line
never has the focus.** The keys pass one place in the order of their times,
before a page sees them. A key of a quit is the one exception: it ends the
program, as everywhere else.

No key of a command waits for a pause, the `:` included. The line does not take
part in the focus of the page, so the focus is the same after the command.

## Options considered

### A line without the focus (chosen)

- each key takes one way, so a later key never overtakes an earlier one [pro]
- the keys that wait at the `:` go to the command too [pro]
- the line has no cursor inside the text: only its end changes [con]

### An input field that takes the focus

- a cursor, a selection and the other keys of a field come with it [pro]
- the keys that wait for the old focus reach the page after the `:` [con]

### A line without the focus, and a pause before each command

- a text for another window opens the line less often [pro]
- the user waits before each command, although the line writes nothing [con]

## Rationale

A letter that acts on a page by accident costs more than a cursor in a text of
a few letters. One way for all keys removes the cause, so no guard has to find
such a letter.

The same holds for a mouse. A click while the line is open closes it and does
not act on the page, and its turn comes after the keys before it.

## Consequences

- The guard of a tick ([ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md))
  counts each key of a command as a text.
- An `enter` that ends a command can belong to a text for another window. A save
  within 2 seconds after it asks for the save key once more
  ([ADR 0052](0052-a-task-closes-by-a-form.md)).
- A write can close the page while a command is open. The text then goes on in
  the page below. The user typed it for another page, so its first `enter` there
  only asks for one more.
- The end of a write can also open a question. The question closes the line, and
  the text of the command is gone. The next letters go to the question, which
  takes a `y` only after a time without a key.
- A text runs only if it is the exact name of a row in one table. The row stands
  for an action that the page itself names, the one of its key. A typed text
  never becomes the name of an action.
- A new command is a row of the table, and an entry on each page that takes it.
  A page without the entry says that the command does nothing there.
