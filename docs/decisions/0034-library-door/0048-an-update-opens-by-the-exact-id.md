# 0048 — An update opens a closed task by its exact id

Status: Accepted
Date: 2026-12-26

## Context

An update with the id of a closed task opens the task again
([ADR 0025](../0025-reopen-by-update.md)). Its selector is an id, or else a
part of a title. The title of another task can hold the id, and the update
then changes or opens that task.

[ADR 0041](0041-a-call-can-require-the-exact-id.md) gives the other calls on
one task an input that requires the exact id. It leaves `update_item` out,
because `reopen=False` means the same there. But `reopen=False` refuses each
closed task, so a front end that opens one has no exact call.

An exact id is not always enough. A line that someone copies by hand keeps the
id of the first one. Two closed lines then answer to one id, and the update
opens the first that it finds.

## Decision

**`update_item` takes `exact_id`. With it, the selector is the whole id of the
task, open or closed, and the update refuses an id that more than one closed
line holds.**

- An open task with the id changes, and a closed one opens. No title counts.
- The count takes in each list of the source, at every depth, also below a
  closed top-level task. A closed task that comes back from its record counts
  as a line too.
- The record of a closed top-level task counts too: a line in it with the id is
  a closed line. A task's own record, or that of the top-level task above it,
  is no second line, unless a list holds a ticked copy of that top-level task
  with the subtask.
- A reopen also opens each closed task above the one that it names. The same
  count holds for the id of each of these, in the lists only: a ticked group in
  another record does not count.
- The check runs under the lock of the source, on the same read as the write.
  A refusal is a `SelectionError`, and nothing is written.

Without the input, an update keeps the rule of ADR 0025. The command line
leaves the input out.

## Options considered

### An exact id that names one line (chosen)

- a front end never opens another task in place of the one that it named [pro]
- the check stands with the write, for every front end [pro]
- the user must give one of the lines another id by hand before a reopen [con]

### Compare in the front end alone

- the library keeps its signature [pro]
- a front end sees the closed lines below open tasks only, so the library can
  still take another one [con]

### Open the first of several lines

- no reopen refuses because of a copied line [pro]
- the journal then holds the reopen of a task that nobody named [con]

## Rationale

The library alone sees every line that an id can name, so it must refuse. A
refusal costs the user one edit of a list, and a wrong reopen can stay unseen.

## Consequences

- One copied line stops the reopen of both, until their ids differ.
- If both closed lines stand only in records, the user first reopens one of
  those top-level tasks, then changes the id there. The other line then opens.
- The line that gets the new id has no way back by the reopen of that id,
  because no closed task in the journal has the new id.
- A ticked line whose twin stands in a record is refused, although the page
  shows one line. An example is a step of a closed task that a person pasted
  below another open task. The case needs a line that a person typed or pasted.
  The owner can ask for a narrower count.
- With `with_subtasks`, the ids of the closed tasks below the named one are
  not counted. The reopen finds them by their place, not by their id.
