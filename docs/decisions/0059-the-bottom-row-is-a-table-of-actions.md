# 0059 — The bottom row is a table of actions per screen

Date: 2026-12-29
Status: Accepted

## Context

The bottom row of each screen of the terminal UI names keys. The toolkit draws
one entry per active binding, in the order of the bindings. So the choice and
the order of the entries follow from the binding lists of many classes. The
owner changes the keys and the layout often, and a change of one row then needs
a search through the code.

A row of 80 columns has no room for every key. The keys that move the cursor
took the first places, and a narrow window cut the key of the help.

## Decision

`BOTTOM_ROWS`, beside the key table, holds one row per screen: the names of
actions, from left to right. A form has a row for a line and a row for a field.
The bottom row draws the actions of its row that have an active binding, and
takes the keys and the word of each one from the key table.

The row shows what the user can do on the screen. It leaves out the keys that
only move the cursor. The help lists every key, as ADR 0050 decides, and does
not read `BOTTOM_ROWS`.

## Options considered

### One table of actions per screen (chosen)

- a change of the content or of the order is an edit of one row [pro]
- a new key shows with no edit of the row, because the row names no key [pro]
- a new action shows in the help alone until someone adds it to a row [con]
- the footer builds its entries itself, so an update of the toolkit can break
  it [con]

### A flag and an order on each binding

- the toolkit draws the row without code of the project [pro]
- one row depends on the binding lists of the widget, the screen and the
  program [con]
- a move of an entry in the row also moves its line in the help [con]

### A table of the texts of each row

- the table looks as the row does [pro]
- each change of a key needs a second edit, and no error names a missed one
  [con]

## Rationale

The bindings say what works, and the help follows them. The bottom row is a
choice for the eye, so it needs a place of its own that is easy to edit. Names
of actions keep the two in step: an action without a key on the screen has no
entry.

## Consequences

- A test holds that each entry of a row has a key on its screen, because a wrong
  entry does not show and gives no error.
- The row of a question never names the action that confirms. A click on an
  entry presses its key, and that click could be the second one of a double
  click.
- A new screen needs a row.
