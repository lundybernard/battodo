# Architecture Decision Records

Groups (directories) organize large changes with multiple component
decisions; single decisions are flat ADR files.

**Numbering.** One global sequence covers flat ADRs, group directories,
and the ADRs inside a group — no number is used twice. A group directory
takes its own number, which names the umbrella decision the group
stands for; its component ADRs take the following numbers.

| Entry | Topic | Status |
| ----- | ----- | ------ |
| [0000](0000-project-bootstrap/) | Project bootstrap (ADRs 0001–0006) | Accepted |
| [0007](0007-toml-config-file.md) | TOML config file | Accepted |
| [0008](0008-journal-authority/) | Journal authority (components 0009–0012) | Accepted |
| 0013 | Cutover requirements (retired; cutover complete) | Deprecated |
| [0014](0014-subtask-journal-events.md) | Subtask journal events | Accepted |
| [0015](0015-config-file-location.md) | Config file location | Accepted |
| [0016](0016-property-refactor/) | Property refactor (components 0017–0018) | Accepted |
| [0019](0019-event-attributes/) | Event attributes (components 0020–0023) | Accepted |
| [0024](0024-cli-inputs-config-and-command.md) | Command inputs beside the configuration | Accepted |
| [0025](0025-reopen-by-update.md) | A closed task reopens through update | Accepted |
| [0026](0026-due-date-factor.md) | A due-date factor on the priority | Accepted |
| [0027](0027-scratch-through-done.md) | A scratch closes a task through done | Accepted |
| [0028](0028-update-repeat.md) | update sets, changes and clears a repeat | Accepted |
| [0029](0029-subtask-repeat.md) | A subtask may repeat, and keeps its parent open | Accepted |
| [0030](0030-every-child-is-a-subtask.md) | Every indented child is a subtask | Accepted |
| [0031](0031-history-file-marks-a-source.md) | The history file marks a source | Accepted |
| [0032](0032-commands-by-task-and-list.md) | The commands stand under the task or the list they act on | Accepted |
| [0033](0033-source-dir-at-the-top-level.md) | `source_dir` is a top-level configuration item | Accepted |
| [0034](0034-library-door/) | Library door (components 0035–0041, 0043–0046, 0048, 0049, 0051–0058, 0062, 0066, 0067) | Accepted |
| [0042](0042-parked-state-of-a-list-is-a-field.md) | The parked state of a list is a field | Accepted |
| [0047](0047-control-characters-stop-at-the-door.md) | Control characters stop at the door and at the output | Accepted |
| [0050](0050-help-reads-the-bindings-of-the-page.md) | The help page reads the bindings of the page and the key table | Accepted |
| [0059](0059-the-bottom-row-is-a-table-of-actions.md) | The bottom row is a table of actions per screen | Accepted |
| [0060](0060-the-help-of-a-form-is-a-panel-in-the-form.md) | The help of a form is a panel in the form, not a screen | Accepted |
| [0061](0061-a-page-is-a-pane-that-one-plain-screen-holds.md) | A page is a pane that one plain screen holds | Accepted |
| [0063](0063-update-takes-a-day.md) | update takes a day, and records attributes alone | Accepted |
| [0064](0064-one-field-for-the-day-of-an-entry.md) | One field, `date`, holds the day of an entry | Accepted |
| [0065](0065-note-takes-a-day.md) | A note takes a day | Accepted |
