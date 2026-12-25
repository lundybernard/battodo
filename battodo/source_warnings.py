"""The warnings on a source, for the call that a UI makes next.

`lib` exports both functions, and a UI imports them from there.
"""

from batconf import Configuration

from .journal import Journal
from .lists import TodoSource
from .replay import SourceReplay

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
        'get_lists',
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
        'get_closed_tasks',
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
        The name of the function of `lib` that the UI calls next, such as
        `get_history`.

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
        The name of the function of `lib` that the UI calls next, such as
        `get_view`.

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
