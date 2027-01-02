# 0067 — Enter updates a task

Status: Accepted
Date: 2027-01-01

> **Changed in part**, 2027-01-02. The sentence "The clause stays in the guard"
> below no longer holds: no Enter allows a tick
> ([ADR 0068](0068-no-enter-allows-a-tick.md)).

## Context

In the terminal UI, Enter, `l` and the right arrow all open the page of the
task under the cursor. No key opens the form of
[ADR 0052](0052-a-task-closes-by-a-form.md) for a change that keeps the task
open. From the line of a task, a user who wants to add a note or a new due date
opens the form by a key that closes, and then moves the choice away from the
close.

## Decision

**Enter on a task opens its form with the state "Open" chosen, and `l` or the
right arrow opens its page.** On the page of a task, Enter opens the form of the
subtask under the cursor, or the form of the task if it has no subtask. On the
line of a list, Enter opens the list.

The keys that close open the same form with their outcome chosen. "Open" is the
first choice, because it is the state that the task has.

Enter on a task writes nothing. Only a save of the form writes.

## Options considered

### Enter opens the form, and `l` opens the page (chosen)

- Enter, the key that a new user tries, does the frequent action [pro]
- `l` and the right arrow open the page before this change too [pro]
- the subtasks and the notes need another key than Enter [con]

### The page of the task is the form

- one page shows all and changes all [pro]
- the keys that go back and that open the history get a second meaning on the
  lines of a form [con]
- the subtasks stand below every line of the form [con]

### Enter opens the page, and another key opens the form

- no key changes its meaning [pro]
- a user must learn a letter for the frequent action [con]

## Rationale

Each key has one meaning on an open task: Enter updates, Space completes, and
the right arrow looks inside. A user who does not know Neovim needs only these
keys, the other arrows and the key that saves.

The form opens at the state that the task has, so a form without a change goes
back at the first `escape`. A form that opens by accident costs one key.

## Consequences

- The line break of a text that a user types into the wrong window can open the
  form. [ADR 0051](0051-a-key-that-opens-a-form-does-not-wait.md) accepts this
  for each key that opens a form.
- Right after `l` or the right arrow, the first Space on a subtask asks for a
  second press, where it ticks or reopens without a form. The guard of this
  Space does not change, and it does not take these two keys.
- The guard of a tick ([ADR 0044](0044-a-tick-needs-a-cursor-key-before-it.md))
  does not change. ADR 0044 names a page that opens by Enter, and the page of a
  task no longer opens by that key. The clause stays in the guard and can still
  apply, so its removal is a separate decision.
- The choices of the line State do not wrap, and the last one is `scratched`. A
  choice key that repeats ends there. The form still writes nothing until a
  save.
