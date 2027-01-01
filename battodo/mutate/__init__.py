"""The writes to a todo list, one object each (ADR 0004, ADR 0005).

A write object derives the new text of one list and the journal events
that record it. Its `write` method reads every value first, then writes
the events, the completed-log records and the list. After an import of the
lists, btodo generates each list file from the journal (ADR 0009). The
document performs every line edit.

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

`ListCreation` makes a list with no task. `ListUpdate` changes the title
or the parked mark of a list, and keeps each task.

A write to an existing task is built on a `TaskReference`, such as a
`battodo.task.Task`, so it edits the lists as that object read them.

The package re-exports the names of its modules that production code
outside it reads. A test outside the package imports any other name from
the module that defines it. A write to a list that no file carries raises
the `ListError` of `battodo.lists`.
"""

from .addition import Addition, SubtaskAddition
from .annotation import Annotation
from .backfill import Backfill
from .completion import Completion, LastSubtask
from .list_creation import ListCreation
from .list_update import ListUpdate
from .reopen import Reopen
from .update import Update
