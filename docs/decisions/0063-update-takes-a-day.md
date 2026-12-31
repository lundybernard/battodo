# 0063 — update takes a day, and records attributes alone

Status: Accepted
Date: 2026-12-31

## Context

An order or a prescription moves through states, such as "ordered" and
"processing". A user records such a state as an attribute
([ADR 0020](0019-event-attributes/0020-event-attribute-map.md)). Some
changes reach the journal days after they happen, and the user knows the
day (issue #532).

Only `done` takes a day. `history` dates each other event by the time of
the write. `update` also refuses a call that carries only attributes, so
the state goes on a note, and a note takes no day
([ADR 0023](0019-event-attributes/0023-note-event.md)).

## Decision

**`update` takes `--date`, the day that its change is for, and it accepts
attributes alone.** The day goes into the payload field `date`, which
holds the day of any entry
([ADR 0064](0064-one-field-for-the-day-of-an-entry.md)), and `history`
dates the entry by it. An update without `--date` writes no such field,
and its entry keeps the local day of the write.

One reader checks the day of `update --date` and of `done --date`. The
two options thus accept the same days: a day in the future, and a day
before another event of the task. A reopen can take a day before the day
of its close. The order of the writes decides the state of the task, and
the day does not.

An update that carries attributes writes its event also where the task
keeps each value. An update with no change and no attributes still
refuses.

## Options considered

### The day and the attributes on `update` (chosen)

- one option dates each change of state that is not a close, a reopen
  included [pro]
- any attribute can name a state, with no change of the task format [pro]
- a `TaskUpdated` can hold an empty delta [con]
- `show` and `view` do not print the state [con]

### A status field on the task

- `show` and `view` can print the state [pro]
- the format of the task line, each reader of it and the repeat of a task
  change [con]
- the states that the journal already holds as attributes stay outside
  the field [con]

### A day on `note`

- the smallest change, and each recorded state keeps one event type [pro]
- a reopen is a change of state that only `update` writes, and it stays
  without a day [con]
- a note says that the task did not change [con]

## Rationale

`history` lists three kinds of change: a close, a reopen, and an event
with attributes. `done` dates the first. A day on `update` covers the
other two with one option, and a day on `note` leaves out the reopen.

A state that changes is a fact about the task even where no field holds
it, so an update is the event that fits it. A status field gives more, at
a much higher cost, and it can follow later: it needs the same day.

## Consequences

- A reader that rebuilds a task from its deltas meets an empty delta, and
  applies nothing.
- A state recorded before this decision stands on a `TaskAnnotated`, and a
  later one on a `TaskUpdated`. A reader of a state reads the attribute,
  not the event type.
- `history` still lists an update of an open task only where it carries
  attributes. A dated change of a field alone keeps its day in the
  journal and has no entry.
- btodo accepts a mistyped day that reads as a date, and the journal
  keeps it.
- An older btodo ignores `date` and shows the day of the write.
- `note` still takes no day.

## Amendment — 2026-12-31

[ADR 0065](0065-note-takes-a-day.md) gives `note` a day too, so the last
consequence does not hold. A change of state still goes on an `update`.
