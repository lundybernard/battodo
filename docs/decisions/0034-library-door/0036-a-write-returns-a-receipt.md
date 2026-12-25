# 0036 — A write returns a receipt

Status: Accepted
Date: 2026-12-24

## Context

A write of `battodo.lib` returns the lines that the CLI prints. The id of
a new task stands inside such a line, and the next due date of a repeating
task stands nowhere: the caller reads the task again.

A write can also succeed with a warning. The journal holds the change, and
a list file could not follow. The library prints that warning to stderr.
A full-screen terminal UI owns the terminal, so its user never sees that
line.

## Decision

**A write returns a receipt: the task after the write, its id, the lines
and the file that it wrote, and the warnings of that write.** The door reads
the task under the same lock as the write. It is absent when the task is no
longer open, and the id is still there. A write to a list returns a receipt
without a task.

**A failure of that read is a warning, and no error.** The write is done, so
the receipt has no task, and its warning says not to repeat the change.

**Nothing below the door prints.** The front end shows the warnings of the
receipt. The CLI prints them to stderr, as the library does on `main`.

The receipt holds only what the write caused. The state of the source, such
as a list file that differs from the journal, stays a read of its own,
because a front end shows it also when nobody writes.

## Options considered

### A receipt (chosen)

- the front end gets the id, the next date and the warnings as values
  [pro]
- one more read of the source per write, under the lock [con]

### Return the write object

- `Task` returns one already, so no new class is needed [pro]
- its values derive from the state before the write, and it holds no
  repeated task with its new date [con]
- it can write a second time, so it is no safe thing to hand out [con]

### Keep the text, and let the UI capture stderr

- needs no change in the library [pro]
- the UI reads ids out of prose, and a change of wording breaks it [con]
- the capture of a stream is global, and writes run beside the screen [con]

### Send the warnings to the logger

- the standard library carries them [pro]
- the default level hides them, and a log line has no link to the write
  that caused it [con]

## Rationale

A write has an outcome, and the outcome has parts. Text serves one reader
of those parts. A receipt serves every reader, and the CLI builds its lines
from it.

The warning matters most of all outcomes: it tells the user not to repeat
a change that the journal holds. It must reach the caller on the same path
as the success that it qualifies.

The read under the lock makes the task in the receipt the result of this
write. A read after the lock can show the change of another program.

## Consequences

- A front end can keep the cursor on a new task, and show the next date of
  a repeating one, without a second call.
- A front end can name a task that it closed, such as to read its history.
  A close gives a task without an id a new one, and no line of the receipt
  holds it.
- The task in a receipt is found by its id. A selector would fall back to
  a part of a title.
- Before an import, two open tasks of one list can have the same id. The
  receipt then holds the first one, also when the write changed or closed
  the other one. The import refuses such a list.
- A new write below the door returns its warnings. A test refuses a print
  there.
- A write that refuses returns no receipt. It changed nothing, so it has no
  warning of its own.
