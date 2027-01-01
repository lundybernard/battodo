# 0057 — A command with a `!` drops without a question

Status: Accepted
Date: 2026-12-29

## Context

A form with a change refuses the commands that go up one page and that quit. The
user who wants to lose the change needs a way to say so. The keys ask a question
here: a second `escape`, or a second key that quits, drops the change.

## Decision

**A command that ends in `!` drops the change of the form, and asks nothing.**
The refusal of the command without the `!` names it. Each of them has the guard
on its `enter` ([ADR 0054](0054-the-enter-of-a-quit-command-has-a-guard.md)), and
a key right after the `enter` stops it.

> Amended 2026-12-29: `:q` and `:q!` quit the program on every screen, and the
> commands that only go up one page are gone. The owner expects `:q` to leave
> the program, as the key that quits does. A second `escape` still drops the
> change and goes up one page.

## Options considered

### A command of its own, without a question (chosen)

- the `!` is the answer already, as in vim [pro]
- the user learns it from the refusal, at the time of need [pro]
- a typed command in the wrong form drops its texts at once [con]

### The same command a second time

- no second name to learn [pro]
- a user who repeats a refused command drops the change by accident [con]

### A question after the command

- it protects the texts of the form once more [pro]
- the user answers twice: by the `!`, and by the question [con]

## Rationale

The user types the `!` only to drop something, so a question repeats what the
command says. The stored task does not change, so the loss is at most the texts
that the user typed in one form.

## Consequences

- The command drops only the form that shows, because no other screen opens
  above a form. A later screen above a form has to close alone.
- A form takes no command while its write runs, so no such command can seem to
  take a save back.
- On a page, there is nothing to drop, so the command does the same as the one
  without the `!`.
