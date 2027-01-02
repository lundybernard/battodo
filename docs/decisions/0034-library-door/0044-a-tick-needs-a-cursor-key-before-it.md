# 0044 — A tick needs a cursor key before it

Status: Accepted
Date: 2026-12-26

> **Changed in part**, 2026-12-28. On an open subtask, a `space` opens the form
> that closes it ([ADR 0052](0052-a-task-closes-by-a-form.md)), unless the key
> table switches the quick tick on. The decision below holds for the quick tick,
> and for a `space` on a ticked subtask
> ([ADR 0049](0049-a-space-on-a-ticked-line-asks.md)). The sentence "the guard
> stays as it is" of the amendment below holds for the same two.
>
> **Changed in part**, 2027-01-02. The clause "or after the Enter that opened
> the page" ends: no Enter allows a tick
> ([ADR 0068](0068-no-enter-allows-a-tick.md)).

## Context

On the page of a task, `space` completes the subtask under the cursor. A user
ticks many lines in a row, so a question before each tick costs too much. But
a write without a question can start by accident: the user types a sentence
into the wrong window, holds the key, or pastes a text.

The journal keeps each tick, and the terminal UI has no key that takes one
back.

A model typed 852 lines of prose into the page, with stops, and counted the
lines that tick at least one subtask:

| Guard | At 0.2 s per key | At 0.6 s per key |
| --- | --- | --- |
| no other key for 0.5 s | 27 of 100 | 100 of 100 |
| only cursor keys and ticks for 1 s | 28 of 100 | 47 of 100 |
| the same for 2 s, and one of them right before | 2 of 100 | 2 of 100 |

## Decision

**A `space` ticks only right after a key that moves the cursor, after another
`space`, or after the Enter that opened the page, and only if no other key
came within the last 2 seconds.**

Every other `space` writes nothing, and the page asks the user to press it
again. Only a `space` within 1 second of another one shows nothing, because a
held `space` repeats like that. No machine counts as the user: a `space` ticks
nothing if it comes within 0.05 seconds of any key, as in a paste, or if a
click on the footer sends it. A paste that the terminal marks counts as a key
of a text. A `space` from before the page shows its lines ticks nothing.

## Options considered

### A cursor key before it, and 2 seconds without another key (chosen)

- 2 of 100 lines of prose tick, at both speeds [pro]
- ten ticks in a row need 19 keys: one `space` each, and one key between [pro]
- the user must learn why a `space` waits after another key [con]

### Half a second without a key

- the question before a close and the form of a new task use it [pro]
- 27 to 100 of 100 lines of prose tick, by the speed of the typist [con]
- each tick in a row costs half a second [con]

### Mark the lines, then confirm all of them

- nothing is written before an Enter and a `y` [pro]
- each round of ticks costs two more keys, and marks are a new state [con]

### Tick at once, and undo with a key

- no key waits [pro]
- each line of prose writes to the journal [con]

## Rationale

Prose almost always has a letter that moves no cursor in the two seconds
before a space. A user who ticks presses cursor keys and `space` alone. The
names of the last keys therefore tell the two apart better than a pause does.

## Consequences

- Some text still ticks. Its letters before a space are all cursor keys, for
  2 seconds. A person who types one key per half second can write such text.
- A terminal without bracketed paste sends a paste as single keys. A paste
  that starts with a space can tick one subtask, because its first key looks
  like that of a user.
- The model ran on the keys alone. It gives an order of size, not a promise.
- A new key on this page that writes needs a rule of its own.

## Amendment — 2026-12-28

A `space` on the line of a task, and on the page of a task without a subtask,
opens the form that closes the task
([ADR 0052](0052-a-task-closes-by-a-form.md)). Only the key of a save writes a
form, so this `space` has no guard, and no page asks for a second press.

On the line of a subtask, the guard stays as it is. A `space` on the line of a
task counts there as a part of a text, so no tick follows it within 2 seconds.
