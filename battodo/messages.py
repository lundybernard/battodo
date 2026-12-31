"""Every string the CLI displays, keyed by a stable id.

Pure data: no logic, no imports, no formatting. The text of a refusal
holds the names of its values in braces, which the CLI fills. The CLI in
`cli/` holds the structure -- flags, dests, choices, defaults -- and looks
its wording up here, so a translation is a second catalog rather than a
second parser.

Ids are `{command}.{argument}.{kind}`, or `{command}.{kind}` for a
screen; the top-level parser is the command named `cli`, so nothing a
subcommand may later be called can collide with it. A command of a noun
carries the noun in its name, as in `task.show`. An argument that
several commands share has the command `shared`. Ids are the stable
half of the pair: the wording may be reworded freely, but renaming a
key breaks the lookup that reads it.

Excluded from mutation testing (`do_not_mutate` in pyproject.toml).
Mutating display text produces no behaviour to assert on, while every
lookup that reaches in here stays under mutation -- a mangled key is a
`KeyError` the moment the parser is built.
"""

MESSAGES = {
    # The top-level screen.
    'cli.description': 'Utility for executing various btodo tasks',
    'cli.verbose.help': 'enable INFO output',
    'cli.debug.help': 'enable DEBUG output',
    'cli.config_file.help': 'read config from this file. without it,'
    ' ./battodo.toml and then the XDG user config file are searched',
    'cli.config_env.help': 'specify the remote environment to use from the'
    ' config file',
    'cli.commands.title': 'commands',
    'cli.commands.description': 'for details on a command, write --help after'
    ' it',
    'cli.commands.metavar': '<command>',
    # The refusals whose remedy is a command or an option. The values of each
    # refusal fill the names in braces.
    'cli.uninitialized.refusal': "'{path}' is not a btodo source: run btodo"
    ' init, or correct source_dir',
    'cli.repeating_subtask.refusal': '{title!r} has a repeating subtask,'
    ' {subtask}: remove its repeat first with task {selector} update'
    ' --repeat None',
    'cli.nested_move.refusal': '{title!r} is a subtask: --list moves a'
    ' top-level task, and its subtasks with it',
    'cli.open_task.refusal': '{selector!r} names an open task:'
    ' --with-subtasks reopens a closed task and its subtasks',
    # The arguments that several commands share.
    'shared.format.help': 'output format: text for a terminal, json for'
    ' agents',
    # view
    'view.description': 'show open items for the currently active categories',
    'view.help': 'for details use view --help',
    'view.all.help': (
        'show every open item, and every category, not just those active'
        ' now; outranks the configured view.all'
    ),
    'view.top.help': (
        'how many items a category shows, 1 or more; overrides the'
        ' configured view.top, and --all outranks it'
    ),
    # task
    'task.description': 'act on one task',
    'task.help': 'for details use task --help',
    'task.selector.metavar': '<selector>',
    'task.selector.help': "the task's [ID:] value, or part of its title",
    # task show
    'task.show.description': 'show one item: its fields and its subtasks',
    'task.show.help': 'for details use task <selector> show --help',
    # task history
    'task.history.description': "list one task's completions, scratches and"
    ' reopens, and its other events that carry attributes, newest first,'
    ' from the journal; a finished task stays reachable by its current'
    ' title',
    'task.history.help': 'for details use task <selector> history --help',
    # task update
    'task.update.description': 'change the fields or the title of one task',
    'task.update.help': 'for details use task <selector> update --help',
    'task.update.priority.help': 'new priority multiplier, 0 and up',
    'task.update.loe.help': 'new level of effort, a whole number of 1 or more;'
    ' None removes it',
    'task.update.due.help': 'new due date, YYYY-MM-DD; None removes it',
    'task.update.repeat.help': 'new recurrence: Nd, Nw, weekly:DAY or'
    ' monthly:N; None removes it',
    'task.update.tags.help': 'replacement comma-separated tags; None removes'
    ' them',
    'task.update.title.help': 'new title, without any [FIELD:] markup',
    'task.update.description.help': 'new description, one description line per'
    ' line; None or an empty one clears it',
    'task.update.attrs.help': 'attributes of the update: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'task.update.note.help': 'a note on the update; the attribute note',
    'task.update.date.help': 'the day of the change, YYYY-MM-DD; default'
    ' today',
    'task.update.list.help': 'move the task and its subtasks to this list: the'
    " list's filename stem, e.g. chores for chores.md",
    'task.update.with_subtasks.help': 'reopen a closed task and each closed'
    ' subtask below it; without it, its subtasks stay closed',
    # task done
    'task.done.description': 'close a task and log it to completed.md:'
    ' complete it, or scratch it',
    'task.done.help': 'for details use task <selector> done --help',
    'task.done.date.help': 'the day the task was closed, YYYY-MM-DD; default'
    ' today',
    'task.done.scratch.help': 'close the task without completing it; the log'
    ' records it as SCRATCHED',
    'task.done.attrs.help': 'attributes of the close: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'task.done.note.help': 'a note on the close, such as why it was scratched;'
    ' the attribute note',
    # task note
    'task.note.description': 'record a note on an open task; the task does not'
    ' change',
    'task.note.help': 'for details use task <selector> note --help',
    'task.note.text.metavar': 'text',
    'task.note.text.help': 'the note; the attribute note',
    'task.note.attrs.help': 'attributes of the note: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'task.note.date.help': 'the day that the note is for, YYYY-MM-DD; default'
    ' today',
    # task add
    'task.add.description': 'add a subtask below the task, in the same list',
    'task.add.help': 'for details use task <selector> add --help',
    # list
    'list.description': 'act on one list',
    'list.help': 'for details use list --help',
    'list.name.metavar': '<list>',
    'list.name.help': "the list's filename stem, e.g. chores for chores.md",
    # list create
    'list.create.description': 'make a new list with no task',
    'list.create.help': 'for details use list <list> create --help',
    'list.create.title.help': 'the title of the list; default the list name',
    # list update
    'list.update.description': 'change the title or the parked mark of the'
    ' list',
    'list.update.help': 'for details use list <list> update --help',
    'list.update.title.help': 'the new title of the list',
    'list.update.parked.help': 'yes takes the list out of every view; no puts'
    ' it back',
    # list add
    'list.add.description': 'add a task to the list',
    'list.add.help': 'for details use list <list> add --help',
    'list.add.priority.help': 'priority multiplier, 0 and up; absent reads as'
    ' the neutral 1',
    # The arguments that both commands named `add` share.
    'shared.title.metavar': 'title',
    'shared.title.help': 'the task title, without any [FIELD:] markup',
    'shared.loe.help': 'level of effort, a whole number of 1 or more',
    'shared.due.help': 'due date, YYYY-MM-DD',
    'shared.repeat.help': 'recurrence: Nd, Nw, weekly:DAY or monthly:N',
    'shared.tags.help': 'comma-separated tags',
    'shared.description.help': 'the task description; each line of it is one'
    ' description line under the task',
    'shared.attrs.help': 'attributes of the add: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'shared.note.help': 'a note on the add; the attribute note',
    # backfill
    'backfill.description': 'one-time migration: stamp [ADDED:today] on '
    'tasks that predate the field',
    'backfill.help': 'for details use backfill --help',
    # completed
    'completed.description': 'digest the completed log for one period',
    'completed.help': 'for details use completed --help',
    'completed.period.metavar': 'period',
    'completed.period.help': 'how far back to read: today, week or month;'
    ' default week',
    # init
    'init.description': 'make the source directory ready for btodo: create it'
    ' when it is missing, and start its history. its lists stay as they are',
    'init.help': 'for details use init --help',
    # skill
    'skill.description': 'print the manual for an agent that operates btodo,'
    ' as this install holds it, without its frontmatter',
    'skill.help': 'for details use skill --help',
}
