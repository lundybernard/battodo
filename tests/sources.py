"""The source directories that the tests read and write.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from battodo.lists import TodoSource

_PARKED = '<!-- battodo:parked -->'


def source_dir(t: TestCase, lists: Path | None = None) -> Path:
    """A temporary source for `t`, removed when the test ends.

    It holds a copy of the directory `lists`, or no list without one.
    """
    return t.enterContext(temporary_source(lists))


@contextmanager
def temporary_source(lists: Path | None = None) -> Iterator[Path]:
    """A temporary source, removed when the block ends."""
    with TemporaryDirectory() as tmp:
        yield make_source(Path(tmp), lists)


def make_source(path: Path, lists: Path | None = None) -> Path:
    """Make the directory `path` a source, and return it.

    The function creates an empty history file where none exists.
    """
    path.mkdir(exist_ok=True)
    if lists is not None:
        copytree(lists, path, dirs_exist_ok=True)
    history = path / '.journal' / 'log.jsonl'
    history.parent.mkdir(exist_ok=True)
    history.touch()
    return path


def empty_dir(t: TestCase) -> Path:
    """A temporary directory with no file in it, for a test that needs one."""
    tmp = t.enterContext(TemporaryDirectory())
    return Path(tmp)


def write_seven_items(source: Path) -> None:
    """Write a list of seven open items, Item 1 to Item 7."""
    write(source, 'a-list', *(f'- [ ] Item {n} [P:3]' for n in range(1, 8)))


def write(source: Path, name: str, *items: str, parked: bool = False) -> Path:
    """Write the list `name`, holding `items` in its open section."""
    marker = f'{_PARKED}\n\n' if parked else ''
    path = source / f'{name}.md'
    body = '\n'.join(items)
    path.write_text(
        f'# {name}\n\n{marker}## Open\n\n{body}\n',
        encoding='utf-8',
    )
    return path


@contextmanager
def fault_after_write(fault: Callable[[], object]) -> Iterator[None]:
    """Run `fault` between a write of a task and the read for its receipt."""

    def read(directory: Path) -> TodoSource:
        fault()
        return TodoSource(directory)

    with patch('battodo.receipt.TodoSource', autospec=True, side_effect=read):
        yield


def held(source: Path) -> dict[str, bytes]:
    """Every file of the source, by its path."""
    return {
        str(path): path.read_bytes()
        for path in sorted(source.rglob('*'))
            if path.is_file()
    }  # fmt: skip


def file_texts(source: Path) -> dict[str, str]:
    """The text of every file of `source`, by its path below it."""
    return {
        str(path.relative_to(source)): path.read_text(encoding='utf-8')
        for path in source.rglob('*')
            if path.is_file()
    }  # fmt: skip
