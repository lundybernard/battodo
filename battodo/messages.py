"""Every string the CLI displays, keyed by a stable id.

Pure data: no logic, no imports, no formatting. The CLI in `cli/` holds
the structure -- flags, dests, choices, defaults -- and looks its wording
up here, so a translation is a second catalog rather than a
second parser.

Ids are `{command}.{argument}.{kind}`, or `{command}.{kind}` for a
screen; the top-level parser is the command named `cli`, so nothing a
subcommand may later be called can collide with it. An argument that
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
    'cli.usage': 'btodo [<args>] <command>',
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
    # add
    'add.description': 'add a task to a list, or under a parent task',
    'add.help': 'for details use add --help',
    'add.list.metavar': 'list',
    'add.list.help': "the list's filename stem, e.g. chores for chores.md",
    'add.title.metavar': 'title',
    'add.title.help': 'the task title, without any [FIELD:] markup',
    'add.priority.help': 'priority multiplier, 0 and up; absent reads as the'
    ' neutral 1',
    'add.loe.help': 'level of effort, a whole number of 1 or more',
    'add.due.help': 'due date, YYYY-MM-DD',
    'add.repeat.help': 'recurrence: Nd, Nw, weekly:DAY or monthly:N',
    'add.tags.help': 'comma-separated tags',
    'add.parent.help': 'add under this task, in the same list: its [ID:]'
    ' value, or part of its title',
    'add.description.help': 'the task description; each line of it is one'
    ' description line under the task',
    'add.attrs.help': 'attributes of the add: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'add.note.help': 'a note on the add; the attribute note',
    # show
    'show.description': 'show one item: its fields and its subtasks',
    'show.help': 'for details use show --help',
    'show.selector.metavar': 'selector',
    'show.selector.help': "the task's [ID:] value, or part of its title",
    # history
    'history.description': "list one task's completions, scratches and"
    ' reopens, and its other events that carry attributes, newest first,'
    ' from the journal',
    'history.help': 'for details use history --help',
    'history.selector.metavar': 'selector',
    'history.selector.help': "the task's [ID:] value, or part of its"
    ' current title; a finished task stays reachable',
    # update
    'update.description': 'change the fields or the title of one task',
    'update.help': 'for details use update --help',
    'update.selector.metavar': 'selector',
    'update.selector.help': "the task's [ID:] value, or part of its title",
    'update.priority.help': 'new priority multiplier, 0 and up',
    'update.due.help': 'new due date, YYYY-MM-DD; None removes it',
    'update.repeat.help': 'new recurrence: Nd, Nw, weekly:DAY or monthly:N;'
    ' None removes it',
    'update.tags.help': 'replacement comma-separated tags; None removes them',
    'update.title.help': 'new title, without any [FIELD:] markup',
    'update.description.help': 'new description, one description line per'
    ' line; None or an empty one clears it',
    'update.attrs.help': 'attributes of the update: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'update.note.help': 'a note on the update; the attribute note',
    'update.list.help': 'move the task and its subtasks to this list: the'
    " list's filename stem, e.g. chores for chores.md",
    'update.with_subtasks.help': 'reopen a closed task and each closed'
    ' subtask below it; without it, its subtasks stay closed',
    # done
    'done.description': 'close a task and log it to completed.md: complete'
    ' it, or scratch it',
    'done.help': 'for details use done --help',
    'done.selector.metavar': 'selector',
    'done.selector.help': "the task's [ID:] value, or part of its title",
    'done.date.help': 'the day the task was closed, YYYY-MM-DD; default today',
    'done.scratch.help': 'close the task without completing it; the log'
    ' records it as SCRATCHED',
    'done.attrs.help': 'attributes of the close: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
    'done.note.help': 'a note on the close, such as why it was scratched;'
    ' the attribute note',
    # note
    'note.description': 'record a note on an open task; the task does not'
    ' change',
    'note.help': 'for details use note --help',
    'note.selector.metavar': 'selector',
    'note.selector.help': "the task's [ID:] value, or part of its title",
    'note.text.metavar': 'text',
    'note.text.help': 'the note; the attribute note',
    'note.attrs.help': 'attributes of the note: key=value, ...;'
    ' a key is a lowercase identifier, a value may hold commas and =',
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
