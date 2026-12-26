# 0039 — An update can refuse a reopen

Status: Accepted
Date: 2026-12-24

## Context

An update of a closed task reopens it
([ADR 0025](../0025-reopen-by-update.md)). That fits a command: the caller
names a closed task and wants it back. It does not fit a form. A form stays
open for minutes, and an agent can close the task in that time. When the
user then saves a new title, the task comes back, and nobody asked for
that.

The library already keeps the two writes apart as `Task.update` and
`Task.reopen`. `update_item` picks one of them, and the caller has no say.

## Decision

**`update_item` takes an input that turns the reopen off. With it, the
selector is an exact id, and the update refuses unless an open task has
that id.** The check runs under the lock of the source, on the same read as
the write.

A selector otherwise falls back to a part of a title. The id of a closed
task can stand in the title of an open one, such as a follow-up. The
fallback would then write the edit to that task.

The default stays the rule of ADR 0025, and the CLI does not set the input.

## Options considered

### An input of `update_item` (chosen)

- the check and the write share one lock, so no other program can close
  the task between them [pro]
- the CLI and its manual do not change [pro]
- the default is the riskier rule, so an edit form must remember the input
  [con]

### The front end reads the task again before it writes

- needs no change in the library [pro]
- the read stands outside the lock, so a small gap stays open [con]
- each front end repeats the check [con]

### A separate function that reopens

- each function then does one thing [pro]
- `update` of the CLI needs both, so its choice between them moves above
  the door, outside the lock [con]

## Rationale

Only the holder of the lock can answer whether the task is still open. The
question thus belongs into the call that takes the lock.

The refusal is a `SelectionError`, the type that a write gives for a task
that is not open. The form knows that it opened the task, so it can say that
the task was closed in the meantime. The library does not need a second kind
of refusal for that.

## Consequences

- ADR 0025 stands unchanged for the CLI.
- A front end that offers a reopen calls the same function without the
  input. That call keeps the fallback: where an open title quotes the id,
  it changes that task and reopens nothing.
- A caller that sets the input must hold the id of the task. A task without
  an id takes no such update.
- The input guards an update alone. A close of a repeating task that
  another program completed first still closes the next occurrence. A guard
  for it is decided with the first milestone of the terminal UI.
