"""Round-trip tests for a named pipe at a `*.md` path of a source.

The read of a pipe that has no writer does not end.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from os import mkfifo
from pathlib import Path
from signal import SIGALRM, alarm, signal
from typing import Any
from unittest import TestCase

from tests.import_script import run_script
from tests.sources import empty_dir

from .failed_write_cli_test import run_on
from .journal_read_cli_test import an_imported_source
from .source_link_cli_test import a_source_of_files

WARNING = 'warning: a-pipe.md is not in the journal; btodo does not read it\n'


class NamedPipeTests(TestCase):
    """Round-trip tests for a pipe, and for a link to one."""

    maxDiff = None

    def test_view(t) -> None:
        """A view shows the lists of the source, and does not read the pipe."""
        # Each case: the source, and the warnings of a view.
        sources: dict[str, tuple[Callable[[TestCase], Path], str]] = {
            'the journal gives the lists': (an_imported_source, WARNING),
            'the files give the lists': (a_source_of_files, ''),
        }
        for name, (make, warnings) in sources.items():
            for add in (add_pipe, add_linked_pipe):
                with t.subTest(name, add=add.__name__):
                    source = make(t)
                    before, _, _ = run_on(source, 'view')
                    add(t, source / 'a-pipe.md')

                    with time_limit():
                        out, err, code = run_on(source, 'view')

                    t.assertEqual((err, code), (warnings, 0))
                    # The first line holds the time of the view.
                    t.assertEqual(
                        out.splitlines()[1:], before.splitlines()[1:]
                    )

    def test_import_script(t) -> None:
        """A dry run of the import does not read the pipe."""
        for add in (add_pipe, add_linked_pipe):
            with t.subTest(add=add.__name__):
                source = a_source_of_files(t)
                add(t, source / 'a-pipe.md')

                with time_limit():
                    _, err, code = run_script(str(source))

                t.assertEqual((err, code), ('', None))


def add_pipe(_: TestCase, path: Path) -> None:
    """Make a named pipe at `path`."""
    mkfifo(path)


def add_linked_pipe(t: TestCase, path: Path) -> None:
    """Make a named pipe outside the source, and link to it at `path`."""
    pipe = empty_dir(t) / 'a-pipe'
    mkfifo(pipe)
    path.symlink_to(pipe)


@contextmanager
def time_limit() -> Iterator[None]:
    """Fail the test where the block runs for five seconds.

    The signal interrupts the open of a pipe, which waits for a writer.
    """

    def stop(*_: Any) -> None:
        raise AssertionError('btodo waits for a named pipe')

    old = signal(SIGALRM, stop)
    alarm(5)
    try:
        yield
    finally:
        alarm(0)
        signal(SIGALRM, old)
