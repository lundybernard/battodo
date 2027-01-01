# 0058 — A form can stay open after a save

Status: Accepted
Date: 2026-12-29

## Context

Each save closes its form. A user of vim also types `:w`, which writes the text
and goes on with it. The form then still shows texts that the task holds, so two
questions need an answer: what is a change from here on, and which forms have
something to go on with.

The form of an edit compares with the task as the program read it last. After a
save, that read is old: without a new one, the next save takes the first one for
the work of another writer.

## Decision

**`:w` saves by the path of the save key
([ADR 0056](0056-a-command-saves-by-the-path-of-the-save-key.md)), and the form
goes on with the task as the write left it.** The receipt of the write holds
that task ([ADR 0036](0036-a-write-returns-a-receipt.md)). "Unchanged" means
equal to the written texts, for each question before a leave and for the next
save.

A form stays only if its task is still open and is the one that the form
changes. The form of a new task, a new subtask or a new note closes, and so does
the form that closes a task, with each of its outcomes. A form also closes if
btodo cannot read the task again after the write.

The undo steps stay, unless another writer changed a field of the task
meanwhile: an undo could then bring an older text of that field back as a change
of the user. An undo after the write changes the form again, and only the next
save writes that text.

## Options considered

### Go on with the task of the receipt (chosen)

- one read under the lock of the write, so no other writer comes between [pro]
- the form shows a value as the list holds it, such as a full date [pro]
- a field can change under the eyes of the user, so the next save then waits
  one second [con]

### Compare with the texts that the user typed

- no field changes by itself [pro]
- a normalized value differs from the task, and the next save refuses [con]

### Read the task again after the write

- the form also shows a change that another writer makes right after it [pro]
- that change then passes for one that the user saw [con]

## Rationale

The receipt is the only text that the user wrote and that the list holds, so it
is the one that "saved" can mean.

The forms that close are the ones where "go on" has no meaning. A form of a new
task that stayed would offer a save that adds the task a second time, and the
form of a close has no open task to change.

The user asks for the commands of vim, and there `:w` ends no undo. The step
back is safe, because it changes the open form only: the form asks before a
leave, and a save names what it writes.

## Consequences

- A second `:w` without a new change writes nothing, and the form says so.
- A change of another writer between two saves is refused and shown, as for a
  first save.
- The program refuses a second write while one runs, and the form keeps its
  texts. No path starts one today, and the refusal holds for a later one.

  > Amended 2026-12-29: a key that comes while the write of `:w` runs does
  > nothing, unless it quits. A key right after such a key does nothing too,
  > until a short pause, and the message row says so.
  >
  > Amended 2026-12-29: the form now keeps these keys, and does them after the
  > write ([ADR 0062](0062-a-form-keeps-the-keys-of-its-write.md)).

- A new form states whether its change can go on after a write. Without that
  statement, it closes.
