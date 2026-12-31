# 0065 — A note takes a day

Status: Accepted
Date: 2026-12-31

## Context

A user can record a note days after the event that it reports. The user
knows the day of that event. The journal dates a note by the time of its
write, and `note` takes no day
([ADR 0023](0019-event-attributes/0023-note-event.md)). `history` then
shows the note at the wrong place among the other entries of the task.

`done` and `update` take a day
([ADR 0063](0063-update-takes-a-day.md)). The payload field `date` holds
the day of any kind of entry, and each reader of a day takes it already
([ADR 0064](0064-one-field-for-the-day-of-an-entry.md)).

## Decision

**`note` takes `--date`, the day that the note is for.** The day goes into
the payload field `date` of the note's event, and `history` dates the
entry by it. A note without `--date` writes no such field, and its entry
keeps the local day of the write.

The reader that checks the day of `update --date` and of `done --date`
checks this one too. `note` thus accepts a day in the future, and a day
before the add of the task.

The day changes nothing else. The note still changes no task state, and
the time of the write still orders the journal.

## Options considered

### A day on `note` (chosen)

- a remark that comes late stands at its day in `history`, and it stays a
  note [pro]
- each verb that records a fact on an open task takes the day in the same
  way [pro]
- one more option on `note` [con]

### Only `update` takes a day

- one verb records each late fact, and `note` stays as it is [pro]
- the time of the write dates each note, and the user cannot give a wrong
  day [pro]
- `history` shows a late note under the day of the write [con]
- a late remark goes on an update that changes nothing, so the kind of the
  entry says "change" where the user made a note [con]

## Rationale

The day that an entry is for and the kind of the entry are two facts. A
rule that ties them makes the user choose the wrong kind to record the
right day. ADR 0064 gives each kind of entry one place for its day, so a
day on `note` adds an input and no new form of a record.

ADR 0023 left the day out because the journal dates each event. That
holds for a note that the user writes at once. It does not hold for a
note that comes late.

## Consequences

- A change of state still goes on an `update`, and a remark on a `note`.
  The day does not decide between them.
- The top entry of `history` can be a note for a future day.
- btodo accepts a mistyped day that reads as a date, and the journal
  keeps it.
- A btodo from before ADR 0064 ignores `date` and shows the day of the
  write.
