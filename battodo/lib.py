"""The functions a UI calls to do one whole job.

Each takes the resolved configuration when it reads one, then the
command inputs as keyword arguments, and returns finished output, so a
UI holds only its own input and display. A keyword of None means that
the input was not given. A script imports the same functions.

Each function but `init_source` that takes the configuration raises
UninitializedError where the configured directory is no source. Each one,
`init_source` included, raises RefusalError where the configuration names
the source by an old name, and where a path of btodo inside the source is
a symbolic link.

Every code path a UI executes runs through this module. The names its
own input handling needs are re-exported here: the periods, the
formats, the count check, and the refusals. Startup wiring stays out: a
UI reads its logging configuration from `logconf`.

Each function that writes holds the lock of the source from its first
read to its last write, and raises LockedError where another process
keeps the lock. A `Task` or a `Backfill` built before the lock reads no
list until it writes.
"""

from datetime import datetime
from importlib.resources import files

from batconf import Configuration

from .completed import DEFAULT_PERIOD, PERIODS, Digest
from .history import TaskHistory
from .item import Item
from .journal import Journal
from .lists import TodoSource, item_count, source_path
from .lock import LockedError, SourceLock
from .mutate import (
    Addition,
    Backfill,
    ListCreation,
    ListUpdate,
    Reopen,
    Update,
)
from .present import (
    DigestJsonView,
    DigestView,
    HistoryJsonView,
    HistoryView,
    ItemJsonView,
    ItemView,
    SelectionJsonView,
    View,
)
from .refusal import (
    NestedMoveError,
    OpenTaskError,
    RefusalError,
    RepeatingSubtaskError,
    UninitializedError,
)
from .replay import SourceReplay
from .supplied import SuppliedAttributes, SuppliedEdit
from .task import Task
from .view import Selection

__all__ = [
    'DEFAULT_PERIOD',
    'FORMATS',
    'PERIODS',
    'LockedError',
    'NestedMoveError',
    'OpenTaskError',
    'RefusalError',
    'RepeatingSubtaskError',
    'UninitializedError',
    'add_item',
    'add_subtask',
    'annotate_item',
    'backfill_items',
    'complete_item',
    'create_list',
    'get_completed',
    'get_history',
    'get_item',
    'get_journal_warning',
    'get_list_warnings',
    'get_manual',
    'get_view',
    'init_source',
    'item_count',
    'update_item',
    'update_list',
]

# The output forms a command that prints can take.
FORMATS = ('text', 'json')
# The manual for an agent that operates btodo: a resource of this package.
_MANUAL = 'SKILL.md'
# The line that closes the YAML frontmatter at the head of the manual.
# No newline precedes the opening line, so the first match is the close.
_FRONTMATTER_END = '\n---\n'
# The calls that read the lists: the views, and each write.
_LIST_CALLS = frozenset(
    {
        'add_item',
        'add_subtask',
        'annotate_item',
        'backfill_items',
        'complete_item',
        'create_list',
        'get_item',
        'get_view',
        'update_item',
        'update_list',
    }
)
# The calls that take the journal warning on every source.
_JOURNAL_CALLS = frozenset(
    {
        'add_item',
        'add_subtask',
        'annotate_item',
        'backfill_items',
        'complete_item',
        'create_list',
        'get_history',
        'update_item',
        'update_list',
    }
)


def get_journal_warning(conf: Configuration, *, call: str) -> str | None:
    """The warning on each line of the journal that holds no event.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    call : str
        The name of the function of this module that the UI calls next,
        such as `get_history`.

    Returns
    -------
    str or None
        One line with the path of the journal and the number of each
        line. None when every line holds an event, and for a call that
        does not take this warning here: `get_list_warnings` gives a view
        its journal warning.
    """
    if call not in _JOURNAL_CALLS:
        return None
    return _journal_warning(TodoSource.from_config(conf).journal)


def get_list_warnings(conf: Configuration, *, call: str) -> list[str]:
    """The warning on each list file that btodo does not read as it stands.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    call : str
        The name of the function of this module that the UI calls next,
        such as `get_view`.

    Returns
    -------
    list[str]
        One line for each list file that differs from the journal, or that
        the journal does not know. The journal warning comes first, where
        the journal has an unreadable line and `get_journal_warning` gives
        the call none. Empty for a source with no import, and for a call
        that reads no list.
    """
    if call not in _LIST_CALLS:
        return []
    source = TodoSource.from_config(conf)
    found = SourceReplay(source).warnings
    if call in _JOURNAL_CALLS or not source.imported:
        return found
    skipped = _journal_warning(source.journal)
    return [skipped, *found] if skipped else found


def _journal_warning(journal: Journal) -> str | None:
    """The warning on each unreadable line of `journal`, or None."""
    if not journal.unreadable:
        return None
    return (
        f'warning: {journal.path}: skipped each unreadable line: '
        f'{journal.unreadable}'
    )


def _is_json(conf: Configuration) -> bool:
    """Whether the configuration asks for the machine-readable form.

    Raises
    ------
    RefusalError
        The configured format is not one of FORMATS.
    """
    form = conf.format
    if form not in FORMATS:
        raise RefusalError(
            f'unknown format {form!r}; choose one of {", ".join(FORMATS)}',
            field='format',
        )
    return form == 'json'


def _supplied(fields: dict[str, str | None]) -> dict[str, str]:
    """The fields of `fields` that hold a value. None means not given."""
    return {
        name: value
        for name, value in fields.items()
            if value is not None
    }  # fmt: skip


def get_view(
    conf: Configuration,
    now: datetime,
    *,
    show_all: bool,
) -> str:
    """The view the configuration asks for.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. `format` chooses the form.
    now : datetime
        The clock, which decides both the active set and every rank.
    show_all : bool
        Whether to show every item, whatever the time window and the
        item count. False leaves the choice to `view.all`.

    Returns
    -------
    str
        The rendered view, or the selection as JSON, without a
        trailing newline.

    Raises
    ------
    SourceError
        The source holds no todo lists, and its history is not empty.
    RefusalError
        The configured item count is not a whole number of one or more,
        the configured format is not one of FORMATS, the configured
        due-date curve does not decode, or `view.all` is not true or
        false.
    """
    selection = Selection.from_config(conf, now, show_all=show_all)
    if _is_json(conf):
        return SelectionJsonView(selection).json
    return View(selection).text


def get_completed(conf: Configuration, now: datetime, *, period: str) -> str:
    """The completed digest of `period`.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. `format` chooses the form.
    now : datetime
        The clock, whose local day ends the period.
    period : str
        One of PERIODS.

    Returns
    -------
    str
        The rendered digest, or the digest as JSON, without a trailing
        newline.

    Raises
    ------
    CompletedError
        The source directory holds no completed log.
    RefusalError
        `period` has no definition, or the configured format is not
        one of FORMATS.
    """
    digest = Digest.from_config(conf, now, period=period)
    if _is_json(conf):
        return DigestJsonView(digest).json
    return DigestView(digest).text


def get_item(conf: Configuration, now: datetime, *, selector: str) -> str:
    """The one item `selector` names.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. `format` chooses the form.
    now : datetime
        The clock, whose local day decides the rank.
    selector : str
        Names the item.

    Returns
    -------
    str
        The rendered item, or the item as JSON, without a trailing
        newline.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task.
    RefusalError
        The configured format is not one of FORMATS, or the configured
        due-date curve does not decode.
    """
    item = Item.from_config(conf, now, selector=selector)
    if _is_json(conf):
        return ItemJsonView(item).json
    return ItemView(item).text


def get_history(conf: Configuration, now: datetime, *, selector: str) -> str:
    """The history of the task `selector` names, from the journal.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. `format` chooses the form.
    now : datetime
        The clock, whose zone decides the local day of each event.
    selector : str
        Names the task: its id, or a part of its current title.

    Returns
    -------
    str
        The rendered history, or the history as JSON, without a
        trailing newline.

    Raises
    ------
    RefusalError
        The selector does not name exactly one task in the journal, or
        the configured format is not one of FORMATS.
    SelectionError
        The selector is empty.
    """
    history = TaskHistory.from_config(conf, now, selector=selector)
    if _is_json(conf):
        return HistoryJsonView(history).json
    return HistoryView(history).text


def add_item(
    conf: Configuration,
    now: datetime,
    *,
    list_name: str,
    title: str,
    priority: str | None = None,
    loe: str | None = None,
    due: str | None = None,
    repeat: str | None = None,
    tags: str | None = None,
    description: str | None = None,
    attrs: str | None = None,
    note: str | None = None,
) -> str:
    """Write a new top-level task to a list.

    Only the field inputs that are not None are written.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day is the add date.
    list_name : str
        The list that receives the task.
    title : str
        The title of the task.
    priority, loe, due, repeat, tags : str or None
        The values of the `P`, `LOE`, `DUE`, `REPEAT` and `TAGS`
        fields.
    description : str or None
        The description of the task, one description line per line.
    attrs : str or None
        The attributes of the add, as `key=value` segments.
    note : str or None
        A note, which enters the attributes under the key `note`.

    Returns
    -------
    str
        The written entry and the file that holds it, one per line.

    Raises
    ------
    ListError
        `list_name` names no list.
    RefusalError
        The attributes do not read, a supplied field is refused, the
        title or a description line is refused, or the list changed since
        the read. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    checked = SuppliedAttributes(attrs, note).checked
    fields = _supplied(
        {
            'P': priority,
            'LOE': loe,
            'DUE': due,
            'REPEAT': repeat,
            'TAGS': tags,
        }
    )
    with SourceLock.from_config(conf):
        addition = Addition(
            TodoSource.from_config(conf),
            list_name,
            title,
            fields,
            now.date(),
            description=description,
            attrs=checked,
        )
        addition.write()
    return f'{addition.entry}\n{addition.path}'


def add_subtask(
    conf: Configuration,
    now: datetime,
    *,
    selector: str,
    title: str,
    loe: str | None = None,
    due: str | None = None,
    repeat: str | None = None,
    tags: str | None = None,
    description: str | None = None,
    attrs: str | None = None,
    note: str | None = None,
) -> str:
    """Write a subtask below the task `selector` names, in its list.

    Only the field inputs that are not None are written. A subtask
    carries no priority and no add date.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day validates a `REPEAT`.
    selector : str
        Names the parent, at any depth.
    title : str
        The title of the subtask.
    loe, due, repeat, tags : str or None
        The values of the `LOE`, `DUE`, `REPEAT` and `TAGS` fields.
    description : str or None
        The description of the subtask, one description line per line.
    attrs : str or None
        The attributes of the add, as `key=value` segments.
    note : str or None
        A note, which enters the attributes under the key `note`.

    Returns
    -------
    str
        The written entry and the file that holds it, one per line.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task.
    RefusalError
        The attributes do not read, a supplied field is refused, the
        title or a description line is refused, or the list changed since
        the read. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    checked = SuppliedAttributes(attrs, note).checked
    fields = _supplied(
        {'LOE': loe, 'DUE': due, 'REPEAT': repeat, 'TAGS': tags}
    )
    parent = Task.from_config(conf, now, selector=selector)
    with SourceLock.from_config(conf):
        addition = parent.add_subtask(
            title,
            fields,
            description=description,
            attrs=checked,
        )
    return f'{addition.entry}\n{addition.path}'


def update_item(
    conf: Configuration,
    now: datetime,
    *,
    selector: str,
    title: str | None = None,
    priority: str | None = None,
    due: str | None = None,
    repeat: str | None = None,
    tags: str | None = None,
    description: str | None = None,
    attrs: str | None = None,
    note: str | None = None,
    list_name: str | None = None,
    with_subtasks: bool = False,
) -> str:
    """Rewrite the task `selector` names, or reopen it once closed.

    The selector names an open task, or else a closed task in the
    journal, which the update reopens (ADR 0025). A reopen with no
    other input reopens the task unchanged. Only the inputs that change
    the task are written: a value the task holds is no change. A
    `REPEAT` leaves `DUE` as it is, and takes effect at the next
    completion (ADR 0028).

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day validates a `REPEAT`, and whose zone
        reads the days of the journal.
    selector : str
        Names the task.
    title : str or None
        The new title.
    priority, due, repeat, tags : str or None
        The new values of the `P`, `DUE`, `REPEAT` and `TAGS` fields. A
        `due`, `repeat` or `tags` of `None`, the word, removes its field.
    description : str or None
        The new description, one description line per line. An empty
        one, or `None`, the word, clears the description.
    attrs : str or None
        The attributes of the update, as `key=value` segments.
    note : str or None
        A note, which enters the attributes under the key `note`.
    list_name : str or None
        The list the task moves to. Only a top-level task moves.
    with_subtasks : bool
        Whether a reopen opens each closed subtask below the task too.
        An open task refuses it.

    Returns
    -------
    str
        The written entry and the file that holds it, one per line.

    Raises
    ------
    ListError
        `list_name` names no list.
    SelectionError
        The selector is empty, names several open tasks, or names no
        open task and no closed task.
    RefusalError
        The attributes do not read, nothing named changes an open
        task, the task cannot carry a field, a supplied value is
        refused, the title or a description line is refused, or a list
        to write changed since the read.
        A reopen also refuses a journal with an unreadable line, several
        closed tasks, and a subtask line that no list and no record
        holds. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    checked = SuppliedAttributes(attrs, note).checked
    task = Task.from_config(conf, now, selector=selector)
    fields = _supplied(
        {'P': priority, 'DUE': due, 'REPEAT': repeat, 'TAGS': tags}
    )
    edit = SuppliedEdit(fields, title, description, now.date(), list_name)
    update: Update | Reopen
    with SourceLock.from_config(conf):
        if task.selection.records:
            update = task.update(
                edit,
                attrs=checked,
                with_subtasks=with_subtasks,
            )
        else:
            update = task.reopen(
                edit,
                attrs=checked,
                with_subtasks=with_subtasks,
            )
    return f'{update.entry}\n{update.path}'


def complete_item(
    conf: Configuration,
    now: datetime,
    *,
    selector: str,
    date: str | None = None,
    scratch: bool = False,
    attrs: str | None = None,
    note: str | None = None,
) -> str:
    """Complete the task `selector` names, or scratch it.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day stamps the log when `date` is None.
    selector : str
        Names the task.
    date : str or None
        The ISO day the task was closed.
    scratch : bool
        Close the task without completing it: the log records it as
        SCRATCHED.
    attrs : str or None
        The attributes of the close, as `key=value` segments.
    note : str or None
        A note, which enters the attributes under the key `note`.

    Returns
    -------
    str
        The logged entries, one per line.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task.
    RepeatError
        A completed recurring task carries a `[REPEAT:]` btodo cannot
        read, or one whose next date passes the year 9999. Raised
        before anything is written.
    RefusalError
        The attributes do not read, `date` is not an ISO date, an open
        subtask below the task repeats, or the list changed since the
        read. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    checked = SuppliedAttributes(attrs, note).checked
    task = Task.from_config(conf, now, selector=selector, date=date)
    with SourceLock.from_config(conf):
        completion = task.complete(attrs=checked, scratched=scratch)
    return '\n'.join(completion.entries)


def annotate_item(
    conf: Configuration,
    now: datetime,
    *,
    selector: str,
    text: str | None = None,
    attrs: str | None = None,
) -> str:
    """Note the task `selector` names.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day the task is read under.
    selector : str
        Names the task.
    text : str or None
        The note, which enters the attributes under the key `note`.
    attrs : str or None
        The attributes of the note, as `key=value` segments.

    Returns
    -------
    str
        The task line as written and the file that holds it, one per
        line.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task.
    RefusalError
        The attributes do not read, the note carries nothing, or the
        list changed since the read. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    checked = SuppliedAttributes(attrs, text, 'text').checked
    task = Task.from_config(conf, now, selector=selector)
    with SourceLock.from_config(conf):
        annotation = task.annotate(checked)
    return f'{annotation.entry}\n{annotation.path}'


def create_list(
    conf: Configuration, *, list_name: str, title: str | None = None
) -> str:
    """Make a new list with no task.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    list_name : str
        The name of the new list.
    title : str or None
        The title of the list. None takes the name.

    Returns
    -------
    str
        One line that names the file of the list.

    Raises
    ------
    RefusalError
        No list file can have the name, a list or a file has it already,
        the title is refused, or the source has list files that are not in
        the journal yet. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    with SourceLock.from_config(conf):
        creation = ListCreation(TodoSource.from_config(conf), list_name, title)
        creation.write()
    return f'created {creation.path}'


def update_list(
    conf: Configuration,
    *,
    list_name: str,
    title: str | None = None,
    parked: bool | None = None,
) -> str:
    """Change the title or the parked mark of a list.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    list_name : str
        Names the list.
    title : str or None
        The new title.
    parked : bool or None
        Whether the list opts out of views.

    Returns
    -------
    str
        One line that names the file of the list.

    Raises
    ------
    ListError
        `list_name` names no list.
    RefusalError
        Nothing named changes the list, the title is refused, btodo cannot
        take the parked mark out, or the source has list files that are not
        in the journal yet. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    with SourceLock.from_config(conf):
        source = TodoSource.from_config(conf)
        update = ListUpdate(source, list_name, title, parked)
        update.write()
    return f'updated {update.path}'


def backfill_items(conf: Configuration, now: datetime) -> str:
    """Stamp an add date on every task in the source that lacks one.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day is stamped.

    Returns
    -------
    str
        A count for each list that changed, one per line, by list
        name. A run that stamped nothing says so instead.

    Raises
    ------
    RefusalError
        A list changed since the read. When it changed during the
        writes, the lists written before it keep their stamps.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    backfill = Backfill(TodoSource.from_config(conf), now.date())
    with SourceLock.from_config(conf):
        backfill.write()
    stamped = backfill.lists
    if not stamped:
        return 'nothing to backfill'
    return '\n'.join(
        f'{listed.path.name}: stamped {len(listed.tasks)}'
        for listed in stamped
    )


def init_source(conf: Configuration) -> str:
    """Make the configured directory a source, and leave its lists as they are.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.

    Returns
    -------
    str
        One line that names the directory. On an initialized source it
        says so, and nothing changes.

    Raises
    ------
    RefusalError
        The configuration names the source by an old name, or a path of
        btodo in the directory is a symbolic link.
    OSError
        The directory or its history file cannot be created.
    """
    source = TodoSource(source_path(conf))
    source.refuse_links()
    if source.initialized:
        return f'{source.path.resolve()} is already initialized'
    source.initialize()
    return f'initialized {source.path.resolve()}'


def get_manual() -> str:
    """The manual for an agent that operates btodo, as the package holds it.

    Returns
    -------
    str
        The manual from its title on: without its YAML frontmatter, and
        without a trailing newline.
    """
    manual = files(__package__).joinpath(_MANUAL).read_text(encoding='utf-8')
    return manual.partition(_FRONTMATTER_END)[2].strip()
