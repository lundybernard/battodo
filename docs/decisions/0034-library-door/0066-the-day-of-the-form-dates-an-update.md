# 0066 — The day of the form dates an update too

Status: Accepted
Date: 2027-01-01

## Context

The form that closes a task can also keep it open
([ADR 0052](0052-a-task-closes-by-a-form.md)). Its field "Date" holds the day
of a close only, and a changed day stops the save of a task that stays open.

On the command line, `update` and `note` take a day
([ADR 0063](../0063-update-takes-a-day.md),
[ADR 0065](../0065-note-takes-a-day.md)). A user who records a change days
after it happened thus leaves the terminal UI.

## Decision

**The field "Date" holds the day of the record that the save writes: a close, an
update or a note.** The library checks the day, and the form adds no rule of its
own.

The record gets the day that the form shows, also if the user did not change it.
A day alone is no change, as on the command line, and the form does not save it.

## Options considered

### One field for the day of each record (chosen)

- a late update takes the same lines and keys as a late close [pro]
- a close and an update follow one rule for the day [pro]
- a user who changes the outcome keeps a day that was meant for a close [con]

### A form of its own for an update

- each form has one meaning for its day [pro]
- one more key and one more page repeat the same lines [con]

### The day as a detail, such as `shipped=2026-12-20`

- the form does not change [pro]
- the history shows the record under the day of the save [con]

## Rationale

ADR 0052 puts each end of a task and each addition to it on one page. The day is
a fact of the record, not of the close, so it belongs to each record that the
page writes. The message after the save names a day that is not today, and so
shows a day that the user did not mean.

## Consequences

- The kind of the record follows ADR 0063: details or a changed field make an
  update, and a note alone stays a note.
- A form that stays open past midnight dates an update by the day that it shows,
  as it does for a close.
- Each update from this form holds a day. An update from the edit form holds
  none.
- The history page shows each update under its day. The `history` command lists
  an update only if it has a note or details.
- A mistyped day that reads as a date is accepted.
