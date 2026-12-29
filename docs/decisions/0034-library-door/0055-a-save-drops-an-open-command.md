# 0055 — A save drops an open command

Status: Accepted
Date: 2026-12-29

## Context

A form of the terminal UI has a command line too. Each key goes to it while it
is open ([ADR 0053](0053-the-command-line-never-has-the-focus.md)). The save
key is no key of a command: it saves from any line and from any field.

One form can close a task without another change. There, a save soon after a
letter that did nothing asks for the save key once more
([ADR 0052](0052-a-task-closes-by-a-form.md)), because the letter can belong to
a text for another window. Such a text can hold a `:`, and the command line then
takes the letters after it.

## Decision

**The save key closes an open command line, and saves the form. The keys of the
dropped command then count as letters that did nothing.** So the form that can
close a task asks for the save key once more, if the save comes soon after the
last key of the command. Each other form saves at once.

The letters of a command count each time the line closes without a run: by a
save, by an `escape`, by a click, or by a `backspace` where no letter is left. A
`:` alone holds no letter, so an `escape` right after it costs nothing.

## Options considered

### The save drops the command, and its keys count (chosen)

- the save key works everywhere in a form [pro]
- a text with a `:` in it closes no task by one save, as a text without one
  [pro]
- a user who saves in the middle of a command, or soon after an `escape` from
  one, can need a second press [con]

### The save drops the command, and its keys do not count

- the save key works everywhere in a form [pro]
- a `:` in a text for another window takes the measure of ADR 0052 away [con]

### The command line takes the save key too

- no save can follow a letter of a command [pro]
- the save key does nothing, and the user must close the line first [con]

## Rationale

A letter in a field has an effect: the save writes it. A letter of a command
that never runs has none, so it is the same as a letter on a line that does
nothing. One measure then covers both.

## Consequences

- An `enter` that ends a command counts too, also one that runs the command.

  > Amended 2026-12-29 by
  > [ADR 0056](0056-a-command-saves-by-the-path-of-the-save-key.md): the one
  > that saved a form does not count.

- The question of a last subtask stays while the user types a command. A save
  that asks once more takes it off the form, as after any other letter.
- A command that saves needs its own answer to this measure.
