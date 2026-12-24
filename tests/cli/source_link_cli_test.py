"""Round-trip tests for a symbolic link inside a source directory.

btodo follows no link at a path that it uses as its own: the journal
directory, the journal file, the completed log, and the file of each list.
"""

from collections.abc import Callable
from pathlib import Path
from unittest import TestCase

from tests.import_script import run_script
from tests.sources import empty_dir, held, make_source, source_dir, write

from .failed_write_cli_test import run_on
from .journal_read_cli_test import an_imported_source

INIT = ('init',)
VIEW = ('view',)
ADD = ('list', 'a-list', 'add', 'A new task')
COMMANDS = (
    INIT,
    VIEW,
    ('completed',),
    ('backfill',),
    ('task', 'ta01ab', 'show'),
    ('task', 'ta01ab', 'history'),
    ('task', 'ta01ab', 'add', 'A subtask'),
    ('task', 'ta01ab', 'update', '-p', '4'),
    ('task', 'ta01ab', 'done'),
    ('task', 'ta01ab', 'note', 'A note'),
    ADD,
    ('list', 'a-new-list', 'create'),
    ('list', 'a-list', 'update', '--title', 'A new title'),
)
JOURNAL_PATHS = ('.journal', '.journal/log.jsonl')
OWN_PATHS = (*JOURNAL_PATHS, 'completed.md', 'a-list.md')


class OwnPathTests(TestCase):
    """Round-trip tests for a link at a path that btodo uses as its own."""

    maxDiff = None

    def test_refusal(t) -> None:
        """Each command names the link, prints no list, and writes nothing."""
        sources: dict[str, Callable[[TestCase], Path]] = {
            'the journal gives the lists': an_imported_source,
            'the files give the lists': a_source_of_files,
        }
        for name, make in sources.items():
            for own in OWN_PATHS:
                source, outside = make(t), empty_dir(t)
                (source / 'completed.md').touch()
                replace_by_link(source / own, outside)
                before = held(source), held(outside)
                refused = ('', f'{refusal(source, own)}\n', 1)
                for args in COMMANDS:
                    with t.subTest(name, own=own, args=args):
                        ret = run_on(source, *args)
                        t.assertEqual(ret, refused)
                with t.subTest(f'{name}: no file changes', own=own):
                    t.assertEqual((held(source), held(outside)), before)

    def test_no_target(t) -> None:
        """A link to nothing is refused too, and no command makes a target."""
        for own in JOURNAL_PATHS:
            source, outside = empty_dir(t), empty_dir(t)
            path = source / own
            path.parent.mkdir(exist_ok=True)
            path.symlink_to(outside / 'missing')
            for args in (INIT, VIEW, ADD):
                with t.subTest(own=own, args=args):
                    ret = run_on(source, *args)

                    t.assertEqual(ret, ('', f'{refusal(source, own)}\n', 1))
                    t.assertEqual([*outside.iterdir()], [])

    def test_missing_step(t) -> None:
        """`view` refuses on a path that steps back from a missing directory."""
        source = a_source_of_files(t)
        replace_by_link(source / 'a-list.md', empty_dir(t))
        stepped = f'{source}/missing/..'

        ret = run_on(Path(stepped), *VIEW)

        message = refusal(Path(stepped), 'a-list.md')
        t.assertEqual(ret, ('', f'{message}\n', 1))

    def test_import_script(t) -> None:
        """The import refuses the source, and makes no backup."""
        for own in OWN_PATHS:
            with t.subTest(own=own):
                source, outside = a_source_of_files(t), empty_dir(t)
                (source / 'completed.md').touch()
                replace_by_link(source / own, outside)
                before = held(source), held(outside)
                backup = outside / 'backup'

                ret = run_script(
                    str(source), '--write', '--backup', str(backup)
                )

                message = (
                    'refused, no list or journal is written: '
                    f'{refusal(source, own)}'
                )
                t.assertEqual(ret, ('', '', message))
                t.assertEqual((held(source), held(outside)), before)
                t.assertFalse(backup.exists())


class OtherLinkTests(TestCase):
    """Round-trip tests for a link that does not concern btodo."""

    maxDiff = None

    def test_directory(t) -> None:
        """The source, or a directory above it, can be a link."""
        home = empty_dir(t)
        directory = a_source_of_files(t, home / 'a-parent' / 'a-source')
        (home / 'a-linked-source').symlink_to(home / 'a-parent' / 'a-source')
        (home / 'a-linked-parent').symlink_to(home / 'a-parent')
        for source in (
            home / 'a-linked-source',
            home / 'a-linked-parent' / 'a-source',
        ):
            for args in (VIEW, ADD):
                with t.subTest(source=source.relative_to(home), args=args):
                    _, err, code = run_on(source, *args)
                    t.assertEqual((err, code), ('', 0))

        text = (directory / 'a-list.md').read_text(encoding='utf-8')
        t.assertEqual(text.count('A new task'), 2)

    def test_no_list(t) -> None:
        """A link that is no list of the source stays, and no command stops."""
        source, outside = a_source_of_files(t), empty_dir(t)
        a_list = write(outside, 'outside', '- [ ] A task outside')
        prose = outside / 'prose.md'
        prose.write_text('# Prose\n', encoding='utf-8')
        binary = outside / 'binary.md'
        binary.write_bytes(b'\xff')
        (source / 'a-folder').mkdir()
        links = {
            'a-dangling-link.md': outside / 'missing',
            'a-binary-link.md': binary,
            'a-prose-link.md': prose,
            '.a-hidden-list.md': a_list,
            'a-folder/a-list.md': a_list,
        }
        for name, target in links.items():
            (source / name).symlink_to(target)
        before = held(outside)

        for args in (VIEW, ADD, ('backfill',)):
            with t.subTest(args=args):
                out, err, code = run_on(source, *args)

                t.assertEqual((err, code), ('', 0))
                t.assertNotIn('A task outside', out)

        with t.subTest('a dry run of the import'):
            _, err, code = run_script(str(source))
            t.assertEqual((err, code), ('', None))

        with t.subTest('each link and each target stays'):
            kept = {
                name: (source / name).readlink()
                for name in links
                    if (source / name).is_symlink()
            }  # fmt: skip
            t.assertEqual(kept, links)
            t.assertEqual(held(outside), before)

    def test_unknown_list(t) -> None:
        """After an import, a link that is not in the journal is a warning."""
        source, outside = an_imported_source(t), empty_dir(t)
        target = write(outside, 'outside', '- [ ] A task outside')
        (source / 'a-link.md').symlink_to(target)
        warning = (
            'warning: a-link.md is not in the journal; '
            'btodo does not read it\n'
        )

        for args in (VIEW, ADD):
            with t.subTest(args=args):
                out, err, code = run_on(source, *args)

                t.assertEqual((err, code), (warning, 0))
                t.assertNotIn('A task outside', out)


def a_source_of_files(t: TestCase, path: Path | None = None) -> Path:
    """A source of one list file, with no import, at `path` if given."""
    if path is None:
        source = source_dir(t)
    else:
        path.parent.mkdir()
        source = make_source(path)
    write(source, 'a-list', '- [ ] A task [ID:ta01ab]')
    return source


def replace_by_link(path: Path, outside: Path) -> None:
    """Move what stands at `path` to `outside`, and link to it."""
    target = outside / path.name
    path.rename(target)
    path.symlink_to(target)


def refusal(source: Path, own: str) -> str:
    """The refusal of the link at `own` in the source."""
    return (
        f"'{source / own}' is a symbolic link, and btodo follows no link "
        'inside a source: remove the link, or put a file of your own in its '
        'place'
    )
