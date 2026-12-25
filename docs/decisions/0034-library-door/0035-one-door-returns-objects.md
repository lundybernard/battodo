# 0035 — One door returns objects

Status: Proposed
Date: 2026-12-24

## Context

`battodo.lib` is the boundary that every UI imports, and each of its
functions returns finished output. That fits the CLI, which prints the
text. A terminal UI needs values: an id to act on, a date to compare, a
list of subtasks to move a cursor over.

The values exist. `Selection`, `Item`, `TaskHistory` and `Digest` hold
them, and a presenter reads each one
([ADR 0017](../0016-property-refactor/0017-property-objects-module-design.md)).
`lib` calls the presenter itself, so the object never leaves the library.

Some rules also stand where a second front end cannot reach them. The CLI
decides which warning belongs to which command. The table of the view
decides when a date reads `OVERDUE`. Nothing refuses a blank title. A
second front end would copy the first two, and add the third on its own.

## Decision

**`battodo.lib` is the single API for every front end. A read returns the
view object, and the front end chooses the presenter.** The text table and
the JSON form are presenters that the CLI calls. A terminal UI reads the
same objects and lays out its own screens.

An object leaves the door only after the door has read everything that can
refuse. A front end thus meets a refusal at the call, not later while it
draws.

The door also gains the reads that no command has: every list with its
tasks, parked and empty lists included, and the closed tasks.
[PLAN.md](PLAN.md) holds the signatures.

## Options considered

### The door returns the view objects (chosen)

- both front ends read one set of values, so they cannot disagree [pro]
- the presenters exist, and they already read only these objects [pro]
- the attributes of the view objects become a contract with each front
  end [con]
- every caller of a read changes [con]

### The terminal UI parses the JSON text

- the library does not change, and the prototype works this way [pro]
- the JSON is a contract already [pro]
- each value takes a trip through text: the priority arrives as the folded
  multiplier, and a date as a string [con]
- the UI writes a second set of classes for the parsed values, and copies
  the rules that the JSON leaves out, such as the due label [con]

### The terminal UI imports the domain objects directly

- needs no change in `lib` [pro]
- the UI then takes the lock, checks the inputs, and orders the refusals
  itself, as `lib` does for the CLI [con]
- each internal rename breaks a front end [con]

## Rationale

The library already separates values from layout. The one step that joins
them again is the presenter call inside `lib`, so the refactor moves that
call and leaves the rest in place.

The JSON form serves an agent that reads output of a process. A UI in the
same process gains nothing from the text, and pays for it with a parser and
a second model. The prototype shows the cost: its own due label no longer
agrees with the rank of the view.

Direct imports would make the boundary a convention. A single door can be
tested: one test reads the imports of each front end.

## Consequences

- `lib` imports no presenter. The configured output format is a matter of
  the CLI alone.
- The view objects are lazy. The door reads the refusing values before it
  returns, and a new view object needs the same care.
- A front end that shows two objects from two calls can see two states of
  the source. One object answers from one snapshot, as before.
- A rule that both front ends need stands below the door: the choice of the
  warnings for a call, the refusal of a blank title, and the label of a due
  date. A front end keeps its input, its layout and its words.
- The refusal of a blank title reaches the CLI too, which accepts one on
  `main`. [PLAN.md](PLAN.md#decided-points) names the commands.
- [ADR 0003](../0000-project-bootstrap/0003-argparse-bat-cli-pattern.md)
  stands: the CLI parses, calls the door, and prints.
