# 0062 — A form keeps the keys of its write

Status: Accepted
Date: 2026-12-29

## Context

`:w` keeps the form open
([ADR 0058](0058-a-form-can-stay-open-after-a-save.md)). A user of vim types on
at once, also while the write runs. The form dropped these keys and said so.
The user then had to wait for the line, and to type the keys again.

A key that acts late can do harm. Its meaning depends on what the form shows at
its turn: a letter is a text in a field, and a command on a line. A write can be
refused, or have a message that the user must read first. And a text that a
terminal pastes as single keys must not run as commands.

## Decision

**The form keeps the keys that come while the write of `:w` runs, and does them
after it, one by one, by the path of a new key.** Each key keeps the time at
which it came, and the guards of the form read that time, not the time of its
turn.

The keys act only while their meaning is sure. From the first doubt on, none of
them acts, and the message row says so. A doubt is:

- a write that is refused, or that has a message;
- a field that shows another text than the user left there;
- a move of the focus during the write, a click on the bottom row, or a paste;
- keys as close as those of a paste, too many keys, or a key that waited too
  long;
- a question that one of the keys raises, or a key that closes the help.

A key that quits waits its turn behind the other keys. The form gives no kept
key to another screen. If the form closes first, the keys that are left do
nothing, and the page says so, but not for a repeat of the key that closed the
form. The user can type on until the page shows, so a page ticks nothing and
opens no form that changes a task until a short pause after the last such key,
also after a repeat.

## Options considered

### Do the keys in the form, one at a time (chosen)

- The guards of a typed key hold for a kept one. [pro]
- Texts and commands stay in the order of the user. [pro]
- The last step, where a field types the letter, exists a second time, and a
  test must compare both. [con]

### Drop the keys, and say so

- No key acts late. [pro]
- The user types everything again. [con]

### Give the keys to the screen that shows after the write

- No key is lost, as in vim. [pro]
- A letter for a text can start an action of a page. [con]

### Send the keys to the program again

- The last step has no second form. [pro]
- The program gives each key to the widget that has the focus at that moment,
  so a key can reach the wrong field. [con]

## Rationale

The user asks for what vim does, and vim does the keys in their order. A page
differs from vim here: one letter on it opens the form that closes a task. So
the keys stay with the form that the user saw when they were typed.

One lost key changes the meaning of each key behind it. So a doubt ends the
whole list, and the form does not leave out a single key.

## Consequences

- A quit behind other keys no longer ends the program if the list is cut. The
  user reads the line, and quits again.
- A user who types very fast can lose the keys of a write, because two close
  keys look like a paste.
- A write that takes long makes the user type more keys behind it, and these
  keys then end the list more often.
- A new action of a form that asks a question must end the list too.
