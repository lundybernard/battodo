# 0034 — Library door

**The decision this group names: `battodo.lib` is the one door to the
library, and every front end is a presenter of what comes through it.**
The CLI is the first front end. A terminal UI is the second one, and it
must not copy a rule of the CLI or parse its output.

The components decide what passes through the door in each direction: the
objects of a read, the result of a write, the refusals, and the two facts
that a front end adds to a journal record. Two more extend `update` for an
edit form, two say which task an id names, and one lets a front end ask
before a last subtask completes its task. Five decide when the terminal UI
writes a tick, when it asks first, when it opens an edit or another form, and
how it opens a ticked subtask again. One more closes a task by a form, one
lets Enter open that form for an update, one takes keys from Neovim, and two
hold for the commands that a user types.

Branch: `library-door-adr` — Refs: #203 (the prototype of the terminal UI)

## Planning docs

| File | Purpose |
| ---- | ------- |
| [REQUIREMENTS.md](REQUIREMENTS.md) | Testable acceptance criteria |
| [PLAN.md](PLAN.md) | Signatures, names, and the pull requests |

## Component ADRs

| # | Title | Status |
| - | ----- | ------ |
| [0035](0035-one-door-returns-objects.md) | One door returns objects | Accepted |
| [0036](0036-a-write-returns-a-receipt.md) | A write returns a receipt | Accepted |
| [0037](0037-one-base-class-for-refusals.md) | One refusal base class | Accepted |
| [0038](0038-writer-and-front-end.md) | Writer and front end | Accepted |
| [0039](0039-update-can-refuse-a-reopen.md) | Update can refuse a reopen | Accepted |
| [0040](0040-update-sets-the-effort.md) | Update sets the effort | Accepted |
| [0041](0041-a-call-can-require-the-exact-id.md) | A call can require the exact id | Accepted |
| [0043](0043-a-close-can-refuse-the-last-subtask.md) | A close can refuse the last subtask | Accepted |
| [0044](0044-a-tick-needs-a-cursor-key-before-it.md) | A tick needs a cursor key before it | Accepted |
| [0045](0045-the-last-tick-asks-first.md) | The last tick asks first | Accepted |
| [0046](0046-an-edit-waits-after-text.md) | An edit waits after text | Accepted |
| [0048](0048-an-update-opens-by-the-exact-id.md) | An update opens a closed task by its exact id | Accepted |
| [0049](0049-a-space-on-a-ticked-line-asks.md) | A space on a ticked line asks | Accepted |
| [0051](0051-a-key-that-opens-a-form-does-not-wait.md) | A key that opens a form does not wait | Accepted |
| [0052](0052-a-task-closes-by-a-form.md) | A task closes by a form | Accepted |
| [0053](0053-the-command-line-never-has-the-focus.md) | The command line never has the focus | Accepted |
| [0054](0054-the-enter-of-a-quit-command-has-a-guard.md) | The Enter of a quit command has a guard | Accepted |
| [0055](0055-a-save-drops-an-open-command.md) | A save drops an open command | Accepted |
| [0056](0056-a-command-saves-by-the-path-of-the-save-key.md) | A command saves by the path of the save key | Accepted |
| [0057](0057-a-command-with-a-mark-drops-without-a-question.md) | A command with a `!` drops without a question | Accepted |
| [0058](0058-a-form-can-stay-open-after-a-save.md) | A form can stay open after a save | Accepted |
| [0062](0062-a-form-keeps-the-keys-of-its-write.md) | A form keeps the keys of its write | Accepted |
| [0066](0066-the-day-of-the-form-dates-an-update.md) | The day of the form dates an update too | Accepted |
| [0067](0067-enter-updates-a-task.md) | Enter updates a task | Accepted |
| [0068](0068-no-enter-allows-a-tick.md) | No Enter allows a tick | Accepted |
| [0069](0069-a-key-of-one-stroke-follows-neovim.md) | A key of one stroke follows Neovim | Accepted |
