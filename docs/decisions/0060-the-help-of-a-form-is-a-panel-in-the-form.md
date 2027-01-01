# 0060 — The help of a form is a panel in the form, not a screen

Date: 2026-12-29
Status: Accepted

## Context

On each page of the terminal UI, `?` opens a screen with the keys of that page.
A form had no such help, although it has two modes and the most keys. The user
needs the help most while a change is not saved yet.

The highest screen takes the keys. A screen above a form does not know the
change of the form, so a key that quits there would drop the change without a
question. The form guards each save by the times of the keys before it, and a
second screen would not give it these times.

## Decision

On a line of a form, `?` shows the help in a panel that covers the rows of the
form, in the same screen. The panel never has the focus: the line below keeps
it. The form gives each key and each paste to the panel through the one method
that takes them for a line and a field, as
[ADR 0053](0034-library-door/0053-the-command-line-never-has-the-focus.md)
does for the command line.

The panel has a short table of the keys that close it and of those that scroll
it. A key without a rule there does nothing. The keys that quit keep what they
do on a line.

The panel has no text of its own. It lists the bindings of the line, as
[ADR 0050](0050-help-reads-the-bindings-of-the-page.md) decides, then those
that only a field has, then the commands of the form.

## Options considered

### A panel in the form that covers the rows (chosen)

- the form knows its change, and asks before the change goes [pro]
- one place takes the keys and keeps their times [pro]
- the focus, the undo steps and the place in the form stay [pro]
- the rows do not show together with the help [con]

### A help screen above the form

- the screen of the help of a page exists already [pro]
- a key that quits does not know the change below [con]
- the form loses the times of the keys, on which its guards rest [con]

### Hide the rows, and show the help in their place

- it needs no layer above the rows [pro]
- the toolkit takes the focus from a hidden line, and the place goes with it
  [con]

### One hint in the message row for the line

- the rows stay in view [pro]
- the row has no room for the keys of a form [con]

## Rationale

A user must never lose or write a text by a key of the help. The form holds each
guard for that, so the help comes to the form and not the other way round. The
covered rows are the cost, and the message row says so when a change waits.

## Consequences

- A new key of a line does nothing in the help until it gets a rule there.

  > Amended 2026-12-29: a `:` opens the command line in the help too, and two
  > kinds of command act there. The command that goes up takes only the help
  > away, and the command that shows the help leaves it open. The key table
  > lists them, and the help names them last. Every other command does nothing
  > at its first `enter`, so none of them leaves a question behind.
  >
  > Amended 2026-12-29: `:q` quits the program on every screen, and the commands
  > that only go up one page are gone. The owner expects `:q` to leave the
  > program, as the key that quits does. In the help, `:q` has the guard of
  > [ADR 0054](0034-library-door/0054-the-enter-of-a-quit-command-has-a-guard.md).
  > After a change, it closes the help, and the rows show with the refusal. The
  > keys of the help close it, as before.

- The help shows only constants of the program, and no text of a task.
- In a field, `?` is a character of the text, so the help needs an `escape`
  first.
- The form takes no key until its rows show again. A key that comes before that
  is lost, and the form says so, because the next keys can mean something else.
- The help opens on a question of a save only by taking the question back. The
  next save asks again.
