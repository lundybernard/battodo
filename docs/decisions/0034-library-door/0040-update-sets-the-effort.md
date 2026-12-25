# 0040 — Update sets the effort of a task

Status: Proposed
Date: 2026-12-24

## Context

`LOE` holds the level of effort of a task. An add writes it, and no update
changes it: [ADR 0028](../0028-update-repeat.md) kept `--loe` out of
`update` as a separate feature. An estimate is the field that a user
corrects most naturally, once the work has begun. The only way today is to
scratch the task and add it again, which splits its history across two
ids.

An edit form makes the gap visible. It would show every field of the task,
and one of them would not accept a change.

## Decision

**`update` sets and changes the effort of a task, at any depth.** The
library takes it as it takes every other field, and the CLI gains `--loe`.
The value follows the rule of the add, and a value that the task holds is
no change. `None` clears the field, the clear token of ADR 0028.

## Options considered

### The effort is a field of `update` (chosen)

- the task keeps its id and its history [pro]
- the add already checks the value, so no new rule appears [pro]
- the CLI gains an option in a refactor that otherwise changes none [con]

### The effort stays fixed after the add

- needs no change [pro]
- a form shows a field that it cannot change, and a wrong estimate stays
  wrong [con]

### Only the terminal UI changes the effort

- the CLI stays exactly as it is [pro]
- an agent that uses the CLI cannot correct what a person can [con]

## Rationale

The gap has no reason of its own. It stood because nobody needed the field
in `update`. The two front ends share one library, so a field that one can
edit is a field that both can edit.

## Consequences

- `update` accepts every field that an add accepts.
- A reopen takes the effort too, as it takes every other field of `update`.
- A user can remove a wrong estimate, not only replace it.
- The manual loses its note that `update` has no option for `LOE`.
