# 0054 — The Enter of a quit command has a guard

Status: Accepted
Date: 2026-12-29

## Context

A command of the terminal UI is plain text: a `:`, a name and an `enter`. A text
for another window can hold the same characters. A terminal that marks a paste
tells the program so, and a marked paste runs nothing. Another terminal sends
the paste as single keys.

A command that goes up one page or shows the help loses nothing. A command that
ends the program is different: the terminal gives the rest of the text to the
shell, and the shell runs each line of it. The key that quits does not have this
problem, because no plain text holds it.

## Decision

**The `enter` of a command that cannot be taken back has a guard, and the row of
the command says so.** The `enter` counts only after a short pause, and only if
at least one letter came apart from the key before it. Else the command stays on
the line, and the line asks for one more `enter`.

The command that quits has the guard. The commands that go up one page and that
show the help do not have it: they run at any `enter`, as their keys do.

> Amended 2026-12-29: `:q` and `:q!` quit the program on every screen, with the
> guard, and the commands that only go up one page are gone. The owner expects
> `:q` to leave the program, as the key that quits does. The keys go back.
>
> Amended 2026-12-29: the question stands for the command as typed. A command
> that changes after the question is a new command, and its guard starts again.
> An answer to one command never runs another one.

## Options considered

### A guard on the Enter of some commands (chosen)

- the first line break of a paste never ends the program, also if the terminal
  stops for a moment before it [pro]
- a command at the speed of a user runs at its first `enter` [pro]
- a very fast command asks for one more `enter` [con]
- a paste with a second line break, after a stop, can still end the program
  [con]

### A guard on each command

- one rule for all commands [pro]
- it protects nothing where the command only changes the page [con]

### No guard

- each command runs at its first `enter` [pro]
- the lines behind a pasted command can reach the shell [con]

### A question before the program ends

- it protects against a typed line too [pro]
- the user answers one question more at each quit, and the key that quits asks
  nothing [con]

## Rationale

The time of the keys tells a paste from a user, as in a form. The forms have
this measure already, so the guard reads the same times and no second rule for
a paste exists.

No time tells a wanted command from the same text that a user types into the
wrong window. The guard does not claim to do so.

## Consequences

- A new command that writes, drops a text or quits has the guard in its row.
- The program waits for the end of a write before it quits, as for the key.
