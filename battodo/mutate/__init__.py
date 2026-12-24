"""The writes to a todo list, one object each (ADR 0004, ADR 0005).

A write object derives the new text of one list and the journal events
that record it. Its `write` method reads every value first, then writes
the list, the completed-log records and the events, so the markdown
stays authoritative while the journal accumulates history. The document
performs every line edit.

`Addition` and `SubtaskAddition` create a task. A top-level task
lands last in the `## Open` section of a named list and carries only
the fields the caller gave it, plus the `[ADDED:]` and `[ID:]` btodo
owns. A subtask lands last in its parent's block, one level deeper:
the file states the relation by indentation, and the event names the
parent by id.

`Completion` follows SCHEMA.md's completion rules: it logs the
ancestry to `completed.md`, checks the box, removes the block once all
of it is done, and reschedules a recurring task, at any depth, instead
of closing it. A scratched `Completion` abandons a task: the block
goes, the log records it as SCRATCHED, and nothing cascades or
reschedules. `Update` sets the fields and the title it is given and
leaves the rest of the list, or moves a top-level task and its block to
another list.
`Reopen` brings a closed task back open, named by its stream in the
journal. `Annotation` records a note on a task and changes nothing in it.
`Backfill` stamps `[ADDED:]` once on every task that lacks it, and
leaves a list with nothing to stamp unwritten, so file sync sees no
change.

A write to an existing task is built on a `TaskReference`, such as a
`battodo.task.Task`, so it edits the lists as that object read them.

The package re-exports the names of its modules that outside code reads.
A write to a list that no file carries raises the `ListError` of
`battodo.lists`.
"""

from .addition import Addition, SubtaskAddition
from .annotation import Annotation
from .backfill import Backfill
from .changeset import (
    ATTRIBUTES_MARK,
    COMPLETED_LOG,
    DONE_STATUS,
    Changeset,
    CompletedLog,
    Event,
    LogEntry,
)
from .completion import Completion, CompletionLines, TaskCompletion
from .reopen import Reopen
from .update import Update
