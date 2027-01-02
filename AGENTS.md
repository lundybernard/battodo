# BatTodo contributor guide

battodo is a personal CLI todo tool. It keeps todo lists as markdown files
and records every change in a JSONL journal. It is a Python package
(`battodo/` at the repo root) with batconf configuration and a pixi
environment. The project is also a test-bed for batconf and for the
project template, so its design rules are stricter than its size suggests.

## Where things are

- `README.md`: the human guide.
- `battodo/SKILL.md`: the manual for an agent that operates `btodo`. It ships
  with the project.
- `docs/decisions/`: the ADRs.
- `docs/lessons/`: the informal findings log.
- `battodo/cli/`: the argparse parsers and the `BATCLI` boundary.
- `battodo/lib.py`: the boundary layer that every UI imports.
- `battodo/present/`: the presenters, one text form and one JSON form per
  domain object. A presenter imports no UI module.
- `battodo/tui/`: the terminal UI. Only `app.py`, `command_line.py`,
  `fields_pane.py`, `form_box.py`, `form_field.py`,
  `form_help.py`, `form_rows.py`, `forms.py`, `fresh_screen.py`,
  `help_pane.py`, `history_pane.py`, `line_list.py`, `line_pane.py`,
  `page_message.py`, `page_screen.py`, `pane_screen.py`,
  `question_screen.py`, `task_pane.py` and `task_text.py` import Textual.
  `tui.tcss` holds the colours and the boxes of the widgets, and `COLUMNS` in
  `models.py` the columns of a list. In `labels.py`, `LABELS` holds the label
  of each field, `HEADINGS` the questions, the headings of a task, a form and a
  history, and the texts of an empty page, and `HEADLINES` the headline of each
  event of a history. `form_table.py` holds the lines of each form and the
  outcomes of a task.
  `TABLE` in `key_table.py` holds the keys of each action. No other module
  names a key that can change: a binding takes its row by `bound`, a guard by
  `names`, and a hint by `said`. A new command is one row of `COMMANDS` in
  `key_table.py`, one entry for each page that takes it, and one row of
  `PINNED_COMMANDS` in `tests/pinned_keys.py`. The entry stands in `_commands`
  of `FormScreen`, in `commands` of a pane, or in `_COMMANDS` of
  `pane_screen.py` for every pane.
  `FORM_HELP_COMMANDS` names the commands that act in
  the help of a form. A command with a line of its own in the help also
  has that line in `test_commands` and its row in `test_shipped_commands` of
  `tests/tui/help_test.py`, and the line in `HELP` of `tests/tui/look_test.py`.
  `tests/tui/look_test.py` pins the text of the screens: see `README.md`,
  "Change the display".
- `battodo/logconf.py`: the logging wiring that `cli/main.py` applies at
  import.
- `battodo/conf.py`: the batconf configuration dataclasses and `get_config`.
- `scripts/import_lists.py`: the one-time import of the lists into the journal.

## Design rules

### Every configuration value is a string

Every configuration value is a string: in the TOML file, in the
environment, and on the command line. The consumer decodes what it needs.
The 2026-09-19 amendment to `docs/decisions/0007-toml-config-file.md`
records the rule.

**Why:** an environment variable holds only a string. One type from every
source keeps each decoder to a single case. A typed file value would force
every decoder to handle `0` as well as `"0"`.

**How to apply:** a new config field is a `str` dataclass field with a
`str` default, and the consumer that reads it decodes it. Keep the input
of each decoder a `str`. A typed TOML value is input outside the contract:
its exit-1 error is a config error to fix in the file, not a decoder bug.

### SKILL.md is the operating agent's manual

An agent that runs `btodo` loads `SKILL.md` and reads nothing else, so a
command absent from it is invisible to that agent. A user-facing change
lands in `SKILL.md` in the same PR: a new or changed command, option,
selector rule, output key, refusal, or exit code. Internal changes stay
out: refactors, object design, test layout. `README.md` and `SKILL.md`
share no text. Lint both with `markdownlint-cli2`.

### A refusal lists its choices in a stable order

A refusal that lists choices reads them from a declared tuple, in declared
order, as `FORMATS` in `battodo/cli/options.py` and `PERIODS` in
`battodo/completed.py` do. A discovered set, which btodo reads from files
or data at run time, lists in sorted order. The message reads
`unknown <thing> <value!r>; choose one of <list>` in both cases.

### An open choice in the terminal UI follows Neovim

Where a design or control choice of the terminal UI is open, do what Neovim
does: in the keys, the `:` commands, the modes, and the layout. Keep the keys
for a user who does not know vim, such as the arrows, `enter` and `space`,
beside the vim keys.

**Why:** a user who knows vim finds each part where that user expects it, and
the project does not invent a convention of its own.

### A named intermediate is a property

Inside a class, a value that is computed from the object's state and then
used is its own `@property`. The public surface is the set of names that
outside production code reads. Stored or computed, an attribute is
`_<name>` unless another production object reads it. A test read never
makes a name public. Dataclass and NamedTuple fields keep public names.
The public name is the plain noun for the value the consumer reads, and a
raw input that readers use only in a derived form is stored as
`_raw_<name>`. A local name holds only a loop or
comprehension variable, a value derived from one, or a value that depends
on a method argument. A decoded configuration value is not a local: a
module-level decoder beside `item_count` in `battodo/lists.py` returns it,
and the reader calls the decoder in place. The code reads `self.<attr>` at
each use. A module-level function tells a simple story: its body says what
happens to the objects that it operates on, and the computation lives in
their methods.

**Why:** each step is auditable and testable alone. A test sets the state
and reads the step, so it needs fewer mocks and no `assert_called_with`
check on an intermediate. A traceback names the step, and a debugger reads
the property. The underscore marks a name that no other production object
depends on, so a change to it stays inside the class. A field name is also
a constructor keyword, and a NamedTuple refuses a name that starts with an
underscore.

**How to apply:** split a body when the split simplifies the calling code and
its tests. The degree is a judgement call. A function that needs a computed
intermediate marks a missing class or method: move the work behind a method on
the domain object, `<Entity>.<verb>(<args>)`, and keep its helper classes
internal. Read the production consumers first: the names they read are the
interface.

### Compose, do not inherit

A class has a base class only where Python or a dependency forces one: an
exception, an `Enum`, a `NamedTuple`, a `Protocol`, a `Generic`, an
`ArgumentParser`, or a class of Textual or Rich, such as `App`, `Screen`, a
widget or `Message`. It takes that base directly. A refusal takes
`RefusalError`, because a caller catches every refusal by that one class.
Give shared behaviour to an object that the class holds.

**Why:** a subclass can read and change the state of each class above it, so
a change of one method needs the whole chain in view. An object that a class
holds shows its interface in its public names.

**How to apply:** some older classes inherit from a class of this project:
the screens, the commands in `battodo/cli/command.py`, the pages in
`battodo/tui/form_page.py`, and widgets such as `BlockText`. Add no level to
these chains, and start no new chain. A new page of a form or a new command
takes the base that its siblings take, until a refactor removes that base.
Each refactor of such a class moves a duty out of it into an object.

### Definitions run top-down

In a module and in a class, the highest-level definition comes first. The
definitions that it references follow in first-reference order, then the
definitions that those reference. In a class, the constants and the
constructors lead, and each public member starts a new walk. A value that
Python evaluates at import, such as a module constant, stands above its
first use.

**Why:** a reader meets each concept before its parts.

**How to apply:** a new member joins in walk order. A reorder of existing
code is a commit of its own, because it hides any other change in the same
diff. Quote an annotation that names a class defined lower in the module:
Python before 3.14 evaluates it at import. A configuration dataclass
keeps real-class annotations, because batconf reads them, so its field
classes stand above it.

### One object answers from one snapshot

`TodoSource` reads the lists and the journal once. Read both through it, and
build a new `TodoSource` for the state after a write. Append events through
a `Journal` that the write builds, never through the journal of the source,
because an append drops what that journal read. Cache a property only where
performance or the value, such as a random draw or a file read, requires a
single read (ADR 0017). Two classes read a list file again: `SourceReplay`,
which compares each file with the journal, and `Changeset`, which compares
every list that it writes, or every list after an import, with its file
before the first write.

**Why:** the write itself, or another program, can change a file between two
reads. Two properties that each read the file then disagree. A cache with
neither reason can go stale, and nothing reports it.

## Working rules

- Work on a feature branch, never on `main`. A maintainer reviews each
  branch before merge.
- Run every task as `pixi run <task>`. A PR passes `tests`, `lint`,
  `typecheck`, `fuz`, `matrix`, and `mutate`.
- `unit`, `integration`, `behavioral`, `cli`, and `tui` each run one
  suite, so that a developer runs one suite alone in the fast loop.
  `tests` runs lint, then typecheck, then the unit, integration,
  behavioral, CLI, and TUI suites. `tests-py311` through `tests-py315` run
  these suites but the TUI suite on one interpreter each, and `matrix`
  runs the five `tests-pyNNN` tasks in turn, oldest first.
- A PR also passes `scripts/check-install.sh`, the install check. It
  installs a commit as a non-editable `pixi global` tool and runs the
  unit, integration, behavioral, and cli tests against that install. It
  runs outside `pixi run`, because a task activates the project
  environment, and a user's install does not have one.
- Each phase of a PR has its own gates:
  - Dev loop, at each commit: `check` runs the fast gate, the same tasks
    as `tests`.
  - Dev loop, while you write a test: `test-module <module>` runs one test
    module by its dotted name, such as `tests.property.rank_test`, and
    `tui-modules <modules>` runs modules of the TUI suite, such as
    `tests.tui.home_test`. The command
    `pixi run -e mutation _mutate 'battodo.rank.*'` runs the mutants of
    one module and prints their results.
  - Final review, one time per PR: run `matrix`, then
    `HYPOTHESIS_PROFILE=ci pixi run fuz`, then `mutate`. Then run
    `scripts/check-install.sh`. A finding goes back to the dev loop as a
    fixup. Then run again the gate that gave the finding and each gate
    that did not start. A fixup that changes production code outside the
    finding gets all of them again. The heavy gates take many minutes, so
    they stay out of the dev loop.
  - `final-check` runs `matrix`, then `fuz` with the `ci` profile, then
    `mutate`. It stops at the first failure, and the last `Pixi task` line
    of the output names the gate.
- Lint before you push. `pixi run lint` runs `ruff check` and
  `ruff format --check` with the repo settings: single quotes, 79-column
  lines. The CI lint job runs the same task.
- The unit tests judge the mutants: a mutant is caught only when a selected
  test fails, and `pytest_add_cli_args_test_selection` in `pyproject.toml`
  selects the tests under `battodo/`. If a module needs its integration
  tests too, add their file to that list, with the reason in a comment. The
  file then judges each mutant that it reaches. The behavioral, CLI, TUI
  and property suites never judge a mutant.
- An untested mutant stands in a function that no selected test reaches. It
  does not fail the run, and the report counts such mutants for each
  module. Do not raise the count of a module that the PR changes. If the
  count rises, say so in the PR notes. To lower a count, add a unit test,
  or move the logic into a module that imports no Textual.
- The mutation target is zero uncaught mutants. An uncaught mutant is one
  that a selected test reaches, but no test fails. List in the PR notes each
  uncaught mutant of a module that the PR changes. `final-check` starts
  its mutation run cold. Before the mutation run of the final review, and
  before any other full mutation run, remove or move aside `mutants/`,
  because mutmut keeps an old result when only a test changed, and after a
  rename it still maps the tests to the old name. After a full run, read
  the report that ends it, because the run exits 0 with uncaught mutants.
- The local `mutate` task runs every mutant and ends with a report. The
  report names each uncaught mutant with its status, such as `survived` or
  `timeout`, and counts the untested mutants of each module. With
  `MUTATION_SHARE=<number>/<count>`, the task runs one of `<count>` equal
  shares, and the report covers that share.
- The PR CI does not run mutation. The workflow `nightly.yml` runs every
  mutant on the default branch and writes the report to its run summary.
  An uncaught mutant does not fail the run, so read the summary. To start
  the workflow by hand, run `gh workflow run nightly.yml`.
- Run `final-check` without a share. Its mutation run starts with two runs
  of the unit suite, and the second one reports a test that fails on its
  second run in one process. Such a test counts mutants as caught falsely.
  After a fresh first run that passed, a share skips the second run. A run
  that reuses `mutants/` skips the first run.
- The `mutate` task runs mutmut through `scripts/mutmut_properties.py`,
  so the gate covers the body of a `@property` and of a
  `@cached_property`. Start each run through the task, and remove a
  `mutants/` that plain mutmut wrote: mutmut reuses its files, which hold
  no mutant for a property.
- A statement holds at most two nested calls, whether it fits one line
  or wraps. An expression holds at most three levels of brackets of any
  kind, call parentheses included. A deeper inner value becomes its own
  `@property`, or a local name in the cases that the named-intermediate
  rule above keeps.
- A module or test file targets 500 lines and stays under 1000. Past the
  target, split it along class seams, and split its tests with it.
- Docstrings use the numpydoc sections `Parameters`, `Returns`, and
  `Raises` with underline headers, as `battodo/lib.py` does.
- A code comment states the one constraint that the code cannot show, in
  one or two active-voice sentences. It says only what the code and the
  neighbouring comments leave unsaid.
- A workaround for a fault of a dependency has a comment that starts with
  `Workaround`, holds the URL of the dependency's issue, and says when the
  workaround goes. A guard test fails when the dependency no longer has the
  fault.
- Write docstrings, commit bodies, docs, and ADRs in short sentences,
  active voice, and present tense (ASD-STE100).
- Diagnose before you fix: show the failure point before you change the
  code.

## Commits

- Subject: `<type>: <summary>`, 50 characters as the target and 72 as the
  cap. The summary is lowercase and names the symbol or file changed. The
  scope slot stays empty; `(RED)` is the one marker it carries.
- Type: `feat`, `fix`, `refactor`, `test`, `lint`, `docs`, `build`, `ci`,
  or `chore`. `build` is a change to the build system, the dependencies,
  the interpreter pins, or the lock file. `ci` is a change to the CI
  workflows. `chore` is only for a change that fits no other type. A
  linter-driven change uses `lint`, never `style`.
- Every commit passes `pixi run lint` and `pixi run tests`, not only the
  tip. A `test(RED): <summary>` commit adds a failing test, and the next
  commit turns it green.
- A fix to an earlier commit of the same PR squashes into that commit, so
  each hunk lands once, in its final form. The PR never carries a hunk and
  its later revert.
- Body: the why, in present tense, only when the subject does not carry
  it.
- An issue reference is a trailer, `Resolves: #N` or `Refs: #N`. Code
  comments and test docstrings name the behaviour.
- Every commit carries the author's GPG or SSH signature. `main` accepts only
  signed commits.
- An AI agent that helps write a commit signs a trailer
  `Assisted-by: <tool>:<model> [<agent name>]`, for example
  `Assisted-by: claude-code:claude-opus-5-5 [The Engineer]`. The
  `[<agent name>]` part is optional. `Co-authored-by` names a person.
- The trailers (`Resolves:` or `Refs:`, `Assisted-by:`, `Co-authored-by:`)
  form one contiguous block at the end of the message, with no blank line
  inside the block, so that `git interpret-trailers` reads every line.

## Tests

- Unit tests live in `battodo/**/tests/`. They touch no disk, mock all
  I/O, and carry a 100% coverage gate.
- The root `tests/` holds four suites, one per purpose, beside the
  property suite in `tests/property/`:
  - `tests/cli/`: the tests that drive the CLI, and their harness.
  - `tests/behavioral/`: the BDD suite. It covers the behaviour of the
    public API, its edge cases, its error handling, and its refusals. A
    solo class, which exposes one public property such as `.text`, gets
    one test method per behaviour here. The presenter tests live in
    `tests/behavioral/present/`.
  - `tests/integration/`: the happy path where the parts meet. One test
    method per property, with a `subTest` per code path. An integration
    test may read a private attribute whose value depends on an
    integration.
  - `tests/tui/`: the suite of the terminal UI. It drives the app through
    `App.run_test()` in an `IsolatedAsyncioTestCase`. The task `tui` runs
    it with Textual and holds each widget module at 100% coverage. The
    unit gate holds the other modules of `battodo/tui/`.
- The task `tui-modules` runs named modules of the TUI suite, without the
  coverage gate: `pixi run tui-modules tests.tui.home_test
  tests.tui.cursor_test`. It needs the name with `tests.`, which the output
  of the task `tui` leaves out. These modules test each screen, and each
  name in the table ends with `_test`. A change that adds a module for a
  screen under `tests/tui/` adds it to the row of that screen:

  | Screen | Modules |
  | --- | --- |
  | Home | `home`, `cursor`, `cell_row`, `shown_text`, `look`, `page_ask` |
  | List | `list`, `cursor`, `cell_row`, `shown_text`, `look`, `page_ask` |
  | Home and list, their keys without an application | `line_pane` |
  | Task page | `task`, `outline`, `tick`, `tick_hint`, `shown_text`, `look` |
  | Task page, its keys without an application | `task_pane` |
  | Task page, a text that gets its height late | `late_text` |
  | Task page, the description of a subtask | `subtask_description` |
  | Every scroll area, the first step after a change | `shrink` |
  | Task page, a ticked subtask | `reopen` |
  | History | `history`, `history_subtask`, `empty_line`, `look` |
  | Help | `help`, `look` |
  | History and help, a key before their widgets | `early_page` |
  | History and help, a click, a command and a long banner | `page_guard` |
  | Question | `close`, `confirm`, `last_tick`, `reopen`, `look` |
  | Task form | `form`, `add`, `leave`, `paste`, `shown_field`, `look` |
  | Sub-task form | `subtask_form`, `subtask_guard`, `leave` |
  | Task form and sub-task form, description | `add_description`, `box_view` |
  | Task form and sub-task form, effort and repeat | `add_fields` |
  | Note form | `note`, `note_subtask`, `leave` |
  | Form that closes a task or keeps it open | `manage`, `managing` |
  | The same form, from a line or by a `space` | `manage_line` |
  | The same form, a save soon after a letter that did nothing | `stray_save` |
  | Form that closes a subtask | `manage_subtask`, `stray_subtask` |
  | The same form, for the last open subtask | `last_subtask_form` |
  | The same form by a `space`, and the quick tick | `tick_form` |
  | Edit form | `edit_form`, `edit_change`, `edit_guard`, `edit_subtask` |
  | Edit form, a leave and a quit | `leave` |
  | Edit form, description | `description`, `form_box`, `box_view` |
  | Task form, sub-task form and edit form, an undo | `box_undo` |
  | Task form and edit form, the height of the description | `box_height` |
  | Task form and edit form, a control character | `control_character` |
  | Task form and edit form, an `escape` and a quit in turn | `leave_hint` |
  | Task form and edit form, a text wider than its field | `shown_field` |
  | Every form, the time of the key that opens it | `open_key` |
  | Every form, the focus on a line or in a field | `form_modes` |
  | Every form, a key that leaves a field or the form | `form_leave` |
  | Every form, a click on the bottom row | `form_click` |
  | Every form, a line with a choice | `form_choice` |
  | Every form, an undo and a redo on a line | `form_undo` |
  | Every form, its command line | `form_command` |
  | Every form, its help | `form_help`, `form_help_command` |
  | Every form, a command that saves or drops, also on a page | `save_command` |
  | Every form, a command that saves and keeps it open | `write_command` |
  | A form, the keys during `:w` | `kept_keys`, `kept_cut`, `kept_each_key` |
  | The same form, the keys behind its end | `kept_closed` |
  | Every form, its parts and its banner | `fields_pane` |
  | Every form, its methods without an application | `form_screen` |
  | Every form, a key that it gets without an application | `form_receive` |
  | Every form, a letter that comes to the program behind it | `stray_key` |
  | Every screen, its keys | `rebind`, `shipped_keys`, `go_up` |
  | Every screen, its bottom row | `bottom_row`, `shipped_keys`, `look` |
  | Every screen, its parts without an application | `fresh_screen` |
  | Every page, its screen without an application | `pane_screen` |
  | Every screen, the line of a key: too soon, or what it did | `wait_hint` |
  | Every screen, its last row | `message_row`, `message_line`, `message_text` |
  | Every page, its command line | `command_line`, `command_guard` |
  | Every screen, a command that changes after a question | `command_change` |
  | Every screen, its colours | `theme` |

  The modules of a form also test the key that opens it. The forms
  share `command_line.py`, `command_prompt.py`, `fields_pane.py`,
  `form_box.py`, `form_event.py`, `form_field.py`, `form_help.py`,
  `form_mode.py`, `form_rows.py`, `form_steps.py`, `forms.py`, `held_key.py`,
  `help_page.py`, `kept_keys.py`, `key_gate.py`, `key_path.py`,
  `leave_question.py`, `line_break.py`, `line_key.py` and `lost_keys.py`. Every
  screen depends on `app.py`, `fresh_screen.py`, `key_table.py`, `keys.py`,
  `labels.py`, `page_message.py`, `page_screen.py`, `pane_screen.py` and
  `tui.tcss`, so the task `tui` tests a change of one of these.
- A driven test presses literal keys: `todo_app` gives the program the keys
  of `tests/pinned_keys.py`, so a change of a key in `TABLE` fails none of
  these tests. The keys in `fixed` have no pin. A test outside
  `bottom_row_test` that clicks an entry of the bottom row calls
  `show_entries` of `tests/pinned_keys.py` first, so a change of `BOTTOM_ROWS`
  fails only `bottom_row_test` and `look_test`.
  A new action adds a row to `TABLE`, to `PINNED`, to `PAGES` in
  `tests/tui/shipped_keys_test.py` and to `README.md`, and, on the task page,
  to `HELP` in `tests/tui/look_test.py`. On a page, a new action also
  adds its entry to `actions` of the pane, and its row to `_ROWS` in
  `pane_screen.py` if the row is not there.
  `todo_app` also gives the program the
  labels, headings and headlines of `battodo/tui/tests/pinned_labels.py`, and
  a unit test takes them by `pin_labels`. A change of a label changes its row
  in `LABELS` and in `LabelsTests.test_text`. A new label adds a row to both
  and to `PINNED`. The same two rules hold for a heading, with `HEADINGS`,
  `HeadingsTests.test_text` and `PINNED_HEADINGS`, and for a headline, with
  `HEADLINES`, `HeadlinesTests.test_text` and `PINNED_HEADLINES`. The words of
  `form_table.py` have no pin: `ManagingPageTests.test_fields`,
  `ManagingTests.test_end`, and the driven `managing_test` and
  `manage_line_test` hold them. With the pinned keys, a `space` on an open
  subtask opens its form, so a test that needs the quick tick calls
  `quick_tick` of `tests/pinned_keys.py` first.
- A driven test repaints every millisecond, because each key press waits for
  the next repaint. `table_app` in `tests/tui/apps.py` sets this period, so a
  test that builds a small `App` of its own keeps the period of Textual. A
  test that needs the period of Textual to catch its fault sets it, as
  `ListScreenTests.test_fast_keys` does.
- A driven test of an absence waits with `unchanged` of
  `tests/tui/closes.py`. It waits for each write, and for each timer that the
  program starts by `call_later` or `call_at` of the event loop. It does not
  wait for another delay, such as `set_timer` of Textual or a task. So
  `tests/integration/timer_test.py` fails for a new use in `battodo/tui/` of
  a name in its list `NAMES`: teach `unchanged` the delay, or state in that
  test why the screen cannot change through it. Neither sees a late effect
  that starts outside `battodo/tui/`, or inside a dependency, without one of
  these names.
- The unit suite runs without Textual. A widget module, which imports
  Textual as `battodo/tui/app.py` does, has its tests in `tests/tui/` and
  a line in the coverage `omit` list of `pyproject.toml`. The other
  modules of `battodo/tui/` have unit tests in `battodo/tui/tests/` too.
- A rising `subTest` count on one property means that the property
  splits, never the test.
- A bug fix starts with a test that reproduces the reported behaviour at
  the highest layer that shows it: `tests/cli/` for a bug that the CLI
  shows, and `tests/behavioral/` for a bug that the API shows. The unit
  tests follow.
- One test method per function under test, `test_<fn>`. Each code path is
  a `subTest` inside it, as in `ConfigFileTests.test_path` in
  `battodo/tests/conf_test.py`. A module-level function that shares no
  `setUp` with two or more others gets its own `<FnName>Tests` class
  instead, with one `test_<behaviour>` method per behaviour. Never name a
  method `test_<fn>_<behaviour>`.
- Spec every mock: `patch(..., autospec=True)`, and `Mock(spec=...)` or a
  real value where you build a mock by hand.
- Test the unit in isolation. Patch each collaborator, let a
  `return_value` or `side_effect` supply its answer, and assert what the
  unit itself returns, prints, or calls. `BATCLITests` in
  `battodo/cli/tests/main_test.py` patches `_set_log_level` and
  `Command.output` this way.
- Assert the full text of a message with `assertEqual`.
- Build each expected OS error text from `errno` and `os.strerror`, as
  `JournalTests.test__write_records` in `battodo/tests/journal_test.py`
  does. The number and the text can differ between Linux and macOS, as
  they do for `ESTALE`, and a literal then passes on one system only.
- Before a branch goes to review, run `TMPDIR=<link> pixi run tests` one
  time, where `<link>` is the absolute path of a symbolic link to a
  directory. CI also runs on macOS, where the temporary directory stands
  behind a link. A message that prints a resolved path then differs from
  the path that the test made.
- Name a test after the function or behaviour under test
  (`test_command_error`). The `subTest` labels carry the expected outcome.
- A test has three phases: setup, execute, assert. From four statements
  up, blank lines separate them. Call the code under test in the execute
  phase and bind its result; the assert phase reads that name.
- Each `subTest` block repeats the three phases, under the same
  blank-line rule. A mock reused across `subTest` blocks gets
  `reset_mock()` as the first statement of each later block.

## PR notes

- Write about five bullets, decisions first.
- Name the `SKILL.md` hunk, or state that the change is internal.
- The body carries one verification line that names each gate that ran
  and its exit code. It restates no diff hunk.
- Start agent-written GitHub prose with the line
  `:robot: _AI text below_ :robot:`.
