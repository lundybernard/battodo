# 0043 — A close can refuse the last subtask

Status: Accepted
Date: 2026-12-25

## Context

The close of the last open subtask completes the top-level task too, and a
top-level task that repeats opens again without its subtasks
([ADR 0029](../0029-subtask-repeat.md)). On the command line, `done` prints
the record of each close after the write.

A front end that ticks one line at a time must ask its user first. It can
count the open subtasks that it shows, but another writer can close one of
them after that read. The tick then completes the task, and nobody asked the
user.

## Decision

**A caller can ask `complete_item` to refuse the close of a subtask that also
completes its top-level task. Without that input, the rule of ADR 0029
stands.**

The library checks this under the lock of the source, on the same read as the
write. It then writes nothing and raises `LastSubtaskError`. The error names
the top-level task and says what its completion does, so a front end words its
question without a second read. When the user agrees, the front end calls
again without the refusal.

The refusal covers the top-level task alone. A group of subtasks below it
still closes with its last subtask. A scratch completes no other task, so the
library never refuses it for this reason.

## Options considered

### The library refuses on request (chosen)

- no other writer can come between the check and the write [pro]
- the rule of what completes a task stays in one place [pro]
- the command line and each caller of today keep their behaviour [pro]
- a front end makes two calls where the user agrees [con]

### The front end counts the open subtasks

- the library keeps its signature [pro]
- the count is old when the write starts, so the race stays [con]
- the front end copies a rule of the library [con]

### The library always refuses the last subtask

- no caller can forget the input [pro]
- each `done` of a last subtask on the command line needs a second command,
  which reverses ADR 0029 [con]

## Rationale

The question belongs to the front end, and the answer to "does this close
complete the task" belongs to the library.
[ADR 0039](0039-update-can-refuse-a-reopen.md) and
[ADR 0041](0041-a-call-can-require-the-exact-id.md) solve the same kind of
race in the same way: only the call that takes the lock can check the state
that it writes to.

A person who types `done` names one subtask and reads the records of both
closes at once. The default therefore stays.

## Consequences

- A front end that ticks subtasks must pass the input. A call without it
  completes the task without a question.
- The second call holds no memory of the first. When another writer adds a
  subtask between the two, the second call closes the named subtask alone.
- A subtask that repeats and has subtasks of its own still opens again
  without them, and no refusal says so. The top-level task stays open.
- A task that completes with open tasks below a closed subtask still loses
  them. The count in the error includes them.
