# 0042 — The parked state of a list is a field

Status: Accepted
Date: 2026-12-25

## Context

[ADR 0006](0000-project-bootstrap/0006-parked-lists.md) parks a list by a
marker anywhere in its file. A reader then searches the whole text of the
list for the marker, the text of each task included.

A task can speak about the marker in its title, a tag, or its description.
Its list then leaves every view, and a move of the task takes the new list
out too. `--parked no` refuses such a list, because no comment of btodo
stands there to take out.

[ADR 0009](0008-journal-authority/0009-journal-becomes-authoritative.md) makes
the journal the authority. The journal records the change of the parked state,
but its replay writes only a comment, and the readers search the text for it.

## Decision

**The journal state of a list holds the parked state as a field, and the
comment in the list file is output.**

- The import of a list sets the field one time. A line before the first task or
  after the last one parks the list when it holds a comment that starts with
  the marker. More text can follow the marker in the comment.
- After the import, only a list update that names the parked state changes the
  field. Each reader takes the state from the field.
- btodo keeps the comment in step with the field. It moves no comment to
  another line.
- A source with no import has no state. The rule for the comment then applies
  to each line of the file that belongs to no task under `## Open`.
- No text of a task under `## Open` changes the parked state of its list.

The parked state of a task and of a subtask is not part of this decision. It
follows in a later change.

## Options considered

### A field of the journal state (chosen)

- each reader has one source, and no text can imitate it [pro]
- no record changes, and no list file changes [pro]
- a task and a subtask can later take a field in the same way [pro]
- the comment and the field are two forms of one fact, and each edit must write
  both [con]

### A search of the lines that belong to no task

- the smallest change: no new state [pro]
- the state of a list still comes from the text that btodo writes for it, so
  the output stays an input [con]
- a task has no such lines, so a parked task needs a second mechanism [con]

### A search of the header alone

- a shorter rule for a person who edits the file [pro]
- a list with its comment below the tasks shows again after the upgrade [con]

## Rationale

The owner of the project wants a real field for lists, tasks and subtasks. The
journal already records the parked state as a value, so the field gives the
replay a place for it. The comment stays in the file, because a person who
opens the file must see why no view shows the list.

The import reads the footer and the longer comment too, so that a list that a
person parked stays parked.

## Consequences

- A list that only the text of a task parked is in the views again. So is a
  list whose header or footer holds the marker in any other form than a comment
  that starts with it on one line (plain words, a comment split over several
  lines, a comment in which the marker is not first). `--parked yes` parks it.
- `--parked no` still refuses a comment in another form, such as one with more
  text. That text belongs to a person, and btodo does not remove it.
- A checked line below `## Done` is a line of the footer, not a task. The
  import of a list with the comment in such a line parks the list.
- A new title writes the short comment in the title line in place of a longer
  one, and the further text of that comment goes.
- A title of a list still refuses the marker, because the title line stands in
  the header that the import reads.
- A new title puts the comment back only where the old title line held one.
  So a list whose title held the bare marker, and that an earlier record
  retitled, has a file that differs from the journal after the upgrade: the
  file keeps the comment on its title line, and the journal does not give it.
  btodo then refuses every write to that list until the person removes the file
  or takes the comment out of it. The next write makes the file again. The list
  is in the views again.
