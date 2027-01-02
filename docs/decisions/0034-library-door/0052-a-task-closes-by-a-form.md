# 0052 — A task closes by a form

Status: Accepted
Date: 2026-12-28

> **Changed in part**, 2026-12-28. The guard has a wait of its own: a save
> within 2 seconds after a letter that did nothing asks for the save key once
> more. A user can type a text for another window and then press the save key,
> and one letter of the text opens the form. The key that opens the form is no
> such letter, so the common close still takes two keys. The words "with no
> wait of its own" below no longer hold.
>
> **Changed in part**, 2026-12-28. A subtask closes by this form too. A `D` on
> its line opens the form, and so does a `space`, unless the key table switches
> the quick tick on. The sentence "The tick of a last subtask and the reopen
> of a ticked one keep their questions" holds for the quick tick and for the
> reopen. In the form, a second save confirms the close of a last subtask.
>
> **Changed in part**, 2027-01-01. The day is that of a close, an update or a
> note ([ADR 0066](0066-the-day-of-the-form-dates-an-update.md)). The sentence
> "The form also holds the day of the close" below names only the first.
>
> **Changed in part**, 2027-01-01. Enter opens the form too, and shows the state
> that keeps the task open ([ADR 0067](0067-enter-updates-a-task.md)). This
> state is the first choice. The words "The two keys" and "The third outcome"
> below no longer hold.

## Context

On the page of a task, one key completes the task and another one scratches it.
Each key opens a question, and one more key answers it. A close from the page
always counts for the day of the write, and it holds no note.

The library can do more. A close can count for another day, and it can hold a
note and details. A task can also stay open and get a new schedule or a note.
A user who wants one of these leaves the terminal UI for the command line.

The question is a guard against a line that a user types into the wrong window.
A form has a stronger guard, because only the key of a save writes it, and no
typed line holds this key.

## Decision

**A task of a page closes by a form.** The two keys open the same form at their
first press. One shows the completion as the chosen outcome, and the other one
the scratch. The third outcome keeps the task open.

The form also holds the day of the close, a note, details and the schedule. One
save writes one record. A save that mixes a close with a new schedule is
refused, because the library writes these as two records.

A write of another program between the open form and the save stops the save.
The top of the page then names each shown value that changed.

The tick of a last subtask and the reopen of a ticked one keep their questions.

## Options considered

### One form (chosen)

- each end of a task and each addition to it stand on one page [pro]
- the key of the page and the key of the save complete a task, as many keys as
  the question takes [pro]
- the guard is the one of the other forms, with no wait of its own [pro]
- the page has more lines than a question [con]

### A menu, and then a form

- the menu names each outcome before the user reads a form [pro]
- the form shows only the lines of the chosen outcome [pro]
- each close costs one more page and one more key [con]
- a user who changes the outcome goes back and loses the texts [con]

### The question, with a key for more

- the question stays short for a close of today [pro]
- a close has two pages with two guards, and the user learns both [con]
- the guard of the question needs its waits, which a form does not need [con]

## Rationale

The form costs no more keys than the question for the common close, and it adds
what the question cannot hold. One page with one guard is easier to learn than
two pages with different rules.

The refusal of a mixed save is a limit of the library, not of the form. It
falls away if the library learns to write both changes as one record.

## Consequences

- A typed line can open the form, and closes nothing.
- A close from the page needs the key of a save, and no other key confirms it.
- The page of a repeating task stays open after its close, because the list
  still holds the task.
- A new outcome is a new choice on one line, not a new key.
