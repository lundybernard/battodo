# 0046 — An edit waits after text

Status: Accepted
Date: 2026-12-26

> **Superseded in part** by
> [ADR 0051](0051-a-key-that-opens-a-form-does-not-wait.md), 2026-12-28. The
> decision below no longer holds: an `e` and an `E` open their form at once.
> The last paragraph of the amendment no longer holds either. The rest of the
> amendment stands, but for the change that the next note names.
>
> **Changed in part**, 2026-12-28. The sentences "a key there changes no
> text" and "it changes no text unless one of its keys starts an edit" below
> no longer hold: in a form with an edit to undo, a `u` undoes it, unless it
> comes within 0.05 seconds after another key. The form names the field, and
> nothing is written. A redo gives the text back, until a new edit changes a
> text.

## Context

On the page of a task, `e` opens a form that holds the texts of the task. The
cursor stands at the end of the title. If a user types a sentence into the
wrong window, an `e` can open the form. The rest of the line then goes into
the title, and the Enter at its end saves it. The key `o`, which opens the
form of a new task, has the same fault, but it only adds a task. A stray edit
changes the title of a task that the user has.

Every key that opens a form waits for half a second without another key. A
model typed 315 lines of prose into the page and counted the lines that open a
form:

| Speed of the keys | `o`, 0.5 s | `e`, 0.5 s | `e`, 0.5 s, and 2 s after text |
| --- | --- | --- | --- |
| 0.2 s per key | 5 of 100 | 2 of 100 | 2 of 100 |
| 0.2 s, and a stop of 1 s each 4 words | 23 of 100 | 6 of 100 | 2 of 100 |
| 0.6 s per key | 97 of 100 | 100 of 100 | 3 of 100 |
| 1.0 s per key | 97 of 100 | 100 of 100 | 42 of 100 |

## Decision

**An `e` opens the form of an edit only if no key came within the last 0.5
seconds, and no key of a text within the last 2 seconds.** The same wait holds
for `E`, which opens this form for a subtask.

A key of a text is each key but a cursor key, a `space`, and the Enter that
opened the page. This is the same count that a tick uses
([ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md)). A sooner `e` opens
nothing, and the page asks the user to wait two seconds. It is a key of a text
itself, so the wait starts again. An Enter in a form without a change writes
nothing.

## Options considered

### Half a second without a key, and 2 seconds without text (chosen)

- 2 to 3 of 100 lines of prose open the form at the usual speeds [pro]
- a user who moves to a task and presses `e` sees no other wait than for
  `o` [pro]
- `e` right after another letter, such as `r`, waits for 2 seconds [con]

### Half a second without a key, as for `o`

- one rule for every key that opens a form [pro]
- up to 100 of 100 lines of prose open the form, by the speed of the typist,
  because `e` is the most common letter [con]

### A second Enter for each save

- a stray text needs one more key before it changes a title [pro]
- each edit costs one more key, also for a user who made no error [con]

## Rationale

The user who wants an edit comes from the cursor keys or from the Enter that
opened the page, and neither of them counts as text. So the longer wait falls
almost only on prose. A second Enter puts the cost on each edit that the user
wants.

## Consequences

- A line that starts with `e`, two seconds or more after the last key of a
  text, still opens the form at any speed, and its Enter saves the longer
  title. Slow text opens it in the middle of a line too: 42 of 100 lines at one
  second per key. The line at the top then names each field that the write
  changed, and the journal keeps the old title.
- The keys `o` and `e` have two rules, and the page names the wait of each.
- The model ran on the keys alone. It gives an order of size, not a promise.

## Amendment — 2026-12-28

An Enter no longer saves a form. The form of an edit opens on a line, and a
key there changes no text. An Enter, an `e` or an `i` starts the edit of the
line. An Enter in a field of one line ends the edit. Only the key of a save
writes.

The context and the consequences above describe the state before this change.
In that state, a typed line can change a title: "the Enter at its end saves
it", and "its Enter saves the longer title". The options and the table stay as
the record of the decision.

A line that a user types into the wrong window can still open a form. In the
form of an edit, it changes no text unless one of its keys starts an edit. The
field then takes the text that follows. The form of a new task, of a new
subtask and of a note opens in its first field, so this field takes the rest
of the line. In no form can the line write.

The waits before a key opens a form from a page stay as they are, because a
form that opens by accident still hides the page.
