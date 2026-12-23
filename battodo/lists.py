"""The todo lists of a source directory: which files, and how they show.

A file is a todo list if it holds an `## Open` heading (ADR 0004).
Every reader of a source directory finds its lists here.
"""

from functools import cached_property
from pathlib import Path

from batconf import Configuration

from .parser import TodoDocument

CATEGORY_ORDER = ['work', 'chores', 'study', 'career', 'events']
# What a rejected item count reports, wherever it was configured.
COUNT_ERROR = 'the item count must be a whole number of 1 or more'
# The values `view.all` takes: off, then on.
SWITCHES = ('false', 'true')


def discover_lists(directory: Path) -> list[Path]:
    """Every markdown file in `directory` that is a todo list.

    The predicate is the presence of a `## Open` heading outside fenced
    code, so an ad-hoc list such as backlog.md is found, while SCHEMA.md,
    CLAUDE.md and the differently-formatted completed.md are not.

    Parked lists are included -- opting out of *views* is not opting out
    of existing, and a mutation must still reach them.
    """
    if not directory.is_dir():
        return []
    found: list[Path] = []
    for path in directory.glob('*.md'):
        document = TodoDocument(path.read_text())
        if document.open_headings:
            found.append(path)
    return sorted(found)


class TodoSource:
    """The todo lists of one source directory, read once.

    One object answers from one snapshot. After a write, build a new one.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    @classmethod
    def from_config(cls, conf: Configuration) -> 'TodoSource':
        """Build the source that a resolved configuration names."""
        raise NotImplementedError

    @property
    def path(self) -> Path:
        """The source directory, `~` expanded."""
        raise NotImplementedError

    @cached_property
    def lists(self) -> list['TodoList']:
        """Every todo list, by file path.

        A file is a list if it holds a `## Open` heading outside fenced
        code. Parked lists are included: a write must still reach them.
        """
        raise NotImplementedError

    @property
    def _files(self) -> list['TodoList']:
        """Every markdown file of the source, read."""
        raise NotImplementedError

    @property
    def _paths(self) -> list[Path]:
        """Every markdown file of the source; none if it is missing."""
        raise NotImplementedError


class TodoList:
    """One markdown file of a source, as it was read."""

    def __init__(self, path: Path, text: str) -> None:
        self.path = path
        self._text = text

    @property
    def name(self) -> str:
        """The name of the list: its file's name without the extension."""
        raise NotImplementedError

    @cached_property
    def document(self) -> TodoDocument:
        """The file, parsed.

        Part of the snapshot: a writer edits a document of its own.
        """
        raise NotImplementedError

    @property
    def parked(self) -> bool:
        """Whether the list opts out of views."""
        raise NotImplementedError

    @property
    def order(self) -> tuple[int, str]:
        """Where the list sorts among the others in a view."""
        raise NotImplementedError


def category_order(name: str) -> tuple[int, str]:
    """Where a category sorts among the others.

    The named categories lead, in their own order; everything else
    follows alphabetically, which is the only order an ad-hoc list can
    be given.
    """
    known = name in CATEGORY_ORDER
    return (
        CATEGORY_ORDER.index(name) if known else len(CATEGORY_ORDER),
        name,
    )


def item_count(value: str) -> int:
    """Decode a count of items, from whichever source configured it.

    Raises
    ------
    ValueError
        The value is not a whole number of one or more.
    """
    count = int(value) if value.isdecimal() else 0
    if count < 1:
        raise ValueError(f'{COUNT_ERROR}: {value}')
    return count


def full_view(value: str) -> bool:
    """Decode whether a view is the full view, from `view.all`.

    Raises
    ------
    ValueError
        The value is not one of SWITCHES.
    """
    if value not in SWITCHES:
        raise ValueError(
            f'unknown view.all value {value!r}; '
            f'choose one of {", ".join(SWITCHES)}'
        )
    return value == 'true'
