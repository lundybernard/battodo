# 0033 — `source_dir` is a top-level configuration item

Status: Accepted
Date: 2026-12-24

## Context

The configuration named the source directory `view.source_dir`, as a part
of the view. Every command reads the directory, and the writes do too. A
source is one unit, with its own lists and its own history
([ADR 0031](0031-history-file-marks-a-source.md)), and the view is one
reader of it.

batconf ignores a name that no command reads. After a rename, a run that
still sets the old name reads the default directory and prints nothing. A
run that means a copy of the lists then writes to the live ones.

## Decision

**`source_dir` stands at the top level**, beside `loglevel` and `format`.
Its environment variable is `BATTODO_SOURCE_DIR`.

**btodo refuses the old name.** A configuration that holds
`view.source_dir`, in the file or as `BATTODO_VIEW_SOURCE_DIR`, stops each
command that reads a source, with an error that names the new item.

An environment of the config file that holds no battodo table is no error.
The run uses the defaults.

## Options considered

### Move the item, and refuse the old name (chosen)

- no run reads another directory than the one that its user named [pro]
- the error names the new item, so the correction is one edit [pro]
- a config file cannot serve an old and a new btodo at the same time [con]

### Move the item, and read the old name too

- no configuration changes [pro]
- two names for one value, and a rule for which one wins [con]

### Move the item, and ignore the old name

- no code for the old name [pro]
- a run with the old name writes to the default directory [con]

## Rationale

The cost of a wrong directory is a write to lists that the user did not
name, and nothing reports it. The cost of the refusal is one edit. The
refusal is one lookup in the one function that reads `source_dir`.

## Consequences

- An install that is older than this decision ignores the new name and
  reads the default directory. Upgrade each install first, and then edit
  the configuration.
- One function reads the item. A later form that names several sources
  changes that function.
