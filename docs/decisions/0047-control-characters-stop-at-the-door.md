# 0047 — Control characters stop at the door and at the output

Status: Accepted
Date: 2026-12-26

## Context

A terminal acts on a control character instead of a display of it. A list
does not need one: a title, a tag, a note and a line of a description are
readable text. btodo refused only a line break, because a line break ends
a task line. Each other control character went into the list and into the
journal, and each text output printed it again.

The terminal UI replaced such a character on its screen. The CLI did not,
so the two front ends showed one task in two ways.

A journal is a permanent record. It can hold such a character from before
this decision, and a list file that a person edits can hold one too.

## Decision

**The library refuses a control character in each text that a caller
supplies.** The refusal covers C0, U+007F and C1, the tab included. A
description keeps the line feed between its lines. A refusal names the
field, and prints no such character itself. The refusal of a free text also
names the kind of the character.

**A write checks only the texts that its call names.** A stored text stays
as it is, and a change of another field of its task still works. The new
record of that change holds the stored text too. btodo rewrites no record.

A stored line break is the exception, and this decision does not change it.
A line feed in a title ends the task line there. The id and the fields then
stand on the next line, so the id does not find the task. With a carriage
return, the list file reads as edited, so btodo refuses each write in the
source.

The script that imports the lists of a source, one time, does not pass the
door. It records each text as the list file holds it.

**Each text output shows a stored control character as `�`.** One filter
serves both front ends. It covers each view, each receipt, and each error
and warning of the CLI. A message that puts a text in quotes shows an
escape instead, such as `\x1b`.

**The JSON output and the list files stay exact.** A JSON string holds a
control character as an escape.

A formatting character that is no control character, such as a direction
mark or a joiner, stays valid input, because some scripts need it. The
filter decides how a screen shows it.

## Options considered

### Refuse at the door, and filter the text output (chosen)

- no supplied text brings a control character into a record [pro]
- an old record stays readable and harmless on a screen [pro]
- two places hold a rule for the same characters [con]

### Refuse at the door only

- the output needs no filter [pro]
- an old record, a list file and a quoted path still reach the terminal
  [con]

### Filter the output only

- each input stays valid [pro]
- the journal keeps text that no output can show [con]
- a reader of the list files gets the characters unfiltered [con]

### Remove the characters from the input

- a paste with a stray tab succeeds [pro]
- the record differs from the text that the caller gave, and nothing says
  so [con]

## Rationale

The door is the one place that each write of each front end passes, so one
check covers them all. It cannot cover what a source already holds. The
output is the one place where a control character does harm, so the filter
stands there.

btodo refuses other text that a list cannot hold, and never repairs it. A
control character gets the same treatment: the caller sees what is wrong
and decides what the text says.

The filter stands where the lines of an output are built, not around the
whole output. Only that code knows where its lines end, so a line feed
inside a stored value shows as a mark and starts no line of its own. That
code is a presenter, or the refusal that lists one candidate per line.

## Consequences

- A text that is pasted with a tab needs an edit before a write takes it. The
  box for a description in the terminal UI makes that edit: it sends spaces
  for each tab.
- A form of the terminal UI does not refuse a pasted U+000B, U+000C, U+001C to
  U+001E or U+0085. Each of them ends a line, so it becomes a line break in
  the box for a description. In a field of one line it becomes a space, or
  nothing at the end of the paste, as a line feed does.
- A title with a stored control character fails if the same title is
  supplied again. The title changes only to a text without one.
- The text output is for a screen. A program reads the JSON output, because
  the filter also replaces the characters that show nothing, and leaves out
  the joiner of an emoji.
- A new text presenter, and a new message of the CLI, goes through the
  filter.
