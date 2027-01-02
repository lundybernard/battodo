"""The functions a UI calls to do one whole job.

Each takes the resolved configuration when it reads one, then the
command inputs as keyword arguments. A keyword of None means that the
input was not given. A script imports the same functions.

`get_view`, `get_item`, `get_history` and `get_completed` each return an
object, and the UI chooses its presenter. `get_lists` and
`get_closed_tasks` each return a list of objects that have no presenter.
Every file read and every refusal of such a read happens inside the call.

Each function that writes returns a receipt (`receipt`). The UI chooses
its presenter, and shows each warning that the receipt holds.

Each function but `init_source` that takes the configuration raises
UninitializedError where the configured directory is no source. Each one,
`init_source` included, raises RefusalError where the configuration names
the source by an old name, and where a path of btodo inside the source is
a symbolic link.

Each function that takes `front_end` raises RefusalError for a `front_end`
or a configured `actor` that no record can hold, before it reads the
source. No other function checks `actor`.

Every code path a UI executes runs through this module. The names its
own input handling needs are re-exported here: the periods, the count
check, the word that clears a field, the type of `front_end`, and the
refusals. Layout and startup wiring stay out: a UI imports the presenters
from `present`, and its logging configuration from `logconf`.

Each function that writes holds the lock of the source from its first
read to its last write, and raises LockedError where another process
keeps the lock. A `Task` or a `Backfill` built before the lock reads no
list until it writes.
"""

from datetime import datetime
from importlib.resources import files

from batconf import Configuration

from .author import Author, FrontEnd
from .completed import DEFAULT_PERIOD, PERIODS, Digest
from .history import TaskHistory, TaskStream
from .item import Item
from .lists import TodoSource, item_count, source_path
from .lock import LockedError, SourceLock
from .mutate import (
    Addition,
    Backfill,
    LastSubtask,
    ListCreation,
    ListUpdate,
    Reopen,
    Update,
)
from .receipt import (
    BackfillReceipt,
    ListReceipt,
    SourceReceipt,
    TaskReceipt,
)
from .refusal import (
    LastSubtaskError,
    NestedMoveError,
    OpenTaskError,
    RefusalError,
    RepeatingSubtaskError,
    UninitializedError,
)
from .source_warnings import get_journal_warning, get_list_warnings
from .supplied import (
    CLEAR_TOKEN,
    SuppliedAttributes,
    SuppliedDay,
    SuppliedEdit,
)
from .task import Task
from .view import Category, Selection

__all__ = [
    'CLEAR_TOKEN',
    'DEFAULT_PERIOD',
    'PERIODS',
    'FrontEnd',
    'LastSubtaskError',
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
    'get_closed_tasks',
    'get_completed',
    'get_history',
    'get_item',
    'get_journal_warning',
    'get_list_warnings',
    'get_lists',
    'get_manual',
    'get_view',
    'init_source',
    'item_count',
    'update_item',
    'update_list',
]

# The manual for an agent that operates btodo: a resource of this package.
_MANUAL = 'SKILL.md'
# The line that closes the YAML frontmatter at the head of the manual.
# No newline precedes the opening line, so the first match is the close.
_FRONTMATTER_END = '\n---\n'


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
) -> Selection:
    """The view the configuration asks for.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration.
    now : datetime
        The clock, which decides both the active set and every rank.
    show_all : bool
        Whether to show every item, whatever the time window and the
        item count. False leaves the choice to `view.all`.

    Returns
    -------
    Selection
        The selection: the active categories, and the rows of each
        category that the view shows.

    Raises
    ------
    SourceError
        The source holds no todo lists, and its history is not empty.
    RefusalError
        The configured item count is not a whole number of one or more,
        the configured windows or the configured due-date curve do not
        decode, or `view.all` is not true or false.
    """
    selection = Selection.from_config(conf, now, show_all=show_all)
    # The values that can refuse, in the order of their refusals.
    _ = (selection.active, selection.categories)
    return selection


def get_completed(
    conf: Configuration, now: datetime, *, period: str
) -> Digest:
    """The completed digest of `period`.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose local day ends the period.
    period : str
        One of PERIODS.

    Returns
    -------
    Digest
        The digest: the days it covers, and its records by category.

    Raises
    ------
    CompletedError
        The source directory holds no completed log.
    RefusalError
        `period` has no definition.
    """
    digest = Digest.from_config(conf, now, period=period)
    # The values that can refuse, in the order of their refusals.
    _ = (digest.start, digest.groups)
    return digest


def get_item(
    conf: Configuration,
    now: datetime,
    *,
    selector: str,
    exact_id: bool = False,
) -> Item:
    """The one item `selector` names.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration.
    now : datetime
        The clock, whose local day decides the rank.
    selector : str
        Names the item.
    exact_id : bool
        Whether the selector must be the exact id of the item. A part of
        a title then does not count (ADR 0041).

    Returns
    -------
    Item
        The item: its list, its fields, its rank and its subtasks.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task. With `exact_id`,
        no open task has it as its id.
    RefusalError
        The configured due-date curve does not decode.
    """
    item = Item.from_config(conf, now, selector=selector)
    if exact_id:
        item.require_id()
    # The values that can refuse, in the order of their refusals.
    _ = (item.node, item.rank)
    return item


def get_history(
    conf: Configuration,
    now: datetime,
    *,
    selector: str,
    exact_id: bool = False,
) -> TaskHistory:
    """The history of the task `selector` names, from the journal.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose zone decides the local day of each event.
    selector : str
        Names the task: its id, or a part of its current title.
    exact_id : bool
        Whether the selector must be the exact id of a task, open or
        closed. A part of a title then does not count (ADR 0041).

    Returns
    -------
    TaskHistory
        The history: the id and the title of the task, and its entries.

    Raises
    ------
    RefusalError
        The selector does not name exactly one task in the journal, or the
        recorded day of an entry is no date.
    SelectionError
        The selector is empty. With `exact_id`, no task in the journal has
        it as its id.
    """
    history = TaskHistory.from_config(conf, now, selector=selector)
    if exact_id:
        history.require_id()
    # The values that can refuse, in the order of their refusals.
    _ = (history.title, history.entries)
    return history


def get_lists(conf: Configuration, now: datetime) -> list[Category]:
    """Each list, with every open top-level task, whatever a view shows.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration.
    now : datetime
        The clock, whose local day decides every rank.

    Returns
    -------
    list[Category]
        One category per list, in display order. A parked list and a list
        with no open task are there too.

    Raises
    ------
    SourceError
        The source holds no todo lists, and its history is not empty.
    RefusalError
        The configured item count is not a whole number of one or more,
        `view.all` is not true or false, or the configured due-date curve
        does not decode.
    """
    selection = Selection.from_config(conf, now, show_all=True)
    # Each category sorts its rows here, and keeps them.
    for category in selection.every_category:
        _ = category.rows
    return selection.every_category


def get_closed_tasks(conf: Configuration, now: datetime) -> list[TaskStream]:
    """Each closed task of the journal, a closed subtask too.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.
    now : datetime
        The clock, whose zone decides the local day of each event.

    Returns
    -------
    list[TaskStream]
        One stream per task, with its id and its last title, list and day.
        The one with the newest last event comes first.

    Raises
    ------
    RefusalError
        The recorded day of the last event of a closed task is no date.
    """
    source = TodoSource.from_config(conf)
    return TaskStream.closed_from_journal(source.journal, now.tzinfo)


def add_item(
    conf: Configuration,
    now: datetime,
    *,
    front_end: FrontEnd,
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
) -> TaskReceipt:
    """Write a new top-level task to a list.

    Only the field inputs that are not None are written.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    now : datetime
        The clock, whose local day is the add date.
    front_end : FrontEnd
        The front end that writes.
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
    TaskReceipt
        The new task, its line, and the file that holds it.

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
    author = Author.from_config(conf, front_end)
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
        addition.write(author)
        return TaskReceipt.from_write(addition, [addition.entry])


def add_subtask(
    conf: Configuration,
    now: datetime,
    *,
    front_end: FrontEnd,
    selector: str,
    title: str,
    loe: str | None = None,
    due: str | None = None,
    repeat: str | None = None,
    tags: str | None = None,
    description: str | None = None,
    attrs: str | None = None,
    note: str | None = None,
    exact_id: bool = False,
) -> TaskReceipt:
    """Write a subtask below the task `selector` names, in its list.

    Only the field inputs that are not None are written. A subtask
    carries no priority and no add date.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    now : datetime
        The clock, whose local day validates a `REPEAT`.
    front_end : FrontEnd
        The front end that writes.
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
    exact_id : bool
        Whether the selector must be the exact id of the parent. A part
        of a title then does not count (ADR 0041).

    Returns
    -------
    TaskReceipt
        The new subtask, its line, and the file that holds it.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task, or it is the id
        of a closed one. With `exact_id`, no open task has it as its id.
    RefusalError
        The attributes do not read, a supplied field is refused, the
        title or a description line is refused, or the list changed since
        the read. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    author = Author.from_config(conf, front_end)
    checked = SuppliedAttributes(attrs, note).checked
    fields = _supplied(
        {'LOE': loe, 'DUE': due, 'REPEAT': repeat, 'TAGS': tags}
    )
    parent = Task.from_config(conf, now, selector=selector, refuse_closed=True)
    with SourceLock.from_config(conf):
        if exact_id:
            parent.selection.require_id()
        addition = parent.add_subtask(
            title,
            fields,
            description=description,
            attrs=checked,
            author=author,
        )
        return TaskReceipt.from_write(addition, [addition.entry])


def update_item(
    conf: Configuration,
    now: datetime,
    *,
    front_end: FrontEnd,
    selector: str,
    title: str | None = None,
    priority: str | None = None,
    loe: str | None = None,
    due: str | None = None,
    repeat: str | None = None,
    tags: str | None = None,
    description: str | None = None,
    attrs: str | None = None,
    note: str | None = None,
    list_name: str | None = None,
    date: str | None = None,
    with_subtasks: bool = False,
    reopen: bool = True,
    exact_id: bool = False,
) -> TaskReceipt:
    """Rewrite the task `selector` names, or reopen it once closed.

    The selector names an open task, or else a closed task in the
    journal, which the update reopens (ADR 0025). A reopen with no
    other input reopens the task unchanged. Only the inputs that change
    the task are written: a value the task holds is no change. The
    attributes of an open task are recorded without a change too. A
    `REPEAT` leaves `DUE` as it is, and takes effect at the next
    completion (ADR 0028).

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    now : datetime
        The clock, whose local day validates a `REPEAT`, and whose zone
        reads the days of the journal.
    front_end : FrontEnd
        The front end that writes.
    selector : str
        Names the task.
    title : str or None
        The new title.
    priority, loe, due, repeat, tags : str or None
        The new values of the `P`, `LOE`, `DUE`, `REPEAT` and `TAGS`
        fields. A `None`, the word, removes any of them but the `P`.
    description : str or None
        The new description, one description line per line. An empty
        one, or `None`, the word, clears the description.
    attrs : str or None
        The attributes of the update, as `key=value` segments.
    note : str or None
        A note, which enters the attributes under the key `note`.
    list_name : str or None
        The list the task moves to. Only a top-level task moves.
    date : str or None
        The ISO day that the change is for. The history dates a reopen,
        and an update with attributes, by it. None leaves the local day
        of the write.
    with_subtasks : bool
        Whether a reopen opens each closed subtask below the task too.
        An open task refuses it.
    reopen : bool
        Whether the update can reopen a closed task. With False, the
        selector is the exact id of an open task, and a part of a title
        does not count (ADR 0039).
    exact_id : bool
        Whether the selector must be the exact id of the task, open or
        closed. A part of a title then does not count (ADR 0048).

    Returns
    -------
    TaskReceipt
        The task, its line as written, the file that holds it, and the
        day given.

    Raises
    ------
    ListError
        `list_name` names no list.
    SelectionError
        The selector is empty, names several open tasks, or names no
        open task and no closed task. With `reopen` False, no open task
        has the selector as its id. With `exact_id`, no open task and no
        closed one has it, or more than one closed line holds the id of a
        task that would open.
    RefusalError
        The attributes do not read, nothing named changes an open task
        and no attribute is given, the task cannot carry a field, a
        supplied value is refused, the title or a description line is
        refused, or a list to write changed since the read.
        `date` is not an ISO date.
        A reopen also refuses a journal with an unreadable line, several
        closed tasks, a subtask line that no list and no record holds,
        and, where several closed tasks match, a recorded day that is no
        date. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    author = Author.from_config(conf, front_end)
    checked = SuppliedAttributes(attrs, note).checked
    task = Task.from_config(conf, now, selector=selector)
    day = SuppliedDay('change date', date).checked
    fields = _supplied(
        {
            'P': priority,
            'LOE': loe,
            'DUE': due,
            'REPEAT': repeat,
            'TAGS': tags,
        }
    )
    edit = SuppliedEdit(fields, title, description, now.date(), list_name)
    update: Update | Reopen
    with SourceLock.from_config(conf):
        if not reopen:
            task.selection.require_id()
        if task.selection.records and (
            not exact_id or task.selection.has_open_id
        ):
            update = task.update(
                edit,
                attrs=checked,
                with_subtasks=with_subtasks,
                day=day,
                author=author,
            )
        else:
            update = task.reopen(
                edit,
                attrs=checked,
                with_subtasks=with_subtasks,
                day=day,
                exact_id=exact_id,
                author=author,
            )
        return TaskReceipt.from_write(update, [update.entry], day)


def complete_item(
    conf: Configuration,
    now: datetime,
    *,
    front_end: FrontEnd,
    selector: str,
    date: str | None = None,
    scratch: bool = False,
    attrs: str | None = None,
    note: str | None = None,
    exact_id: bool = False,
    last_subtask: LastSubtask = 'finish',
) -> TaskReceipt:
    """Complete the task `selector` names, or scratch it.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    now : datetime
        The clock, whose local day stamps the log when `date` is None.
    front_end : FrontEnd
        The front end that writes.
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
    exact_id : bool
        Whether the selector must be the exact id of the task. A part of
        a title then does not count (ADR 0041).
    last_subtask : LastSubtask
        What to do where the close of a subtask also completes its
        top-level task: 'finish' writes every close, and 'refuse' raises
        LastSubtaskError (ADR 0043). A scratch completes no other task,
        so 'refuse' does not stop it.

    Returns
    -------
    TaskReceipt
        The log records, and the file of the list. The task is None,
        unless its completion repeats it: it is then open, with its next
        due date. It is None there too when the read after the write fails.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task, or it is the id
        of a closed one. With `exact_id`, no open task has it as its id.
    RepeatError
        A completed recurring task carries a `[REPEAT:]` btodo cannot
        read, or one whose next date passes the year 9999. Raised
        before anything is written.
    RefusalError
        The attributes do not read, `date` is not an ISO date, an open
        subtask below the task repeats, or the list changed since the
        read. Raised before anything is written.
    LastSubtaskError
        `last_subtask` is 'refuse', and the close of the subtask also
        completes its top-level task. Raised before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    author = Author.from_config(conf, front_end)
    checked = SuppliedAttributes(attrs, note).checked
    task = Task.from_config(
        conf, now, selector=selector, date=date, refuse_closed=True
    )
    with SourceLock.from_config(conf):
        if exact_id:
            task.selection.require_id()
        completion = task.complete(
            attrs=checked,
            scratched=scratch,
            last_subtask=last_subtask,
            author=author,
        )
        return TaskReceipt.from_write(completion, completion.entries)


def annotate_item(
    conf: Configuration,
    now: datetime,
    *,
    front_end: FrontEnd,
    selector: str,
    text: str | None = None,
    attrs: str | None = None,
    date: str | None = None,
    exact_id: bool = False,
) -> TaskReceipt:
    """Note the task `selector` names.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    now : datetime
        The clock, whose local day the task is read under.
    front_end : FrontEnd
        The front end that writes.
    selector : str
        Names the task.
    text : str or None
        The note, which enters the attributes under the key `note`.
    attrs : str or None
        The attributes of the note, as `key=value` segments.
    date : str or None
        The ISO day that the note is for. The history dates the note by
        it. None leaves the local day of the write.
    exact_id : bool
        Whether the selector must be the exact id of the task. A part of
        a title then does not count (ADR 0041).

    Returns
    -------
    TaskReceipt
        The task, its line as written, the file that holds it, and the
        day given.

    Raises
    ------
    SelectionError
        The selector does not name exactly one open task, or it is the id
        of a closed one. With `exact_id`, no open task has it as its id.
    RefusalError
        The attributes do not read, `date` is not an ISO date, the note
        carries nothing, or the list changed since the read. Raised
        before anything is written.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    author = Author.from_config(conf, front_end)
    checked = SuppliedAttributes(attrs, text, 'text').checked
    task = Task.from_config(conf, now, selector=selector, refuse_closed=True)
    day = SuppliedDay('note date', date).checked
    with SourceLock.from_config(conf):
        if exact_id:
            task.selection.require_id()
        annotation = task.annotate(checked, day=day, author=author)
        return TaskReceipt.from_write(annotation, [annotation.entry], day)


def create_list(
    conf: Configuration,
    *,
    front_end: FrontEnd,
    list_name: str,
    title: str | None = None,
) -> ListReceipt:
    """Make a new list with no task.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    front_end : FrontEnd
        The front end that writes.
    list_name : str
        The name of the new list.
    title : str or None
        The title of the list. None takes the name.

    Returns
    -------
    ListReceipt
        The file of the list.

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
    author = Author.from_config(conf, front_end)
    with SourceLock.from_config(conf):
        creation = ListCreation(TodoSource.from_config(conf), list_name, title)
        creation.write(author)
    return ListReceipt(creation.path, creation.warnings)


def update_list(
    conf: Configuration,
    *,
    front_end: FrontEnd,
    list_name: str,
    title: str | None = None,
    parked: bool | None = None,
) -> ListReceipt:
    """Change the title or the parked mark of a list.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    front_end : FrontEnd
        The front end that writes.
    list_name : str
        Names the list.
    title : str or None
        The new title.
    parked : bool or None
        Whether the list opts out of views.

    Returns
    -------
    ListReceipt
        The file of the list.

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
    author = Author.from_config(conf, front_end)
    with SourceLock.from_config(conf):
        source = TodoSource.from_config(conf)
        update = ListUpdate(source, list_name, title, parked)
        update.write(author)
    return ListReceipt(update.path, update.warnings)


def backfill_items(
    conf: Configuration, now: datetime, *, front_end: FrontEnd
) -> BackfillReceipt:
    """Stamp an add date on every task in the source that lacks one.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory and the
        actor are read.
    now : datetime
        The clock, whose local day is stamped.
    front_end : FrontEnd
        The front end that writes.

    Returns
    -------
    BackfillReceipt
        The count of the stamped tasks of each list that changed.

    Raises
    ------
    RefusalError
        A list changed since the read. When it changed during the
        writes, the lists written before it keep their stamps.
    LockedError
        Another process keeps the lock of the source. Raised before
        anything is written.
    """
    author = Author.from_config(conf, front_end)
    backfill = Backfill(TodoSource.from_config(conf), now.date())
    with SourceLock.from_config(conf):
        backfill.write(author)
    return BackfillReceipt(backfill.stamped, backfill.warnings)


def init_source(conf: Configuration) -> SourceReceipt:
    """Make the configured directory a source, and leave its lists as they are.

    Parameters
    ----------
    conf : Configuration
        The resolved configuration. Only the source directory is read.

    Returns
    -------
    SourceReceipt
        The directory, and whether this call made it a source. Nothing
        changes in an initialized source.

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
        return SourceReceipt(source.path.resolve(), created=False)
    source.initialize()
    return SourceReceipt(source.path.resolve(), created=True)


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
