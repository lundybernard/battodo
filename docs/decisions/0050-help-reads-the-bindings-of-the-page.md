# 0050 — The help page reads the bindings of the page and the key table

Date: 2026-12-27
Status: Accepted

## Context

The terminal UI holds each key, its footer label and its help text in one key
table. A footer of 80 columns has no room for every key of a page, so some
keys work and show nowhere in the program. The keys and the pages change
often, and a second place that names them goes stale without an error.

## Decision

The `HelpPage` has no list of keys. It reads the active bindings of the page
that the user came from, and each binding names its row of the key table. The
row gives the keys and the text of a line. A binding that the footer hides has
a line too.

## Options considered

### Read the bindings of the page and the key table (chosen)

- a new or changed key shows in the help with no second edit [pro]
- the help lists what works on the page, and nothing else [pro]
- one text serves every page, so a text says "on a task" on the page of a task
  too [con]

### A help text per page, written by hand

- each text can suit its page [pro]
- each change of a key needs a second edit, and no error names a missed one
  [con]

### One static screen of all keys

- it needs no knowledge of the page [pro]
- the user must find the keys that work on this page among all the others
  [con]
- a key that is free on one page and bound on another one confuses the reader
  [con]

## Rationale

The bindings already decide what a key does on a page. A help page that reads
them cannot disagree with the program. The cost is a more general wording, and
the table is the one place to improve it.

## Consequences

- A binding needs the name of its row as its id to have a line in the help.
- A key that the toolkit binds by itself, such as `pagedown`, has no line.

  > Amended 2026-12-29: `pagedown` and `pageup` each have a row of the key
  > table, and so a line. A key of the toolkit without a row still has none.

- A row needs a help text that reads well on each page that binds it.
- A new page needs a heading for its help.

  > Amended 2026-12-29: the help also lists the commands of the page, by the
  > same rule. It reads what the page runs, and the table of commands of
  > [ADR 0053](0034-library-door/0053-the-command-line-never-has-the-focus.md).
  > Commands with one action share a line, with the text of the first one.
