# 0041 — A call can require the exact id

Status: Accepted
Date: 2026-12-25

> **Superseded in part** by
> [ADR 0048](0048-an-update-opens-by-the-exact-id.md), 2026-12-26. The
> sentence "`update_item` has no such input" below no longer holds:
> `update_item` takes the input too, for the reopen of a closed task.

## Context

A selector is an id, or else a part of a title. A title can hold the id of
another task, as the title of a follow-up does. When the first task closes,
no open task has its id any more. The same selector then matches the title of
the follow-up, so a second `done` with the first id completes the follow-up.
`note` and the `add` of a subtask reach it in the same way.

A front end that shows a list knows the id of each task. It never means a
part of a title. [ADR 0039](0039-update-can-refuse-a-reopen.md) gives such a
front end an exact update, and leaves the other calls as they are.

## Decision

**The id of a closed task never names an open task by its title in `done`,
`note` or `add`, and each call on one task takes an input that requires the
exact id.**

- Without the input, a write refuses the id of a closed task. No open task has
  such an id. The journal holds an event of the task, or a list holds its
  line checked off. With an event, a subtask that was open when its parent
  closed counts too, and so does a task whose line someone removed by hand.
  This is the rule of the command line. An update keeps the rule of
  [ADR 0025](../0025-reopen-by-update.md): the id of a closed task reopens
  it, unless the title of an open task holds the id. The reads keep the match
  on a title.
- With the input, a write refuses unless an open task has that id. The check
  runs under the lock of the source, on the same read as the write.
- With the input, the read of a history refuses unless a task of the journal
  has that id. A closed task has a history, so its id counts. The read of an
  item refuses unless an open task has that id, because an item is an open
  task.

Each refusal is a `SelectionError`. `update_item` has no such input, because
`reopen=False` means the same there.

## Options considered

### A rule for the command line, and an input for a front end (chosen)

- a repeated command refuses, and needs no new option [pro]
- a front end never changes or shows a task that it did not name [pro]
- two rules stand side by side, and each front end must set the input [con]

### The rule for the command line alone

- the library keeps its signatures [pro]
- a part of a title still matches, so a front end must compare the id of each
  answer, and for a write that comes too late [con]

### The input alone

- the output of the command line does not change [pro]
- a repeated `done` still completes another task [con]

## Rationale

A person types a part of a title, so the command line needs the match on
titles. A text that is the id of a known task is no such part: the writer
means that task, and the answer is that it is not open.

A front end holds the id, and a match on a title can only be wrong there.
Only the call that takes the lock can check the id for a write, as ADR 0039
states for the update.

## Consequences

- A second `done`, `note` or `add` with the id of a closed task exits 1. It
  prints that no open task has the id, also where the old text said that no
  open task matches.
- A task without an id cannot be named with the input. A front end first
  gives it one, with a note by its title, or it refuses the action.
  `backfill` gives an id only to an open top-level task that has no add date.
- The id of a task can stand in its line alone, written by hand, with no
  event of the task. When such a task leaves its list without a close of its
  own, as an open subtask does when its parent closes, its id can still match
  a title. The input refuses it.
- The input does not tell two occurrences of a repeating task apart: both
  have one id. A second close completes the next occurrence.
