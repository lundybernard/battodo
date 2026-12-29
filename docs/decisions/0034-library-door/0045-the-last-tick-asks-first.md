# 0045 — The last tick asks first

Status: Accepted
Date: 2026-12-26

> **Changed in part**, 2026-12-28. The words "a tick always asks" and "a `y`
> ticks the subtask" below hold for the quick tick
> ([ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md)). The form of a
> subtask ([ADR 0052](0052-a-task-closes-by-a-form.md)) asks the library too,
> but it shows the question in the form, and a second save confirms it. The
> question of the quick tick also comes back if a task between the subtask and
> the parent changes.

## Context

The close of the last open subtask also completes the top-level task
([ADR 0029](../0029-subtask-repeat.md)). On the page of a task, a tick writes
without a question ([ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md)),
and a task that repeats loses its subtasks when it opens again. The library
can refuse such a close
([ADR 0043](0043-a-close-can-refuse-the-last-subtask.md)).

## Decision

**A tick always asks the library to refuse the last subtask. On that refusal
the page shows a question, which names the task and says what it loses. A `y`
ticks the subtask and completes the task, and `n` goes back.**

The page never counts the open subtasks to find the last one. After the `y`,
the page reads the source again, and the first call to the library refuses the
last subtask again. The refusal gives the task, the title, the repeat and the
count of all subtasks, which the question shows only for a task that repeats.
The count of the other open subtasks comes from the read before the refusal,
because the refusal does not hold it. The write completes the task only if each
of these that the question showed is still the same. If one differs, nothing is
written, and the question comes back with the new ones and says that the task
changed.

The number of entries in the receipt decides which tasks the message names, and
the screen goes back to the list only if the top-level task closed. The titles
in the message come from the read before the write, because the receipt holds
the title of each task above the subtask only as a part of a log record.

## Options considered

### Complete both, or go back (chosen)

- two keys, as in the question before every other close [pro]
- it needs no new state of a task: ADR 0029 stands [pro]
- a user who wants to keep the task open must add a subtask first [con]

### A third key that keeps the task open

- the user can tick the last line and go on with the task [pro]
- the library must then hold an open task whose subtasks are all closed,
  against ADR 0029 [con]

### The page counts, and asks before the first call

- one call to the library in place of two [pro]
- the count is old when another program ticks a subtask, and the task then
  completes without a question [con]

## Rationale

The user must know that one key closes a second task. Only the library can
answer that for the state it writes to, so the page asks it and does not
guess.

## Consequences

- When another program adds a subtask while the question shows, the `y` ticks
  the subtask alone, and the page stays open.
- A group of subtasks still closes with its last subtask, and nobody asks. The
  message after the tick names the group.
- A subtask that repeats and has subtasks of its own loses them when the last
  one is ticked. ADR 0043 states the same limit.
- An open subtask below a ticked one does not stop the last tick, and it goes
  with the task. The question names the count of such subtasks. An open group
  that holds the subtask does not count, because the tick completes it.
- The UI does not see a change that another writer makes between the second
  check and the write. The library then compares the id of the subtask only.
- Text that a user types slower than the half second that a `y` needs can tick
  the last subtask and confirm the question with a later `y`.
- Each close reads the source more than once: for its own task, for the tasks
  above it, and for the next due date of a task that repeats.
