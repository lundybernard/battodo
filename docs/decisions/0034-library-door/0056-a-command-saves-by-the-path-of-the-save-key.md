# 0056 — A command saves by the path of the save key

Status: Accepted
Date: 2026-12-29

## Context

A user of vim types a command that saves the form and goes up one page. The save
key of a form does the same, with several measures around it: a refusal names
what the form lacks, a save after a question waits for the user to read it, and
a second save confirms the close of a last subtask.

A command differs from the key in one point. It is plain text, so a text for
another window can hold it. The save key is not a text. One form closes a task
without another change
([ADR 0052](0052-a-task-closes-by-a-form.md)), and there one stray command is
enough.

## Decision

**A command that saves sends the form by the path of the save key, and keeps
each measure of it.** The form with a change is sent. So is a form that needs no
change, such as the one that closes a task. Each other form without a change
goes up one page and writes nothing.

In the form that closes a task, the command asks for one more `enter` in two
cases, and its line then names the task and the outcome:

- a letter that did nothing came soon before the command
- the outcome is a scratch, and the user changed nothing else

The letters of the command itself do not count.

## Options considered

### The path of the save key, with a question in two cases (chosen)

- one place writes, so a new measure of the save covers the command too [pro]
- a close by a command runs at its first `enter` after a move or a rest [pro]
- a scratch by a command, with no other change, always takes a second `enter`
  [con]

### The path of the save key alone

- a command never asks more than the key [pro]
- a typed line that opens the form and holds a command closes a task [con]

### A question before each save by a command

- one rule without cases [pro]
- the user answers it at each close, also after a clear command [con]

## Rationale

No time tells a wanted command from the same text in the wrong window. The
letters before it do: such a text rarely starts with the key that opens the
form. A scratch with no other change gets the question each time, because a
scratched subtask does not come back.

The line shows the question behind the command, so the user answers it where
the eyes are. An `enter` that the user holds is no answer.

## Consequences

- A command that asks once more takes the question of a last subtask off the
  form. The next save then asks that question again.
- A command that saved a form does not count as a stray text in the next form.
  A command that ran nothing, or that left a form without a save, still counts
  ([ADR 0055](0055-a-save-drops-an-open-command.md)).
- A key right after the `enter` stops the command, as it stops a save key. The
  message row says so, unless that key goes back, quits, or opens the line
  again.
