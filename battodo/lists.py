"""The todo lists of a source directory: which lists, and how they show.

Once the journal holds an import, it gives the lists (ADR 0009). Before
that, a file is a todo list if it holds an `## Open` heading (ADR 0004),
and its name can name a list.
Every reader of a source directory finds its lists here.
"""

from collections.abc import Iterator
from errno import ELOOP
from functools import cached_property
from operator import attrgetter
from os import stat
from os.path import realpath
from pathlib import Path
from sys import get_int_max_str_digits
from unicodedata import category

from batconf import Configuration

from .completed_log import COMPLETED_LOG
from .journal import JOURNAL_DIRNAME, JOURNAL_FILENAME, Journal, new_task_id
from .list_header import ListHeader
from .list_text import ListText
from .parser import TodoDocument
from .projection import IMPORTED_EVENT, ListState, Projection
from .refusal import RefusalError, UninitializedError
from .text_file import read_utf8

# The paths in a source that btodo uses as its own, beside the list files.
_OWN_NAMES = (
    JOURNAL_DIRNAME,
    f'{JOURNAL_DIRNAME}/{JOURNAL_FILENAME}',
    COMPLETED_LOG,
)
CATEGORY_ORDER = ['work', 'chores', 'study', 'career', 'events']
# What a rejected item count reports, wherever it was configured.
COUNT_ERROR = 'the item count must be a whole number of 1 or more'
# The values `view.all` takes: off, then on.
SWITCHES = ('false', 'true')


class TodoSource:
    """The todo lists and the journal of one source directory, read once.

    One object answers from one snapshot. After a write, build a new one.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._drawn_ids: set[str] = set()

    @classmethod
    def from_config(cls, conf: Configuration) -> 'TodoSource':
        """Build the source that a resolved configuration names.

        Raises
        ------
        RefusalError
            The configuration names the source by an old name, or
            `refuse_links` refuses the source.
        UninitializedError
            The directory holds no history file.
        """
        source = cls(source_path(conf))
        source.refuse_links()
        if not source.initialized:
            raise UninitializedError(source.path.resolve())
        return source

    def refuse_links(self) -> None:
        """Refuse a symbolic link at a path that btodo uses as its own.

        The directory itself can be a link, and so can each one above it.

        Raises
        ------
        RefusalError
            The error names the first link, below the path as it was given.
        """
        # A path can step back from a directory that is missing.
        for name in TodoSource(self.path.resolve()).links:
            raise RefusalError(
                f"'{self.path / name}' is a symbolic link, and btodo follows "
                'no link inside a source: remove the link, or put a file of '
                'your own in its place'
            )

    @property
    def links(self) -> Iterator[str]:
        """The name of each path of btodo in the source that is a link.

        An iterator, so that no read follows a link of the journal.
        """
        for name in _OWN_NAMES:
            if (self.path / name).is_symlink():
                yield name
        yield from self._linked_lists

    @property
    def _linked_lists(self) -> list[str]:
        """The file name of each list whose file is a link."""
        # Without a link, no command pays for a replay of the journal here.
        if not self._linked_files:
            return []
        if not self.imported:
            return [todo.path.name for todo in self._linked_file_lists]
        return [
            todo.path.name
            for todo in self._journal_lists
                if todo.path.is_symlink()
        ]  # fmt: skip

    @property
    def _linked_files(self) -> list[Path]:
        """Each path of `paths` that is a link."""
        return [path for path in self.paths if path.is_symlink()]

    @property
    def _linked_file_lists(self) -> list['TodoList']:
        """Each link whose target reads as a list."""
        return [
            todo
            for todo in map(read_list, self._linked_files)
                if todo and todo.document.open_headings
        ]  # fmt: skip

    @property
    def path(self) -> Path:
        """The source directory, `~` expanded."""
        return self._directory.expanduser()

    @property
    def initialized(self) -> bool:
        """Whether the directory holds a history file, the mark of a source."""
        # A path can step back from a directory that is missing.
        return self.journal.path.resolve().exists()

    def initialize(self) -> None:
        """Create an empty history file, and its directory where missing.

        Raises
        ------
        OSError
            A file, or a symbolic link to no directory, stands at a path to
            create, or the system refuses the create.
        """
        self.journal.path.parent.mkdir(parents=True, exist_ok=True)
        # A plain touch follows a link, and creates its target.
        self.journal.path.touch(exist_ok=False)

    @property
    def unused(self) -> bool:
        """Whether the directory is initialized, and its history is empty."""
        return self.initialized and not self.journal.text

    @cached_property
    def lists(self) -> list['TodoList']:
        """Every todo list, by file path.

        Once the journal holds an import, it gives each list and its text,
        and no list file counts (ADR 0009). Before that, the list files are
        the lists. Parked lists are included: a write must still reach them.
        """
        return self._journal_lists if self.imported else self.file_lists

    @property
    def _journal_lists(self) -> list['TodoList']:
        """Every list that the journal holds, by file path."""
        return sorted(
            [self._journal_list(state) for state in self.states.values()],
            key=attrgetter('path'),
        )

    def _journal_list(self, state: ListState) -> 'TodoList':
        """The list of `state`, at the path of its file."""
        return TodoList(
            self.path / f'{state.name}.md', ListText(state).text, state.parked
        )

    @property
    def states(self) -> dict[str, ListState]:
        """The state of each imported list that a file can hold, by name."""
        return {
            name: state
            for name, state in self._replayed.items()
                if names_a_list(name)
        }  # fmt: skip

    @property
    def skipped_names(self) -> list[str]:
        """Each name in the journal that cannot name a list file, sorted."""
        return sorted(
            name
            for name in self._replayed
                if not names_a_list(name)
        )  # fmt: skip

    @cached_property
    def _replayed(self) -> dict[str, ListState]:
        """The state of each list that the journal holds, by its name.

        Empty without an import. Then no event is replayed, so an odd
        record cannot stop a command that reads the files.
        """
        if not self.imported:
            return {}
        return Projection(self.journal.events).lists

    @property
    def imported(self) -> bool:
        """Whether the journal holds the import of a list.

        An import that btodo cannot read counts too: the list files must
        not take the place of the lists of a damaged journal.
        """
        return self._unreadable_import or any(
            event.get('type') == IMPORTED_EVENT
            for event in self.journal.events
        )

    @property
    def _unreadable_import(self) -> bool:
        """Whether the journal names an import, and has an unreadable line."""
        return (
            bool(self.journal.unreadable)
            and f'"type": "{IMPORTED_EVENT}"' in self.journal.text
        )

    def refuse_unimported(self) -> None:
        """Refuse list files that wait for the import into the journal.

        The first list record makes the journal the authority, and it then
        hides each list file.

        Raises
        ------
        RefusalError
            The source has a list file, and the journal holds no import.
        """
        if self.imported or not self.file_lists:
            return
        raise RefusalError(
            f'the lists in {self.path} are not in the journal yet: run '
            'scripts/import_lists.py from the btodo repository, then try again'
        )

    @cached_property
    def file_lists(self) -> list['TodoList']:
        """Every list file, by file path, whatever the journal holds.

        A file is a list if `paths` does not skip its name, and it holds
        a `## Open` heading outside fenced code.
        """
        return [
            todo
            for todo in self._files
                if todo.document.open_headings
        ]  # fmt: skip

    @property
    def _files(self) -> list['TodoList']:
        """Every file that can be a list by its name, read."""
        return [
            TodoList(path, read_utf8(path)) for path in self.unlinked_paths
        ]

    @property
    def unlinked_paths(self) -> list[Path]:
        """Each path of `paths` that is a file or a directory, and no link.

        A pipe or a device is left out, because its read can wait without an
        end. A directory stays, so that the error of its read names it.
        """
        return [
            path
            for path in self.paths
                if not path.is_symlink()
                and (path.is_file() or path.is_dir())
        ]  # fmt: skip

    @property
    def paths(self) -> list[Path]:
        """Every markdown file that can be a list by its name.

        The result is empty where the source is missing.
        """
        if not self.path.is_dir():
            return []
        return sorted(
            path
            for path in self.path.glob('*.md')
                if names_a_list(path.stem)
        )  # fmt: skip

    @cached_property
    def journal(self) -> Journal:
        """The journal of the source, to read.

        A write appends through a `Journal` of its own, because an
        append clears what a journal has read. The journal expands `~`
        where it reads its file.
        """
        return Journal(self._directory)

    def named(self, name: str) -> 'TodoList':
        """The list that carries `name`, a parked one included.

        Raises
        ------
        ListError
            No list carries the name.
        """
        found = [todo for todo in self.lists if todo.name == name]
        if not found:
            raise ListError(
                f'no list named {name!r} in {self.path}; '
                f'available: {self._names}',
                field='list_name',
            )
        return found[0]

    @property
    def _names(self) -> str:
        """The name of every list, as a refusal lists them."""
        return ', '.join(todo.name for todo in self.lists)

    def draw_task_id(self) -> str:
        """Draw a new id for a task of the source. No task there holds it."""
        task_id = new_task_id()
        while task_id in self._taken_ids:
            task_id = new_task_id()
        self._drawn_ids.add(task_id)
        return task_id

    @property
    def _taken_ids(self) -> set[str]:
        """Each id that the lists or the journal hold, or this source drew."""
        return self.journal.task_ids.union(
            self._drawn_ids,
            *(todo.document.task_ids for todo in self.lists),
        )


def names_a_list(name: str) -> bool:
    """Whether a list file of a source can have the name.

    A name from the journal can hold a separator, and its path then leaves
    the source. A control character can break the line of a message.
    """
    return (
        bool(name.strip())
        and name[0] != '.'
        and '/' not in name
        # Some file systems ignore the case of a name.
        and f'{name.casefold()}.md' != COMPLETED_LOG
        and 'Cc' not in map(category, name)
        and _fits_a_file(name)
    )


def _fits_a_file(name: str) -> bool:
    """Whether its file name is UTF-8, and is no longer than 255 bytes."""
    try:
        return len(f'{name}.md'.encode()) <= 255
    except UnicodeEncodeError:
        return False


def source_path(conf: Configuration) -> Path:
    """The source directory that a resolved configuration names, `~` expanded.

    Raises
    ------
    RefusalError
        The configuration names the source by an old name. Without the
        refusal, the run reads the default directory. Or the path holds a
        null character, no home directory is known for its `~`, or it
        leads into a loop of symbolic links.
    """
    if hasattr(conf.view, 'source_dir'):
        raise RefusalError(
            'view.source_dir is now source_dir, and BATTODO_VIEW_SOURCE_DIR '
            'is now BATTODO_SOURCE_DIR: rename it',
            field='view.source_dir',
        )
    if '\0' in conf.source_dir:
        raise RefusalError(
            f'source_dir must hold no null character, not {conf.source_dir!r}',
            field='source_dir',
        )
    try:
        path = Path(conf.source_dir).expanduser()
    except RuntimeError as error:
        raise RefusalError(str(error), field='source_dir') from error
    if _in_link_loop(path):
        raise RefusalError(
            f'source_dir leads into a loop of symbolic links: {str(path)!r}',
            field='source_dir',
        )
    return path


def _in_link_loop(path: Path) -> bool:
    """Whether the path leads into a loop of symbolic links.

    `Path.resolve` raises an error for a loop before Python 3.13 only.
    """
    try:
        # A path can step back from a directory that is missing.
        stat(realpath(path))
    except OSError as error:
        return error.errno == ELOOP
    return False


def read_list(path: Path) -> 'TodoList | None':
    """The list file, or None where btodo cannot read it.

    None too for a path that is no regular file, because the read of a pipe
    or of a device can wait without an end.
    """
    try:
        # Before Python 3.14, this check can raise PermissionError.
        if not path.is_file():
            return None
        return TodoList(path, path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError):
        return None


class TodoList:
    """One todo list of a source: the path of its file, and its text.

    The text comes from the file or from the journal. No file needs to
    stand at the path of a list from the journal. `parked` is the parked
    state that the journal holds, or None for a list from its file.
    """

    def __init__(
        self, path: Path, text: str, parked: bool | None = None
    ) -> None:
        self.path = path
        self.text = text
        self._raw_parked = parked

    @property
    def name(self) -> str:
        """The name of the list: its file's name without the extension."""
        return self.path.stem

    @cached_property
    def document(self) -> TodoDocument:
        """The text, parsed.

        Part of the snapshot: a writer edits a document of its own.
        """
        return TodoDocument(self.text)

    @property
    def parked(self) -> bool:
        """Whether the list opts out of views.

        For a list from its file, a mark on a line of no task decides.
        """
        if self._raw_parked is None:
            return bool(ListHeader(self.document.loose_lines).marked_lines)
        return self._raw_parked

    @property
    def order(self) -> tuple[int, str]:
        """Where the list sorts among the others in a view."""
        return category_order(self.name)


class ListError(RefusalError):
    """No list in the source directory carries that name.

    Raised rather than creating the file: an add writes to lists
    the user already keeps, and a typo that silently spawns `wrk.md`
    hides the task instead of filing it.
    """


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
    RefusalError
        The value is not a whole number of one or more, or Python cannot
        convert a number of that many digits.
    """
    try:
        count = int(value) if value.isdecimal() else 0
    except ValueError:
        raise RefusalError(
            f'the item count must hold at most {get_int_max_str_digits()} '
            f'digits, not {len(value)}',
            field='view.top',
        ) from None
    if count < 1:
        raise RefusalError(f'{COUNT_ERROR}: {value}', field='view.top')
    return count


def full_view(value: str) -> bool:
    """Decode whether a view is the full view, from `view.all`.

    Raises
    ------
    RefusalError
        The value is not one of SWITCHES.
    """
    if value not in SWITCHES:
        raise RefusalError(
            f'unknown view.all value {value!r}; '
            f'choose one of {", ".join(SWITCHES)}',
            field='view.all',
        )
    return value == 'true'
