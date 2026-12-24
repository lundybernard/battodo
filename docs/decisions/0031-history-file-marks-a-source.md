# 0031 — The history file marks a source

Status: Accepted
Date: 2026-12-24

## Context

btodo reads its lists from one configured directory, the source. Nothing
in a directory says that it is a source. A wrong path therefore looks
like a new source with nothing in it, and a view cannot say "no items"
without hiding the mistake.

A user also has no command that starts a new source. The history file
([ADR 0004](0000-project-bootstrap/0004-storage-architecture.md)) appears
with the first write, and a write needs a list that exists.

## Decision

**The history file marks a source.** A directory is initialized when it
holds one, and an empty file counts.

**`btodo init` creates the mark** in the configured directory
([ADR 0012](0008-journal-authority/0012-optional-per-project-tool.md),
amendment of 2026-12-23).

**`init` leaves lists as they are.** In a directory that holds lists, it
adds the mark, and records no event for a task.

A new source is no error. A source with events and no list stays an
error: its lists are gone.

## Options considered

### The history file (chosen)

- each source that btodo has written to has one, so nobody migrates [pro]
- the mark is the store that a source needs, not a second file that can
  disagree with it [pro]
- a copy of the lists without the hidden directory loses the mark [con]

### A marker file of its own

- it can hold a format version later [pro]
- each source in use needs a migration [con]
- a source can hold the marker and no history, or the reverse [con]

### No mark: any directory with a list is a source

- a directory of plain lists works with no command [pro]
- a new source and a wrong path look the same [con]

## Rationale

The question "is this a source?" and the question "where is its history?"
have one answer, so one file answers both. The markdown lists hold the
state, so a mark beside existing lists loses nothing. For that reason,
`init` takes neither of two other options: a refusal of a directory that
holds lists, and an import of the lists into the history by the tool.

## Consequences

- No command refuses a directory without the mark. ADR 0012 lets such a
  directory show in a view, and the first write there also creates the
  mark.
- When the journal becomes the authority, a directory that `init` marked
  beside its lists holds tasks with no event. That change decides what
  `init` does there.
- On a synchronized source, `init` on a second host before the first sync
  ends makes a second history file, which the sync reports as a conflict.

## Amendment — 2026-12-24

The owner ruled on a directory that has no history (#226).

**Each command that reads the configured directory refuses one without
the mark.** The error shows the path and names `init`, because a wrong
path is as likely as a new source. This rule replaces the first
consequence above
([ADR 0012](0008-journal-authority/0012-optional-per-project-tool.md),
amendment of 2026-12-24).
