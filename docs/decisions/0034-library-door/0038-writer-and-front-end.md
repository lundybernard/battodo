# 0038 — A record names its writer and its front end

Status: Accepted
Date: 2026-12-24

## Context

Each journal record names an actor, and btodo writes the constant `agent`
there. The value was true while an agent was the only user of the CLI. A
terminal UI brings people who write, and an agent can use either front
end. The journal is permanent and becomes the only source of the history
([ADR 0009](../0008-journal-authority/0009-journal-becomes-authoritative.md)),
so a fact that a record leaves out is lost.

## Decision

**Each new record holds two separate facts: who wrote it, in `actor`, and
which front end wrote it, in `front_end`.**

- `actor` is the user name of the account that runs the process. A
  configuration value replaces it.
- `front_end` is `cli` or `tui`. The front end sets it in code. The user
  cannot configure it.

Records that exist keep their value `agent`, and the journal is not
rewritten. A record without `front_end` is older than this decision, or
comes from a tool that is no front end. The key is additive, so
`schema_version` stays 1
([ADR 0004](../0000-project-bootstrap/0004-storage-architecture.md)).

`actor` and `front_end` are labels that the writing program supplies. Any
program that can write the journal can set or change them. They do not
prove who wrote a record. No rule of btodo grants, refuses, merges or
orders anything by them.

A reader of the two fields follows one rule:

- An absent, wrongly typed or badly formed value reads as "not recorded".
- An unknown `front_end` reads as unknown. The reader does not refuse or
  skip the record for it.
- A text form replaces control characters, direction marks, and line and
  paragraph separators. A JSON form keeps the ASCII escapes of
  `json.dumps`.
- A terminal UI passes the value as plain content, never as a string that
  the UI library reads as markup.

## Options considered

### Two fields (chosen)

- each fact answers its own question, and neither implies the other [pro]
- the name of an account enters a permanent record by default [con]

### Keep a constant

- needs no change, and records nothing personal [pro]
- the journal cannot tell two writers apart, and no later change can
  recover the difference [con]

### One field that mixes both facts

- the envelope keeps its shape [pro]
- a value such as `agent` or `tui` answers one question and leaves the
  other open, because an agent can use the UI and a person the CLI [con]
- a combined value such as `<account name>/tui` needs a parser and an
  escape rule [con]

## Rationale

The writer and the tool vary independently, so one field cannot hold both.
The default must be right without a setup step, because a wrong record
stays wrong. The account is the one name that the system knows. The
configuration value serves a person who does not want that name in a
shared file, and an agent that runs under the account of a person.

A front end states its own name in code, because the value is a fact about
the program. A setting could contradict it.

## Consequences

- A shared journal shows the account name of each writer, unless the writer
  sets another name. The manual says so.
- A test that compares records sets the name of the actor. No account name
  enters the repository.
- `agent` in a record without `front_end` says nothing about who wrote it.
- A third front end adds its name to the set of values.
- No command shows either field yet. The first one that does carries the
  tests of the rule for a reader.
- A name that no record can hold stops every write. A later version can
  widen the set of characters, but it cannot change old records.

## Amendment — 2026-12-26

The fifth Consequences bullet no longer holds. The history page of the
terminal UI shows both fields at the end of the headline of each event. It
follows the rule for a reader above. An old record shows `agent`, which
says nothing about who wrote it.
