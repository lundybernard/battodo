# 0017 — Property objects as the module design

Status: Accepted
Date: 2026-09-04

## Context

The package carries two module styles. `task.py`, `selection.py`,
`completed.py`, `conf.py` and `view/render.py` are objects: the
constructor stores the inputs, property steps derive state,
and methods write. `mutate.py`, `item.py`, `parser.py`, `journal.py`
and half of `view/selection.py` thread state through loose functions
instead.

The split is chronological, not designed. The procedural modules were
written first, and the object modules that followed were not
retrofitted onto them. The cost is visible in each:

- `mutate.py` is 853 lines. Its completion path threads nine locals
  through one function, and two of its helpers take mutable state as an
  argument.
- `item.py` passes one dict through six functions.
- `parser.py` parses in a 47-line loop with a hand-kept stack and a
  flag.
- `journal.py` is a class with no property chain, and its append path
  re-implements the read path's parse inline.
- `view/selection.py` keeps eight module functions beside three
  objects, and one function duplicates a class in `view/render.py`.

Issue #32 records the cost to the tests: a bare function gets a test
class holding a single method, so the suite carries one container per
function and mocks every call across the seam.

## Decision

**Every module that loads, parses, or transforms state in steps is a
property-based object.** The constructor stores its inputs and does no
work. Each property derives one step from the step before it, so the
steps form a property chain. A step is a `cached_property` when
performance or the nature of the value, such as one random draw or one
file read, requires a single read. Writes are methods.

**An object that holds values builds no output form.** Each output form
is a view object of its own, which reads the value object through its
attributes: one view lays it out as text, another as JSON.

**A write object derives with properties and writes with one method.**
Each write operation is an object that derives the new text of one list
and the journal events that record it. Its properties stay free of side
effects, and its `write` method writes what they derive. The `lib`
entry point composes the object and calls `write`.

**Pure computation stays as functions.** A function that computes a
value from its arguments and holds nothing keeps its shape. A fact
derived from the data of one object becomes a property of that object.

`lib.py` keeps the boundary functions the user interfaces call. The
layering the CLI depends on
([ADR 0003](../0000-project-bootstrap/0003-argparse-bat-cli-pattern.md))
does not change.

## Options

### Option 1 — Convert the stateful modules, keep pure functions (chosen)

- [pro] The pattern applies where it pays: input/output and multi-step
  derivation
- [pro] Each converted module gains one test class with one method per
  member, which is the class pattern the suite already uses
- [pro] Leaves the smallest surface to convert, so the parity brackets
  stay reviewable
- [con] Two shapes still coexist, so the rule has to be stated rather
  than read off the tree

### Option 2 — Convert every module, pure computation included

- [pro] One shape everywhere, nothing to explain
- [con] A rank computation over a task and a date gains no state to
  cache; the object is a wrapper with one property
- [con] Its callers re-derive the value cheaply and independently, so
  caching would tie them together for no gain

### Option 3 — Leave the mixed style, convert opportunistically

- [pro] No dedicated work; each module converts when it is next touched
- [pro] No parity risk taken on modules nobody is changing
- [con] Has been the standing position, and the procedural modules grew
  during it
- [con] Opportunistic conversion has no parity bracket, so it trades a
  contained risk for a diffuse one

## Rationale

The property pattern earns its place on work that has steps: something
is read, something is derived from it, something is derived from that.
Naming each step as a property makes the sequence inspectable, lets a
test assert one step, and stops the intermediate values from becoming
locals that only the whole function can see. Every module in Option 1's
scope has that shape today, written as locals instead.

A value object that builds its own output forms hands each consumer
one dict of everything it holds, whatever that consumer reads. A view
per form depends on the value object's attributes instead: each form
reads only what it lays out, and a new form adds a class, not a member
on the value object. The review of #77 set this rule.

A write object reads every value before it writes anything, so a
refused write leaves the files as they were. Every write passes its
values to one shared sequence, so each reaches the list, the log and
the journal in the same order.

Pure computation has no steps to name. Wrapping it buys a container and
costs a construction at every call site. Option 2 would apply the
pattern to satisfy consistency rather than to fix anything, and
consistency is not the reason the pattern was adopted.

Option 3 is the position that produced the current state. The
procedural modules are not stable legacy; they are where the work
happens, and their shape is what makes each change expensive.

## Consequences

- `mutate.py` becomes one command object per write operation, and each
  writes what it derives when its `lib` entry point calls it. `item.py`
  becomes a value object with a text view and a JSON view. The
  completed digest and the view move their JSON forms to views of
  their own; their value objects still build the table cells.
  `parser.py` gains a document object that owns the byte-identity
  contract. `journal.py` gains a property chain and one parse path. The
  functions in `view/selection.py` fold into the objects beside them,
  and the duplicated row builder merges into the render class.
- `rank.py` and `repeat.py` do not change.
- Object names are domain nouns chosen per slice, not fixed here.
- Every converted module carries a parity oracle for the length of its
  slice, so the refactor costs a test suite that is written to be
  deleted.
- The unit suites restructure as each module converts: one class per
  subject, one method per member. That is a large test diff riding
  beside each conversion.
- A future module has a rule to apply rather than a precedent to pick:
  steps mean an object, a computed value means a function.

## Amendment — 2026-10-17

The text forms of the view and the completed digest are view objects
too, so `Row` and `Record` hold values only. `RowView` lays one row of
a selection out as the cells of a table line, and `RecordView` lays out
one record of a digest. Both pages lay their cells out through one
shared `Table`, which takes the column alignment and the count of
held-back rows as inputs. This amendment supersedes the words "their
value objects still build the table cells" in the first Consequence
(#86, #87).

## Amendment — 2026-12-16

The words "one write object per write operation" supersede the words
"one command object per write operation" in the first Consequence.
"Command" also names a CLI subcommand in this project, and the Decision
already says "write object".

## Amendment — 2026-12-23

A write to a task that a selector names is a verb of `Task`:
`add_subtask`, `annotate`, `complete`, `update` or `reopen`. The verb
builds the write object, calls its `write`, and returns the object. The
`lib` entry point calls the verb, and reads its answer from the object
that comes back. A write object reads its task through a protocol, so
`Task` imports the write objects and no write object imports `Task`.

Each caller then names the task and the change. The write object, and
the call that writes it, stay behind the verb. A verb that returned an
unwritten object would leave the write to each caller:
`task.complete()` would complete nothing.

The amendment supersedes two texts for these writes: "The `lib` entry
point composes the object and calls `write`" in the Decision, and "when
its `lib` entry point calls it" in the first Consequence (#144).

Among the steps that stay in `lib`:

- `lib` reads the attributes, so that their refusal comes before the
  refusals of the date and of the selector.
- `lib` turns the texts of an update into one edit, which either verb
  takes.
- `lib` composes the backfill of add dates, which names no task.

Two boundaries of the verbs:

- **`Task.reopen` opens a closed task, and `Task.update` does not.** A
  caller of `Task.update` thus never opens a closed task by accident.
  `lib.update_item` picks the verb. The command `update` still reopens a
  closed task from its journal record, as
  [ADR 0025](../0025-reopen-by-update.md) decides: the split into two
  verbs is below the command.
- **The add of a new top-level task stays in `lib.add_item`.** No `Task`
  exists before the add, so no `Task` can carry the verb.

A caller builds a new `Task` for each write. A `Task` reads its
selection once, so a second verb on the same `Task` does not see what
the first one wrote, and can drop it from the list file without an
error.
