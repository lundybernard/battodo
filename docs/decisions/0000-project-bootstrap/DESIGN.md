# BatTodo — Implementation design

> Author: lundybernard
> Date: 2026-08-10
> Branch: `docs-adr-status`

The specification behind the bootstrap ADRs. Division of labour in this
directory:

| File | Answers |
| ---- | ------- |
| ADRs [0001](0001-bootstrap-from-project-template.md)–[0006](0006-parked-lists.md) | What was decided, and why that option |
| **DESIGN.md** | How the decided design actually works |

Where a fact lives here, the ADRs link to it rather than restate it.

## Item grammar extensions

BatTodo's files are a superset of `~/todo/SCHEMA.md`'s item grammar.
Three additions, each optional — absent is always legal:

| Field | Introduced by | Written by |
| ----- | ------------- | ---------- |
| `[ID:xxxxxx]` | [ADR 0004](0004-storage-architecture.md) | by `add` at creation; otherwise lazily, on first mediated mutation |
| `[ADDED:YYYY-MM-DD]` | [ADR 0005](0005-computed-rank.md) | once, by `add` or `btodo backfill` |
| `<!-- battodo:parked -->` | [ADR 0006](0006-parked-lists.md) | by `list <list> update --parked yes`; by hand before the import; file-level |

## Parser

### Verbatim line retention

The round-trip guarantee (parse → serialize is byte-identical for any
valid file) is met by keeping each source line verbatim on the parsed
node and using *that* string as the serialization source. Mutations
perform targeted substring replacement on the raw line; nothing is
rebuilt from parsed fields.

Rebuilding is not an option. Field order varies line to line in the live
data — `[P:95] [BUMPED:…] [LOE:8] [TAGS:…]` sits next to
`[P:33] [BUMPED:…] [DUE:…] [LOE:1]` — so any canonical-order serializer
would rewrite every line it touched, and every rewritten line is a
Syncthing conflict waiting to happen on a file a human also edits.

### Two distinct discriminators — do not conflate them

The parser makes two different three-way distinctions, on two different
signals. Reconciling them would be a bug:

| Distinction | Signal present |
| ----------- | ------ |
| note / continuation line **vs** subtask | a `- [ ]` / `- [x]` checkbox |
| subtask **vs** checklist item | at least one `[FIELD:…]` |

> Amended 2026-12-22 by [ADR 0030](../0030-every-child-is-a-subtask.md):
> the second distinction is gone. A child line with a checkbox is a
> subtask, with or without fields. The first distinction stands.

Indent width is *not* the first discriminator, though it correlates:
notes and continuation lines are indented 6 spaces and subtasks 2. A
6-space-indented line carrying a checkbox is still a subtask.

### Lazy `[ID:…]` injection

Lines parse with or without an ID. On injection the field is appended at
the end of the existing field list, leaving every other field in its
original position — the minimum edit consistent with the round-trip
guarantee.

### List discovery

A markdown file is a todo list if it contains a `## Open` heading.
`discover_lists` returns every such file, including ones marked parked;
only `Selection.shows` filters those out.

A line inside fenced code is an example, not a heading. A fence opens
on a run of three or more backticks or tildes. Only a line that holds
nothing but a run of the same character, at least as long, closes it.
`TodoDocument.open_headings` applies this rule.

> Amended 2026-12-24 by
> [ADR 0009](../0008-journal-authority/0009-journal-becomes-authoritative.md):
> once the journal holds a `ListImported` event, `TodoSource.lists` gives
> each list from the replay of the journal, and no file makes a list.
> `TodoSource.file_lists` applies the rule above. It serves a source with
> no import, and the import script. `SourceReplay` compares each file with
> the replay, and each command that reads lists prints its warnings.

## Adding a task

`btodo add <list> <title>` files one new top-level task, and
`--parent <selector>` files it as a subtask of the task the selector
names. Checklist items stay hand-edited, and cannot be a parent
either: they carry no field, so the `[ID:]` a command would stamp
promotes them to subtasks.

> Amended 2026-12-22 by [ADR 0030](../0030-every-child-is-a-subtask.md):
> a child with no field is a subtask and can be a parent. `add --parent`
> stamps its `[ID:]`.
> Amended 2026-12-24 by [ADR 0032](../0032-commands-by-task-and-list.md):
> the lines are `list <list> add <title>` and `task <selector> add <title>`.
> A subtask names no list, so no parent is in another one.

**Which file.** `<list>` is a filename stem resolved against
`discover_lists`, so parked lists are valid targets: parking opts a file
out of *views*, not out of being written to. A stem matching nothing is
an error naming the resolved directory and the stems that do exist.
`add` never creates a list — a typo that spawned `wrk.md` would hide the
task rather than file it. Inferring the category from the title
(SCHEMA.md's heuristics) is deferred; the list is always explicit.

> Amended 2026-12-22: `TodoSource.named` resolves `<list>`, and it reaches
> parked lists too.

**Where in the file.** As the last entry of the `## Open` section, after
the previous item's own notes and children, with every other line kept
verbatim. `parser.append_open` is the primitive that does it: `set_field`
only edits lines that already exist.

**Where a subtask goes.** Last in its parent's block, after the
parent's notes, children and theirs, indented one level deeper —
SCHEMA.md fixes a level at two spaces. `--parent` resolves through
`find_task`, the same selector every other command takes, and the
parent must live in the named list. The child is stamped `[ID:]` but
not `[ADDED:]`: rank reads the add date, and only a top-level task is
ranked. `P` and `REPEAT` are refused on a child — SCHEMA.md gives a
subtask no `P`, and only the root task is rescheduled, so either one
would be written and never read.

> Amended 2026-10-13 by [ADR 0029](../0029-subtask-repeat.md): a
> subtask takes `REPEAT`, and its completion reschedules it in place.
> Only `P` is refused on a child.

**Which fields.** Only the ones the user supplied, in SCHEMA.md's own
order — `P`, `LOE`, `DUE`, `REPEAT`, `TAGS`. Nothing is defaulted: an
absent `P` already reads as 0 in the parser, so writing `[P:0]` would be
the same statement with a false provenance. Two fields are always
stamped — `[ADDED:today]` in the user's local day, since ADR 0005
computes rank from it, and `[ID:]`, because a task btodo itself created
has no reason to wait for the lazy injection hand-written ones get.

> Amended 2026-12-22 by [ADR 0005](0005-computed-rank.md): an absent `P`
> reads as the neutral multiplier 1, and `[P:0]` parks the task at rank 0.

**What is checked.** `DUE` must be an ISO date, and is written back
normalised: `date.fromisoformat` accepts more spellings on newer
interpreters, and a line's meaning must not depend on which one wrote
it. `REPEAT` must be a spec `repeat.py` can schedule. `LOE` must be one
of 1, 2, 3, 5, 8. `P` must be a whole number — the parser calls `int()`
on it, so an unreadable one breaks every view of that file. `TAGS` is
free-form and cannot be wrong. Validation runs before anything is
written, so a rejected add leaves both the file and the journal
untouched.

## Reading and updating one item

`btodo show <selector>` and `btodo update <selector>` resolve their
selector with `find_task`, the lookup `done` and `scratch` already use:
an `[ID:]`, or a case-insensitive part of a title, matching exactly one
*open* task. A completed task is out of reach of both.

> Amended 2026-10-13 by [ADR 0027](../0027-scratch-through-done.md):
> `scratch` is `done --scratch`. Amended 2026-10-12 by
> [ADR 0025](../0025-reopen-by-update.md): when no open task matches,
> `update` reaches a closed task in the journal and reopens it.
> Amended 2026-12-24 by [ADR 0032](../0032-commands-by-task-and-list.md):
> the lines are `task <selector> show` and `task <selector> update`.

**What `show` publishes.** Derived values, not stored ones: `P` reads as
the 0–5 multiplier and a rank accompanies it, so one task reads the same
here as in a `view` row. `subtasks` is the nested list of children, done
ones included, where a view row carries only their count. `show`
publishes the description lines
([ADR 0021](../0019-event-attributes/0021-task-description-field.md)),
but not yet the notes that `note` events record. `--format json`
serializes the document `--format text` lays out.

**What `update` writes.** The fields named on the command line — `P`,
`DUE`, `TAGS` — and, with `--title`, the text before the first field.
The rest of the line, and every other line, stays verbatim. `LOE` and
`REPEAT` are deferred: a changed `REPEAT` reschedules the task on its
next completion, which is a decision of its own.

> Amended 2026-10-13 by [ADR 0028](../0028-update-repeat.md): `update`
> writes `REPEAT` too, and `None` clears it; `LOE` stays deferred.
> Amended 2026-10-14 by ADR 0028: a value the task holds is no change.
> [ADR 0040](../0034-library-door/0040-update-sets-the-effort.md) decides
> the update of `LOE`.

**Subtasks, but not checklist items.** `update` reaches a child at any
depth and edits it where it stands. A checklist item is refused: a
field written to a fieldless child promotes it to a subtask (the
discriminator above), and the `[ID:]` its event stream needs would
promote it silently. `P` and `REPEAT` are refused on a child, as they
are on `add --parent`.

> Amended 2026-10-13 by [ADR 0029](../0029-subtask-repeat.md): a child
> takes `REPEAT`. Only `P` is refused on a child.
> Amended 2026-12-22 by [ADR 0030](../0030-every-child-is-a-subtask.md):
> `update` accepts a child with no field and stamps its `[ID:]`.

## Digesting the completed log

`btodo completed [today|week|month]` reports what was finished in one
period. `completed.md` is append-only and carries no `## Open` heading,
so list discovery steps over it and the list parser never reaches it.
The digest reads it on its own terms: `DATE | CATEGORY | STATUS |
TITLE`, split on the first three separators, so a separator inside a
title stays in the title.

**What a period covers.** `today` is the local day. `week` is seven
days, today included. `month` reaches back to the first of the month.
Every period ends today, and the period is an optional positional that
defaults to the week.

**What counts.** DONE records only: a SCRATCHED record reports an
abandonment, not work done. A line whose four fields or whose date
cannot be read is skipped rather than raised on — the log is
hand-edited, and its own header comments carry placeholder dates.

**What a record shows.** The date, and the title with its
`Parent > Child` ancestry intact and its `[FIELD:]` markup removed.
Categories group in the order a view shows them; records sort by date
rather than by their position in the file, which follows the order they
were appended in only while nobody edits the log by hand.

**A missing log is an error.** Pointed at a directory with no
`completed.md`, an empty digest would read as "nothing done" — the same
reasoning that makes a missing source directory an error.

> Amended 2026-12-24 by
> [ADR 0031](../0031-history-file-marks-a-source.md): a directory with no
> history file is an error in each command that reads the lists or the
> history, and the error names `btodo init`.

## Journal

One log per source directory: `<source_dir>/.journal/log.jsonl`, JSONL,
one event per line.

### Envelope

Adopted from OpenFrameKeeper's envelope (OFK ADR 0002) so the two
projects share one event vocabulary:

| Field | Value |
| ----- | ----- |
| `seq` | 1-based; equals the line number |
| `event_id` | uuid4 |
| `stream_id` | `task/<id>` |
| `stream_seq` | per-stream counter |
| `type` | see below |
| `schema_version` | `1` |
| `occurred_at` / `recorded_at` | timestamps |
| `metadata` | `actor` (the writer), `front_end` (`cli` \| `tui`), `source_file`; see [ADR 0038](../0034-library-door/0038-writer-and-front-end.md) |
| `payload` | field deltas **plus a full task snapshot** |

Event types: `TaskAdded`, `TaskUpdated`, `TaskCompleted`,
`TaskScratched`, `TaskAnnotated` (a note,
[0019 DESIGN](../0019-event-attributes/DESIGN.md#note-event)). (`TaskBumped`
was emitted by the retired `bump` command; readers must still tolerate
the type — see ADR 0005.)

Two types belong to a list, on the stream `list/<id>`. `ListImported`
holds the full state of one list: its name, its header and footer lines,
and its tasks. A new list is such a record with no task. `ListUpdated`
holds the name of the list in `snapshot`, and a `delta` with the old and
the new value of `title`, `parked`, or both. The replay writes them into
the header of the list, sets the parked state, and keeps each task.

The delta contract: `delta` lists every field the mutation wrote to the
markdown, each as `[before, after]` — bookkeeping stamps (`ID`, `ADDED`)
included, so a reverse-applier can undo any event by restoring the
`before` values with no per-command knowledge. `backfill`'s events
predate this ruling and omit `ID` from their deltas; readers must
tolerate them.

### `TaskAdded` payloads

Two writers emit `TaskAdded`, with deliberately different payloads. Both
are `schema_version` 1 and both are permanent; a reader tells them apart
by the `backfilled` key.

`backfill` stamps a field on a task that already existed, so its delta
carries `ADDED` alone, its snapshot is the *pre*-state, and
`"backfilled": true` marks the date as the migration's rather than an
observed fact.

`add` creates the task, so there is no pre-state to describe. Its delta
carries every field written to the line — the supplied ones plus `ADDED`
and `ID` — each as `[null, value]`, and its snapshot is the *post*-state,
read back from the line as written. `backfilled` is absent. A title
never appears in an `add` delta; the snapshot is where it lives.

```json
{
  "type": "TaskAdded",
  "stream_id": "task/3usdig",
  "metadata": {
    "actor": "a-writer",
    "front_end": "cli",
    "source_file": "chores.md"
  },
  "payload": {
    "delta": {
      "P": [null, "4"],
      "LOE": [null, "2"],
      "DUE": [null, "2026-09-01"],
      "TAGS": [null, "yard,summer"],
      "ADDED": [null, "2026-08-11"],
      "ID": [null, "3usdig"]
    },
    "snapshot": {
      "title": "Water the tomatoes",
      "done": false,
      "fields": {
        "P": "4",
        "LOE": "2",
        "DUE": "2026-09-01",
        "TAGS": "yard,summer",
        "ADDED": "2026-08-11",
        "ID": "3usdig"
      }
    }
  }
}
```

Envelope fields not shown are as tabled above.

### `TaskUpdated` payloads

`update` edits a task that already exists, so its snapshot is the
*pre*-state and its delta carries every value it overwrote as
`[before, after]`. A field the line did not have reads as
`[null, value]`, and a lazily injected `[ID:]` rides along like any
other stamp. A rename adds a `title` key, a pseudo-key on the same
footing as `TaskCompleted`'s `done` and `TaskScratched`'s `removed`: a
title is not a field, but a reverse-applier needs the text it replaced.
When the target is a subtask, the payload also carries `ancestry`, the
`Parent > Child` path of titles to it.

> Amended 2026-12-31 by
> [ADR 0064](../0064-one-field-for-the-day-of-an-entry.md): an update
> with a given day also carries `date`, that day in ISO form.

An id stamped on a task that had none, such as the parent of a new
subtask, is a `TaskUpdated` on the stream of the new id, with the delta
`{"ID": [null, id]}`
([ADR 0014](../0014-subtask-journal-events.md)).

Omitted from OFK's envelope: the hash chain, which
[ADR 0011](../0008-journal-authority/0011-union-merge-and-no-hash-chain.md)
drops, and the `correlation_id` / `commit_len` / `commit_index`
commit-boundary machinery. A command can append several events, such as
a completion cascade, and nothing marks them as one commit, so a partial
write goes undetected. The commit-boundary fields are additive, and do
not need a `schema_version` bump.

### Durability and concurrency

- Appended with `O_APPEND` under an advisory `flock`, `fsync` on write
  (OFK's durability rules 1–2).
- A command writes its events first, in one write with one `fsync`, then
  the completed log, then the lists. The events share one `recorded_at`,
  and their `occurred_at` values rise. Before an import of the lists,
  `backfill` makes one such write for each list.
- After an import, btodo generates each list file from the journal
  (ADR 0009). A list file that fails is a warning, because the journal
  holds the change.
- A write that fails cuts the journal and the log back to their old size.
  A crash can leave some whole lines and one cut line.
- Syncthing conflict files are accepted as manual cleanup. No merge
  logic.
- Per-device log splitting is retired
  ([ADR 0011](../0008-journal-authority/0011-union-merge-and-no-hash-chain.md)):
  union merge replaces it when the journal becomes authoritative.

## Rank

The formula and the legacy-`P` fold table are in
[ADR 0005](0005-computed-rank.md); they are the decision. The due-date
factor is in [ADR 0026](../0026-due-date-factor.md). What follows is the
behaviour around them.

### The formula in words

An item starts at its multiplier and gains a full multiplier's worth for
every month it waits (up to two months). Its due date then scales the
whole: by half while the date is a month or more away, by one a week
before it, by two on the day, and by up to four when it is two weeks
late.

### Unparseable dates

A missing or unparseable `ADDED` contributes 0 to its term. A missing or
unparseable `DUE` gives a due-date factor of 1. This is a hard
robustness rule, not a convenience: `van-trip-prep-template.md` carries
literal `[DUE:YYYY-MM-DD]` placeholder text, and placeholder text must
never change an outcome, let alone raise.

### Backfilling `ADDED`

`btodo backfill` walks every discovered list — parked ones included —
and stamps `[ADDED:today]` on every open top-level task that lacks one,
appending a `TaskAdded` event carrying `"backfilled": true`.

It is the repurposed `bump` command: the same walk and the same journal
discipline, run once instead of daily. Run against `sandbox/todo` in
development; the live `~/todo/` is the owner's call.

## Parked lists

The journal state of a list holds its parked state as a field
([ADR 0042](../0042-parked-state-of-a-list-is-a-field.md)). The import sets
the field from the header and the footer: a line that holds a comment which
starts with `battodo:parked` parks the list, as `<!-- battodo:parked -->` and
`<!-- battodo:parked: later -->` do. After that, only a `ListUpdated` record
with `parked` in its `delta` changes the field. The same edit writes or
removes `<!-- battodo:parked -->` in the lines around the tasks.

A source with no import has no field. The comment then parks the list on any
line that belongs to no task under `## Open`: in the header, below `## Done`,
or on a line of its own between two tasks. The text of a task under `## Open`
never parks a list.

`backlog.md` is the case that motivated it. `van-trip-prep-template.md`
is the obvious second candidate — a template that has been appearing in
views as though it were a category. Neither live file is edited by this
project; parking it is the owner's call.
