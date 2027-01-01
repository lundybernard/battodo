# 0051 — A key that opens a form does not wait

Status: Accepted
Date: 2026-12-28

## Context

[ADR 0046](0046-an-edit-waits-after-text.md) makes the key that opens the form
of an edit wait after a text. The keys that open the other forms wait too, for
a shorter time without another key. The reason is a line that a user types into
the wrong window. Such a line can open a form, and the Enter at its end saved
the form at that time.

The amendment of ADR 0046 takes this reason away: only the key of a save writes
a form, and no typed line holds this key. The amendment keeps the waits,
because a form that opens by accident still hides the page.

The waits have a cost at each edit. A user who presses the key of an edit soon
after another key gets a line that asks for a pause, and no form.

## Decision

**Each key that opens a form opens it at its first press, whatever key came
before it and however soon.** This holds on every page, and no line asks the
user to wait for such a key.

The other guards stay as they are: the guard of a tick, the guard of an answer
that confirms a question, and the short hold of an Enter that can be a part of
a paste. The page of a task still takes no key that the user pressed before it
showed the task.

## Options considered

### No wait (chosen)

- an edit starts at once, also right after a cursor key [pro]
- one rule holds for every key that opens a form [pro]
- more lines that a user types into the wrong window open a form, which hides
  the page [con]

### Keep the long wait after a text

- few typed lines open the form of an edit [pro]
- an edit right after a letter costs a pause, although the pause protects no
  record [con]
- the keys that open a form have two rules [con]

### One short wait after a letter

- fewer typed lines open a form than without a wait [pro]
- every key that opens a form has the same rule [pro]
- an edit can still cost a pause that protects no record [con]

## Rationale

A guard is worth its cost at a key that writes. A form writes only by the key
of a save, so a wait before the form protects no record. It only keeps the page
in view when a user types into the wrong window, and it costs time at each
edit that the user wants.

A short wait remains possible later, if a form that opens by accident proves a
problem in use.

## Consequences

- A typed line can open a form and change the text of a field. Nothing is
  written, and the user can leave the form without a save.
- A key that the user holds opens the form, and its repeats can go into a field
  as text. Nothing is written there either.
