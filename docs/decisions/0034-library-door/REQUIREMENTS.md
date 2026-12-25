# Library door — Requirements

> Author: lundybernard
> Date: 2026-12-24
> Branch: library-door-adr
> Refs: #203

## Purpose

A second front end, a terminal UI, comes next. `battodo.lib` serves one
front end today: it returns finished text, a write prints its warnings to
stderr, and a refusal can name a CLI option. These are the acceptance
criteria of a refactor that makes `battodo.lib` serve both front ends.

"The door" is `battodo.lib`. "Below the door" is every module of the
package that is no front end.

## Method

The build is a test-driven refactor. The tests of `tests/cli/` that compare
output, files and exit codes are the oracle: they pass on `main` before the
first change, and they pass unchanged after each pull request, except for
the changes that R9 allows.

`tests/cli/command_input_cli_test.py` is the one file of seam tests: it
pins how a command calls the library. It is no part of the oracle, although
some of its tests compare output and files too. It follows the seam in each
pull request, and
[PLAN.md](PLAN.md#the-importers-of-the-text-functions) lists its changes.

## Requirements

### R1 — One door

A front end imports the door, the presenters, and the start-up wiring
(configuration, display strings, logging), and no other module of the
package. No function of the door returns laid-out text, except
`get_manual`, which returns a document.

### R2 — A read is complete when it returns

A read of the door returns an object that raises no refusal afterwards.
Every file read and every refusal happens inside the call.

### R3 — The missing reads

The door gives:

- the name of every list, parked and empty ones included;
- the tasks of a parked list;
- each closed task with its id.

### R4 — The result of a write

A write that changes a task or a list returns an object with the warnings
of that write. A write that names one task also gives the task as it
stands after the write, or says that the task is no longer open. No module
below the door writes to stdout or stderr.

### R5 — One type for a refusal

Every refusal that a call of the door raises is a `RefusalError`. A
refusal of one input or of one configuration item names it as data. No
message from below the door names a CLI option or a CLI command.

### R6 — Who and which front end

Each journal record that the door writes holds the name of the writer and
the name of the front end, in two fields. A configuration value replaces
the default name of the writer. No record that exists changes, and every
read gives the same answer on an old record as before.

### R7 — Update

`update` sets the effort of an open task, of a subtask, and of a task that
it reopens. A caller can ask that an update of a closed task refuses. The
check runs under the lock of the source, and a refused update changes no
file. The CLI does not ask for it, so `btodo task <task> update` still
reopens a closed task.

### R8 — The rules stand below the door

Three rules have one implementation each, below the door:

- which warning belongs to which call;
- the refusal of a blank title;
- the label of a due date in a list row.

### R9 — The CLI stays as it is

Every output byte and every exit code of the CLI stays equal, except:

- the option `--loe` of `task <task> update`, and its help;
- the new record fields of R6;
- each reworded refusal or warning;
- the refusal of a blank title, and the order of two faults, as the
  [decided points of the plan](PLAN.md#decided-points) state them.

Each pull request lists each of its changes under this requirement.

## Success criteria

- [ ] The import test in `tests/integration/cli_boundary_test.py` allows
      the modules of R1 and no other (R1)
- [ ] A behavioral test per read breaks each input, and each configuration
      item that the read uses, and the call itself raises (R2)
- [ ] A behavioral test reads a source with a parked list, an empty list,
      and a closed task, and finds all three (R3)
- [ ] A test finds `print`, `sys.stdout` and `sys.stderr` in no module of
      the package outside the front ends (R4)
- [ ] A behavioral test per write reads the task from the result, and one
      with a list file that btodo cannot write reads the warning (R4)
- [ ] `REFUSED` in `tests/behavioral/refusals.py` holds `RefusalError`
      alone, and each refusal test passes (R5)
- [ ] The refusal tests compare the field, and find no option and no
      command name in a message of the door (R5)
- [ ] A CLI test reads both fields from a new record, with the default
      and with the configured name (R6)
- [ ] A journal of old records gives the same output of every read
      command as on `main` (R6)
- [ ] A behavioral test closes a task, asks for an update that must not
      reopen, and finds every file unchanged (R7)
- [ ] The same test with an open task whose title quotes the closed id
      finds that task unchanged too (R7)
- [ ] A test closes the task after the call starts and before the call
      takes the lock, and expects the refusal (R7)
- [ ] A behavioral test sets the effort of an open task, of a subtask, and
      of a task that it reopens (R7)
- [ ] A behavioral test of the door covers each rule of R8, and no front
      end holds a copy (R8)
- [ ] The golden files of `tests/cli/` change only in the help of
      `task update` (R9)
- [ ] CI green on the final commit of each pull request
