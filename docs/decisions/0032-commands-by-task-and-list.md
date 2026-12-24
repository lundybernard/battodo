# 0032 — The commands stand under the task or the list they act on

Status: Accepted
Date: 2026-12-24

## Context

Each command of btodo was a word of the program: `show`, `history`,
`update`, `done`, `note`, `add`. Five of them took the same first
argument, a selector, and each declared it again. `add` took a list, and
with `--parent` a task in that list too, so one command named two objects
that could disagree.

A command line also did not show which object it changes. That matters to
an agent, which composes a line from the manual and does not see the
screen that a person sees.

## Decision

**The command line names the object first, and then the verb.** There are
two nouns:

- `btodo task <selector> <verb>` acts on one task. Its verbs are `show`,
  `history`, `update`, `done`, `note`, and `add`, which adds a subtask.
- `btodo list <list> add` adds a task to one list.

A command that acts on the whole source, or on none, keeps its place at
the top: `view`, `completed`, `backfill`, `init`, and `skill`.

**The old forms go at once, with no alias.** An old line is a usage
error. It exits 2 and writes nothing.

**A noun with no verb is a usage error too.**

## Options considered

### Two nouns, and no alias (chosen)

- the selector stands in one place, so each verb declares only its own
  arguments [pro]
- a subtask names its parent alone, and its list follows from it [pro]
- one grammar to learn, to document, and to test [pro]
- each script and each agent skill that calls btodo changes once [con]

### Two nouns, with the old forms as aliases

- an old script continues to work [pro]
- two grammars stay in the help, the manual, and the tests [con]
- the word `add` keeps its two meanings [con]

### Flat commands, with the shared arguments in one parser

- no line changes [pro]
- the repeat moves out of the code and stays in the grammar [con]
- a new verb still takes a word of the program [con]

## Rationale

The same argument on five commands shows that they belong to one object.
The tree states that object one time. btodo has few callers, and each of
them can change in one step, so an alias costs more than it saves: it
keeps the grammar that this decision removes.

A usage error is the safe answer to an old line. The parser refuses it
before btodo reads a list.

## Consequences

- One wrong word order still parses. `task update done` is the verb
  `done` on the task that `update` names. The operating manual says so.
- A subtask cannot name a list, so a parent in another list is no error
  that a caller can make.
- A subtask takes no priority on the command line. The parser refuses the
  option, and `lib` offers no input for it.
- A way to name one source among several joins at the noun or at the
  program, not at each verb.
- A new verb belongs to a noun. A new top-level word needs a reason: it
  acts on the whole source, or on no source.
