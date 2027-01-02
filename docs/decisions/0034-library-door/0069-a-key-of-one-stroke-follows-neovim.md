# 0069 — A key of one stroke follows Neovim

Status: Accepted
Date: 2027-01-02

## Context

A later front end can show the same lists inside Neovim. There, some letters of
the terminal UI already have a meaning that a user needs: `i` starts an insert,
`r` replaces a character, and `J` joins two lines. In the terminal UI, `i` opens
the history of a task, `r` reads the source again, and `J` and `K` scroll a long
message at the top of a page. In a form, `ctrl+down` and `ctrl+up` scroll that
message, because a letter can be text there.

A user of both front ends then learns two keys for one action.

## Decision

**Where a front end in Neovim cannot keep a key of one stroke, the terminal UI
replaces it by the key that Neovim uses for the nearest action.**

- `K` opens the history of a task. In Neovim, it looks up the thing under the
  cursor.
- `ctrl+l` reads the source again, and so does the command `:e`. In Neovim,
  `ctrl+l` draws the screen again, and `:e` reads the file again.
- `ctrl+down` and `ctrl+up` scroll the long message on a page too. Neovim has no
  such message, so here the key of a form decides.

On a page, `i`, `r` and `J` do nothing. The command `:e` acts on a page. In a
form and in the help, it says that it does nothing there.

## Options considered

### The new key replaces the old one (chosen)

- the help shows one key for each of these actions [pro]
- `i`, `r` and `J` are free for a later use [pro]
- a user must learn new keys, and `K` gets another meaning [con]

### The new key stands beside the old one

- a user who knows `i`, `r` or `J` loses nothing [pro]
- the help shows two keys for one action [con]
- the old letter stays taken, and a front end in Neovim still cannot offer
  it [con]

## Rationale

A change of a key costs less before a second front end exists than after it. A
user who still presses an old key writes nothing: `i`, `r` and `J` do nothing,
and `K` on a task opens a page that only shows.

`ctrl+e` and `ctrl+y` scroll the text in Neovim, but the long message does not
take them. In a text field, `ctrl+e` goes to the end of the line, and in a form,
`ctrl+y` is the redo.

## Consequences

- `i`, `r` and `J` are free on every page. On a line of a form, `i` still starts
  the edit, as an insert does in Neovim.
- This ADR does not judge the other letters of a page.
- The line of the keys shows `^l Read again` and `K Info`.
- Some terminals send the plain arrow for `ctrl+down` and `ctrl+up`, and there
  the key moves the cursor and the message does not scroll.
- Two questions stay open. One is which key scrolls the long message if
  `ctrl+down` does not suit, for example because a terminal or a desktop takes
  it. The other is which key opens the history of a subtask. `I` stays for it,
  although `I` starts an insert in Neovim too.
