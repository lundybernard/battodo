# 0064 — One field, `date`, holds the day of an entry

Status: Accepted
Date: 2026-12-31

## Context

An entry of the journal can be for another day than the day of its write.
`occurred_at` keeps the time of the write, because it is the ordering key
([ADR 0010](0008-journal-authority/0010-event-ordering-key.md)), so the
day needs a place of its own. A close writes it in the payload under
`completed_on`
([0019 DESIGN](0019-event-attributes/DESIGN.md#event-attributes)).

An update is to take a day too (issue #532), and other kinds of entry can
follow. The name `completed_on` fits a close alone.

## Decision

**The payload field `date` holds the day that an entry is for, on every
kind of entry.** It is a field of the entry and stands beside `attrs`, not
in it. Its value is a plain ISO date, such as `2026-12-22`, and it never
widens. A time gets a field of its own where one becomes necessary.

A close writes `date` in place of `completed_on`. The kind of the entry
says that it is a close, so a close writes no status attribute.

A reader takes `date` first. For a record without it, the reader takes
`completed_on`, and for a record without both, the local day of
`occurred_at`. The read of `completed_on` goes when a one-time migration
rewrites the old records.

## Options considered

### One field, `date`, in the payload (chosen)

- a reader takes the day of any entry in one way, and needs no list of
  kinds [pro]
- a kind of entry that takes a day later adds no key [pro]
- old records hold another key until the migration [con]

### One key for each kind of entry, `completed_on` and `changed_on`

- the records that exist stay as they are [pro]
- two keys hold one fact, and each reader must know both [con]
- each new kind of entry that takes a day adds a key [con]

### The day as an attribute

- the attribute map exists, and needs no new field [pro]
- the map holds what the user names, so a user's own key `date` collides
  with it [con]
- each reader of the attributes must leave the day out [con]

### A date with a time, or an epoch number

- one field holds a time too [pro]
- the user gives a day, and a time in the record is then an invention
  [con]
- a day read from an instant depends on a time zone [con]
- an epoch number does not read as a day in the journal file [con]

## Rationale

The day that an entry is for is one fact, whatever the entry records. One
name for it keeps one reader. The kind of the entry already says what
happened on that day, so the name does not repeat it.

A plain date holds exactly what the user gives. A field with one form
stays simple to read and to compare, and a separate field for a time
leaves each reader of the day as it is.

## Consequences

- Old records keep `completed_on` until the migration, and no write adds
  one. The owner of a source runs the migration one time, with
  `scripts/migrate_day_key.py`.
- A host with an older btodo reads a new close without its day: `history`,
  the list of closed tasks, and the candidate lines of a refusal that lists
  several tasks there show the local day of the write, and sort by it. Every
  host that reads the journal needs the new btodo.
- The completed log does not change: it holds the day of each close as
  before.
- An external tool that reads `payload.completed_on` must read
  `payload.date` too.
- `schema_version` stays `1`. A record without the field stays valid, and
  no reader fails on a record that holds it.
