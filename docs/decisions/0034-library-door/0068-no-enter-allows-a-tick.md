# 0068 — No Enter allows a tick

Status: Accepted
Date: 2027-01-02

## Context

[ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md) lets a `space` tick
right after the Enter that opened the page of a task. Since
[ADR 0067](0067-enter-updates-a-task.md), Enter opens the form of a task, and
another key opens its page. The clause has lost its purpose, but the guard
still holds it, and it still applies where the page opens without a key.

The guard knows only that the Enter went to another page. It does not know
what that Enter did. So each later page that opens by Enter would get the
exception too, without a decision about it.

## Decision

**An Enter on another page counts as any other key that moves no cursor: a
`space` right after it ticks nothing, and the page asks the user to press it
again.**

Every other rule of ADR 0044 stays, with each of its pauses.

## Options considered

### Remove the clause (chosen)

- the guard names only the cursor keys and the key of the tick [pro]
- a new page that opens by Enter gets no exception [pro]
- where the page opens without a key, the first `space` can need a second
  press [con]

### Keep the clause

- no change of the code [pro]
- an exception without a use stays in a guard against accidental writes [con]
- each later use of Enter must take the guard into account [con]

### Keep the clause for the page of a task alone

- a new page gets no exception [pro]
- no Enter opens that page, so the clause serves no user [con]

## Rationale

The clause saved a key press for a user who opened a page by Enter and then
ticked. No user does this any more. A tick writes without a question, so its
guard holds only the exceptions that a user needs.

An Enter is also the line break of a text that goes into the wrong window. The
guard treats it as such a text on every page.

## Consequences

- The sentence of ADR 0067 that the clause stays in the guard ends with this
  decision.
- A later page or form can open by Enter without a change of this guard.
- The line that asks for the second press is the one of every other key.
