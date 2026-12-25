# 0037 — One base class for refusals

Status: Proposed
Date: 2026-12-24

## Context

btodo refuses an input before it writes anything. The refusals have no
common type: some are plain `ValueError`, five classes derive from
`Exception`, and a held lock is a `TimeoutError`. The CLI does not mind,
because it prints every exception and exits 1. A terminal UI that does the
same hides its own defects, and one that lists the types misses the next
new one.

Some messages also speak the language of the CLI, such as `--list moves a
top-level task`. A user of a form has no `--list`.

## Decision

**Every refusal is a `RefusalError`, so a front end catches one type.**
The classes that exist stay, and derive from it.

**A refusal names the field that it refuses, as data. The message names no
CLI option and no CLI command, and each front end words its own option or
key.** Where a message on `main` tells the user which command to run, the
refusal has a class of its own with the values of that message. The CLI
words the remedy from them.

An error of the disk is no refusal. A failed write stays an `OSError`,
because btodo did not decline the change: it tried, and the system failed.

## Options considered

### One base class, and the field as data (chosen)

- one `except` clause covers each refusal, and a defect still surfaces
  [pro]
- a form can mark the field that is wrong [pro]
- every place that refuses changes its type [con]

### The door exports a tuple of the types

- `except` takes a tuple, so no class changes [pro]
- plain `ValueError` stays in it, and that type also marks a defect
  [con]
- nothing names the field [con]

### The terminal UI translates the messages that name an option

- the library does not change [pro]
- the translation matches on text, so a new wording passes through
  unseen [con]

## Rationale

A refusal is part of the contract of the door: the caller did something
that the library declines, and nothing changed. A defect is not. One base
class states that difference in the type, where a front end can act on it.

The field and the wording separate for the same reason as the values and
the layout ([ADR 0035](0035-one-door-returns-objects.md)). The library
knows which input is wrong. Only the front end knows whether the user typed
an option or filled in a form.

## Consequences

- A new refusal raises `RefusalError` or a class below it. A plain
  `ValueError` from a call of the door is a defect.
- The CLI keeps its hints: it owns the words for the refusals that need an
  option or a command.
- A few messages change for every front end, because they speak of "the
  command". The pull request lists each one.
- The CLI still turns every exception into a line and an exit code. Only
  its wording of a refusal depends on the type.
