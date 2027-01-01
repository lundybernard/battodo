# 0049 — A space on a ticked line asks

Status: Accepted
Date: 2026-12-26

## Context

A tick writes without a question
([ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md)), so a user can tick
the wrong line. The command line opens a closed task again
([ADR 0025](../0025-reopen-by-update.md)). The terminal UI has no way back.

That reopen does more than a user can see on the line. It opens each ticked
task above the subtask, and it brings a closed top-level task back into its
list.

## Decision

**A `space` on a ticked subtask asks whether to open it again, and a `y` opens
it. Every other key writes nothing.**

- The `space` has the guards of a tick, and the `y` those of the question
  before the last tick ([ADR 0045](0045-the-last-tick-asks-first.md)).
- The question names the subtask and each ticked task above it, because the
  `y` opens those too.
- The write needs an id and an open top-level task. After the `y`, the page
  reads the source again. It writes only if one line at or below an open task
  has the id, if that line is ticked, and if the title, the list and the ticked
  tasks above are the ones that the question showed.
- The write names the subtask by its exact id. The library refuses an id that
  more than one closed line holds
  ([ADR 0048](0048-an-update-opens-by-the-exact-id.md)).
- A subtask of a task that repeats has no way back after the close of that
  task: its line is gone, and the page refuses.

## Options considered

### A question on the same key (chosen)

- the key that made the mistake undoes it, and the footer stays as it is [pro]
- it works for each ticked line, also for an old one [pro]
- the way back costs two keys and half a second [con]

### An undo key

- one key takes back the last tick, wherever the cursor stands [pro]
- it reaches the last tick alone, and the page must remember it [con]
- another program can change the line first, so it needs the same checks [con]

### Mark lines, then confirm

- a wrong mark goes away before any write [pro]
- each round of ticks costs more keys, against ADR 0044 [con]
- a tick that the user confirmed still has no way back [con]

## Rationale

A user finds a wrong tick by its line, and puts the cursor there. The key that
ticks the line can then open it. But a reopen can change more lines than the
one under the cursor, so the page asks first and says which.

## Consequences

- A ticked line without an id cannot open again, because no record names its
  close. The page tells the user to add a new subtask.
- A ticked line whose close the journal does not hold is refused after the
  `y`. The page does not know that before the question.
- The UI does not see a change that another writer makes between its read and
  the write, as in ADR 0045. Another task with the same id never opens in place
  of the one on the page while the line or the record of that one still exists:
  the library refuses. Without such a task, the reopen also brings back a
  top-level task that closes there, unless it repeats. A subtask that was open
  at that close comes back ticked. The message after the write names the
  subtask, and not the top-level task.
- Text that a user types slowly can open a subtask, as it can confirm the last
  tick in ADR 0045: the page takes a `space`, no key follows for half a second,
  and then a `y` comes.
- The way back of the last tick starts on the command line: the task closes
  with it, and no page shows a closed task.
