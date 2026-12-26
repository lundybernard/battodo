# Implementation Plan — Library door

Branch of the plan: `library-door-adr` — Refs: #203

This file fixes the names and the signatures. "On `main`" describes the
code before the refactor. Each name that exists on `main` keeps its name,
unless a line here says why it changes.

## The door after the refactor

Every function but `get_manual` and `item_count` takes `conf` first. The
blocks leave out its type, `Configuration`, and the type of `now`,
`datetime`. The comment of each line says what changes.

### Reads

```python
get_view(conf, now, *, show_all: bool) -> Selection             # was str
get_item(conf, now, *, selector: str,
         exact_id: bool = False) -> Item                        # was str
get_history(conf, now, *, selector: str,
            exact_id: bool = False) -> TaskHistory              # was str
get_completed(conf, now, *, period: str) -> Digest              # was str
get_lists(conf, now) -> list[Category]                          # new
get_closed_tasks(conf, now) -> list[TaskStream]                 # new
get_journal_warning(conf, *, call: str) -> str | None           # call is new
get_list_warnings(conf, *, call: str) -> list[str]              # call is new
get_manual() -> str                                             # unchanged
item_count(value: str) -> int                                   # unchanged
```

- **`get_lists`** gives one `Category` per list, in display order, with
  every open top-level task in `rows`, and its subtasks in
  `row.task.children`. A parked list has `category.todo.parked`, and an
  empty list has no rows. One read thus answers for the names and for
  the tasks of a parked list. `Selection` holds these objects on `main` as
  `_every_category`. The name becomes public as `Selection.every_category`,
  because the door reads it.
- **`get_closed_tasks`** gives each `TaskStream` of the journal with
  `closed` true, the newest last event first. `task_id`, `title`,
  `list_name`, `day` and `nested` are public on `main`.
- **`call`** is the name of the function of the door that the front end
  calls next, such as `'get_view'`. The two command sets of
  `cli/command.py` move below the door, into `source_warnings.py`, and
  `lib` exports the two functions. `get_lists` joins the calls that read
  the lists, and `get_closed_tasks` those that read the journal. `call`
  replaces `with_journal`, which leaves the rule to the caller. The two
  functions stay apart, because the CLI reads the clock between them, and
  an unknown time zone must keep its place among the messages.

Each read resolves its object before it returns, in the order in which the
presenters meet the refusals on `main`:

| Read | The door reads |
| --- | --- |
| `get_view` | `active`, then `categories` |
| `get_item` | `node`, then `rank` |
| `get_history` | `title`, then `entries` |
| `get_completed` | `start`, then `groups` |
| `get_lists` | `rows` of each category |
| `get_closed_tasks` | `closed` and `day` of each stream |

### Writes

```python
add_item(conf, now, *, front_end: FrontEnd, list_name, title,
         priority=None, loe=None, due=None, repeat=None, tags=None,
         description=None, attrs=None, note=None) -> TaskReceipt
add_subtask(conf, now, *, front_end: FrontEnd, selector, title,
            loe=None, due=None, repeat=None, tags=None,
            description=None, attrs=None, note=None,
            exact_id=False) -> TaskReceipt
update_item(conf, now, *, front_end: FrontEnd, selector, title=None,
            priority=None, loe=None, due=None, repeat=None, tags=None,
            description=None, attrs=None, note=None, list_name=None,
            with_subtasks=False, reopen=True, exact_id=False) -> TaskReceipt
complete_item(conf, now, *, front_end: FrontEnd, selector, date=None,
              scratch=False, attrs=None, note=None,
              exact_id=False,
              last_subtask: LastSubtask = 'finish') -> TaskReceipt
annotate_item(conf, now, *, front_end: FrontEnd, selector, text=None,
              attrs=None, exact_id=False) -> TaskReceipt
create_list(conf, *, front_end: FrontEnd, list_name,
            title=None) -> ListReceipt
update_list(conf, *, front_end: FrontEnd, list_name, title=None,
            parked=None) -> ListReceipt
backfill_items(conf, now, *, front_end: FrontEnd) -> BackfillReceipt
init_source(conf) -> SourceReceipt
```

- Each write returns `str` on `main`. The inputs keep their names and their
  types: `str` or `None`, except the booleans `scratch`, `with_subtasks`
  and `parked`.
- New inputs: `front_end` on each write that adds a record, `loe` and
  `reopen` on `update_item`.
- `front_end` has no default, so no front end can forget it.
- `reopen: bool = True` keeps the rule of ADR 0025. With `False`,
  `selector` is an exact id. `update_item` refuses with `SelectionError`,
  under the lock, unless an open task has that id. The check comes before
  `Task.update` can refuse the edit for another reason. A part of a title
  does not count: `Selector.matches` falls back to the titles when no open
  task has the id, and the update would then change another task, whose
  title quotes the id.
- `loe` takes the clear token: `CLEARABLE_FIELDS` gains `LOE`.
- [ADR 0041](0041-a-call-can-require-the-exact-id.md) adds `exact_id`. With
  `True`, `selector` is an exact id, for the two reads of one task too. The
  CLI leaves it out.
- [ADR 0043](0043-a-close-can-refuse-the-last-subtask.md) adds
  `last_subtask`, of the type `Literal['finish', 'refuse']`. With
  `'refuse'`, the close of a subtask that completes its top-level task
  raises `LastSubtaskError`, whose `field` is `selector`. It holds `title`,
  `task_id` (`None` for a task without an id), `repeats`, and
  `subtask_count`, which counts the open and the closed subtasks at any
  depth. The CLI leaves the input out.
- [ADR 0048](0048-an-update-opens-by-the-exact-id.md) adds `exact_id` to
  `update_item`. With `True`, the task can be open or closed. The CLI leaves
  it out.

### Receipts

Four frozen dataclasses in a new module, `battodo/receipt.py`:

```python
TaskReceipt(task: TaskNode | None, task_id: str, entries: tuple[str, ...],
            path: Path, warnings: tuple[str, ...])
ListReceipt(path: Path, warnings: tuple[str, ...])
BackfillReceipt(stamped: dict[str, int], warnings: tuple[str, ...])
SourceReceipt(path: Path, created: bool)
```

- `task` is the task that the call names, or the new task, read again under
  the lock and found by its exact id. It is `None` when no open task has
  that id. It is also `None` when that read fails: the write is done, and
  `warnings` then says that nobody must repeat the change.
- `task_id` is that id, also where `task` is `None`. A close gives a task
  without an id a new one, and `entries` does not hold it.
- The door takes `task_id` from the write object. `Addition`,
  `SubtaskAddition`, `Update`, `Reopen`, `Annotation` and `Completion` each
  gain a public `task_id: str`, the id that the write gave the task or
  found on it. On `main`, each one holds it in private attributes.
- It is a `TaskNode` and no `Item`. An `Item` decodes the due-date curve of
  the configuration, and a bad curve must not turn a finished write into
  an error.
- `entries` holds the task line as written. For a close, it holds each log
  record.
- `path` is the list file, or the resolved directory for `init_source`.
- `stamped` counts the tasks of each changed list file, by file name.
- `init_source` writes no record and gives no warning.

`ListFiles.generate` returns its warnings in place of the write to stderr.
`Changeset.write` returns them, and each write object keeps them for the
door.

### Refusals

`RefusalError` stands in a new module, `battodo/refusal.py`, which imports
nothing of the package.

```python
class RefusalError(ValueError):
    def __init__(self, message: str, *, field: str | None = None) -> None: ...
```

- It derives from `ValueError`, so an `except ValueError` that exists still
  holds.
- `field` is the keyword of the door, such as `due`, or the configuration
  item, such as `view.top`. It is `None` where no single input is at fault,
  as for a held lock.
- `SelectionError`, `ListError`, `SourceError`, `CompletedError`,
  `UninitializedError` and `RepeatError` derive from it.
- Each plain `ValueError` that a call of the door or `conf.current_time`
  can raise as a refusal becomes a `RefusalError`. So do, with the same
  text, the `RuntimeError` of an unknown home directory and the
  `UnicodeDecodeError` of a list file or a completed log.
- A held lock raises `LockedError(RefusalError)` in place of
  `TimeoutError`. `scripts/import_lists.py` catches the new class.
- `OSError` stays as it is.

Four refusals name a CLI option or command on `main`. Each has a class with
the values of its message. The CLI words them from `MESSAGES`, with the
text of `main`, so these CLI outputs do not change:

| Class | Values | The library says |
| --- | --- | --- |
| `UninitializedError` | `path` | initialize it, or correct source_dir |
| `RepeatingSubtaskError` | `title`, `subtask`, `selector` | remove its repeat first |
| `NestedMoveError` | `title` | only a top-level task moves to another list |
| `OpenTaskError` | `selector` | only a closed task reopens with its subtasks |

Four texts speak of "the command" and change for every front end:

| Where | On `main` | After |
| --- | --- | --- |
| `SourceLock` | run the command again | try again |
| `ListFiles.refuse_edits` | repeat the command only if | repeat the change only if |
| `TodoSource.refuse_unimported` | then repeat the command | then try again |
| `ListFiles.generate`, a warning | do not repeat the command | do not repeat the change |

### Rules that move

- `Row.due_label -> str` gives `OVERDUE`, `TODAY`, the date, or nothing. It
  is `_RowView._due_label` on `main`.
- `Row.due_below -> bool` says that an open subtask holds the date. The
  mark `(+)` for it stays in `_RowView`.
- `SuppliedTitle.checked` refuses a title that is empty or holds only white
  space, for a task and for a list.

### Names that front ends import

The door exports `RefusalError`, the four classes of the table above,
`LockedError`, `LastSubtaskError`
([ADR 0043](0043-a-close-can-refuse-the-last-subtask.md)), and
`FrontEnd = Literal['cli', 'tui']`. `FORMATS` and the
check of `format` move to `battodo/cli/options.py`, because only the CLI
has an output format. `DEFAULT_PERIOD` and `PERIODS` stay.

## The journal record

| Key of `metadata` | On `main` | After |
| --- | --- | --- |
| `actor` | the constant `agent` | the name of the writer |
| `front_end` | absent | `cli` or `tui` |
| `source_file` | the list file | the same |

- The configuration item is `actor`, a `str` of `GlobalConfig` with the
  default `''`. Its environment variable is `BATTODO_ACTOR`. An empty value
  counts as absent.
- The default is the name that the user database gives for the effective
  user id of the process. An environment variable such as `USER` does not
  decide it.
- A name matches `[A-Za-z0-9_][A-Za-z0-9._@+-]{0,63}` in full. A configured
  name of another form stops every write before its first change, with the
  field `actor`. No read checks it.
- The record holds `uid:<number>` when the user id has no entry, an empty
  one, or a name of another form. A name holds no `:`, so no name looks
  like that form.
- `schema_version` stays 1, because the key is additive. No code on `main`
  reads `metadata`, so an old record reads as before. The rule for a later
  reader stands in [ADR 0038](0038-writer-and-front-end.md).
- `Journal.append`, `extend` and `extended` take `front_end: str | None =
  None`, and leave the key out for `None`. The import script is no front
  end: it keeps its actor `import` and names no front end.
- A frozen dataclass in a new module, `battodo/author.py`, holds the two
  facts: `Author(actor: str, front_end: FrontEnd)`. The door builds it with
  `Author.from_config(conf, front_end)`, one time per call and before the
  lock.
- `write` of each write object, each verb of `Task`, and `Changeset.write`
  take `author: Author`. It replaces the constant `ACTOR` in
  `mutate/changeset.py`.

## The importers of the text functions

No text function keeps a twin that returns text. Every importer stands in
this repository, and each one changes in the pull request that changes the
function.

| Importer | Change |
| --- | --- |
| `cli/program.py`, `cli/task.py`, `cli/todo_list.py` | a command names the function and its presenter |
| `cli/command.py` | calls the presenter, passes `front_end='cli'`, prints the warnings of a receipt |
| `cli/options.py` | owns `FORMATS` |
| `cli/main.py` | words the four refusals |
| `battodo/tests/`, `battodo/cli/tests/` | unit tests of the new shape |
| `tests/behavioral/`, `tests/property/` | assert the object, or its presenter where the text is the subject |
| `tests/integration/`, `tests/replays.py` | pass `front_end` |
| `tests/integration/cli_boundary_test.py` | allows `present` |
| `tests/cli/command_input_cli_test.py` | follows the seam, see below |

`tests/cli/command_input_cli_test.py` is the one file of the CLI suites that
patches functions of `lib` or calls a command below `BATCLI`:

- `CommandLibraryTests.test_output` pins the arguments of each call and
  returns its value as the output. It changes in pull request 2 for the
  reads, in 3 for the writes, and in 4 for `loe` and `front_end='cli'`.
- `CommandInputTests.test_done` reads the refusal of a repeating subtask
  from the exception, with the words of the CLI. It changes in pull request
  1, because `BATCLI` then adds those words.

The presenters of the four view objects do not change. A new module,
`battodo/present/receipt.py`, lays out the receipts with the text that
`lib` builds on `main`:

- A close prints its log records alone, and the other task writes print the
  path too.
- `list create` and `list update` have a presenter each, because a
  `ListReceipt` does not say which of the two wrote it. One prints
  `created <path>`, and the other prints `updated <path>`.

## The pull requests

The order is fixed: each one stands on the one before. All four change
`lib.py`, so they do not run in parallel. The terminal UI starts after the
last one.

### 1. Refusals (refactor)

Goal: R5.

- `RefusalError`, the derived classes, `field`, and the words of the CLI.
- **The oracle proves** that each refusal of each command keeps its text
  and its exit code. The four texts that change stand in the tests as four
  edits, and the pull request lists them. `SKILL.md` quotes some of them
  and follows.
- `tests/behavioral/refusals.py` proves the one type.

### 2. Reads (refactor)

Goal: R1 for the reads, R2, and the warnings and the due label of R8.

- The four reads return objects, the CLI calls the presenters, and the
  choice of the warnings moves below the door.
- **The oracle proves** that the text and the JSON of `view`, `task show`,
  `task history` and `completed` stay equal, and the warnings on stderr
  with them. The one exception is the
  [order of two faults](#decided-points), which the pull request lists. The
  golden files do not change.
- `AGENTS.md` names the home of `FORMATS` and the task of `lib.py`, and
  follows.

### 3. Writes (refactor)

Goal: R4, and R1 for the writes.

- The receipts, their presenters, and the warnings of a write as values.
- **The oracle proves** that each write prints the same lines on the same
  stream, writes the same files, and exits with the same code. The suites
  of failed writes cover the warning.

### 4. Additions (feature)

Goal: R3, R6, R7, and the blank title of R8. This one adds behaviour, so
each addition starts with a failing test of its own.

- `get_lists` and `get_closed_tasks`; `actor` and `front_end`; `loe` and
  `reopen` on `update_item`; the option `--loe`; the refusal of a blank
  title.
- **The oracle proves** that nothing else moves: the suites run with
  `BATTODO_ACTOR` set by the fixture, and only the tests of the listed
  additions change.
- `SKILL.md` gains `--loe`, the configuration item `actor`, and the refusal
  of a blank title. `README.md` of the repository gains `actor` in its list
  of configuration items.

## Decided points

Three points change what the CLI does. The number in brackets is the pull
request that makes the change.

1. **A blank title is refused in every command** (4), with exit code 1. On
   `main`, both `add` commands, `task update --title`,
   `list create --title` and `list update --title` accept one.
   `tests/cli/empty_input_cli_test.py` pins it for `task update`, and
   changes. The alternative, a refusal that a caller asks for, keeps two
   rules for one input.
2. **A bad `format` is named first** (2). The CLI checks `format` before it
   calls the door. Beside a bad `view.top` or `view.all`, and in `completed`
   beside any fault of `source_dir`, `main` names the other fault first.
   `view`, `task show` and `task history` still name a bad source first,
   because the CLI reads their warnings before the format. The alternative
   keeps the order of `main` and drops R2.
3. **`update --loe None` clears the effort** (4), as `None` clears `DUE`,
   `REPEAT` and `TAGS`. The alternative refuses it, as `-p None` is refused.

A guard for the close of a repeating task is not part of this plan. It is
decided with the first milestone of the terminal UI.

<!-- markdownlint-configure-file {"MD013": {"tables": false}} -->
