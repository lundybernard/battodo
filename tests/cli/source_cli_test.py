"""Round-trip tests for the source directory that each command reads.

Each test runs the console entry point in process on lists in a temporary
directory, and compares what the command answers.
"""

from json import loads
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from tests.environment import CLOCK, SOURCE_VAR
from tests.integration.lists_test import write
from tests.sources import empty_dir, make_source, source_dir

from .cli_runner import run_cli
from .damaged_journal_cli_test import RECORD
from .view_cli_test import FROZEN


class NoListsTests(TestCase):
    """Round-trip tests for each command on a source with no lists."""

    maxDiff = None

    def setUp(t) -> None:
        # The answer of `view` names the resolved path.
        t.source = empty_dir(t).resolve()

    def assert_answers(t, source: Path, view_text: str) -> None:
        """Run each command on `source`: `backfill` alone succeeds."""
        env = {SOURCE_VAR: str(source)}
        no_task = "no open task matches 'a task'"
        refusals = {
            ('view',): view_text,
            ('show', 'a task'): no_task,
            ('history', 'a task'): "no task in the journal matches 'a task'",
            ('add', 'a-list', 'A task'): (
                f"no list named 'a-list' in {source}; available: "
            ),
            ('update', 'a task', '--priority', '1'): no_task,
            ('done', 'a task'): no_task,
            ('note', 'a task', 'A note'): no_task,
            ('completed',): f'completed log not found: {source}/completed.md',
        }

        for args, text in refusals.items():
            with t.subTest(args[0]):
                out, err, code = run_cli(list(args), env)

                t.assertEqual(err, f'{text}\n')
                t.assertEqual(code, 1)
                t.assertEqual(out, '')

        with t.subTest('backfill'):
            out, err, code = run_cli(['backfill'], env)

            t.assertEqual(out, 'nothing to backfill\n')
            t.assertEqual(code, 0)
            t.assertEqual(err, '')

    def test_answers(t) -> None:
        """`view` alone reports the directory, and no command writes."""
        with t.subTest(case='a missing directory'):
            missing = t.source / 'missing'

            t.assert_answers(
                missing, f'todo source directory not found: {missing}'
            )

            t.assertFalse(missing.exists())

        with t.subTest(case='an empty directory'):
            t.assert_answers(
                t.source,
                'no todo lists (no file with a "## Open" heading) '
                f'in: {t.source}',
            )

            written = list(t.source.iterdir())
            t.assertEqual(written, [])

    @patch(CLOCK, autospec=True)
    def test_new_source(t, clock: MagicMock) -> None:
        """`view` shows no items until the history holds an event."""
        clock.now.return_value = FROZEN
        no_items = ('Wednesday 2026-08-05 10:30\n\nno items\n', '', 0)
        env = {SOURCE_VAR: str(t.source)}
        run_cli(['init'], env)

        with t.subTest('the text form'):
            ret = run_cli(['view'], env)
            t.assertEqual(ret, no_items)

        with t.subTest('a file without the heading is no list'):
            path = t.source / 'a-list.md'
            path.write_text('## open\n\n- [ ] A task\n', encoding='utf-8')

            ret = run_cli(['view'], env)
            path.unlink()

            t.assertEqual(ret, no_items)

        with t.subTest('the JSON form'):
            out, err, code = run_cli(['view', '--format', 'json'], env)

            t.assertEqual(loads(out)['categories'], [])
            t.assertEqual(err, '')
            t.assertEqual(code, 0)

        with t.subTest('events and no list: the lists are gone'):
            history = t.source / '.journal' / 'log.jsonl'
            history.write_text(RECORD, encoding='utf-8')

            ret = run_cli(['view'], env)

            refusal = (
                'no todo lists (no file with a "## Open" heading) '
                f'in: {t.source}\n'
            )
            t.assertEqual(ret, ('', refusal, 1))


class ListOrderTests(TestCase):
    """Round-trip tests for the order of three lists, `a`, `a-b` and `b`.

    The path `a-b.md` sorts before `a.md`, and the name `a` before `a-b`.
    """

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.env = {SOURCE_VAR: str(t.source)}
        # tmpfs lists the newest file first: `b`, `a`, `a-b` with no sort.
        write(t.source, 'a-b', '- [ ] A twin in a-b')
        write(t.source, 'a', '- [ ] A twin in a')
        write(t.source, 'b', '- [ ] A task in b')

    def test_messages(t) -> None:
        """A message holds the lists in the order of their file paths."""
        refusals = {
            ('add', 'no-list', 'A task'): (
                f"no list named 'no-list' in {t.source}; available: a-b, a, b"
            ),
            ('show', 'twin'): (
                "'twin' matches 2 open tasks: 'A twin in a-b', 'A twin in a'"
            ),
        }

        for args, text in refusals.items():
            with t.subTest(args[0]):
                out, err, code = run_cli(list(args), t.env)

                t.assertEqual(err, f'{text}\n')
                t.assertEqual(code, 1)
                t.assertEqual(out, '')

        with t.subTest('backfill'):
            out, err, code = run_cli(['backfill'], t.env)

            t.assertEqual(
                out,
                'a-b.md: stamped 1\na.md: stamped 1\nb.md: stamped 1\n',
            )
            t.assertEqual(code, 0)
            t.assertEqual(err, '')

    def test_view(t) -> None:
        """`view` shows the lists in the order of their names."""
        out, err, code = run_cli(['view', '--format', 'json'], t.env)

        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        names = [category['name'] for category in loads(out)['categories']]
        t.assertEqual(names, ['a', 'a-b', 'b'])


class SourcePathTests(TestCase):
    """Round-trip tests for the path of the source in an answer."""

    maxDiff = None

    def setUp(t) -> None:
        # A resolved path, so that each link below is the only one.
        t.home = empty_dir(t).resolve()
        t.source = make_source(t.home / 'todo')
        write(t.source, 'a-list', '- [ ] A task')
        t.empty = t.home / 'empty'
        t.empty.mkdir()

    def run_on(t, source: str, *args: str) -> tuple[str, str, object]:
        """Run `args` on `source`, with the temporary home directory."""
        return run_cli(list(args), {'HOME': str(t.home), SOURCE_VAR: source})

    def assert_named(t, source: str, named: Path) -> None:
        """Run each command but `view` on `source`: a path shows `named`."""
        refusals = {
            ('add', 'no-list', 'A new task'): (
                f"no list named 'no-list' in {named}; available: a-list"
            ),
            # The completion below writes the first log.
            ('completed',): f'completed log not found: {named}/completed.md',
        }
        writes = (
            ('add', 'a-list', 'A new item'),
            ('update', 'a task', '--priority', '1'),
            ('note', 'a task', 'A note'),
        )
        # These name no path. `history` reads the events of the writes
        # above, and `completed` reads the log that `done` writes.
        others = (
            ('show', 'a task'),
            ('history', 'a task'),
            ('done', 'a task'),
            ('completed',),
        )

        for args, text in refusals.items():
            with t.subTest(f'{args[0]} refuses'):
                out, err, code = t.run_on(source, *args)

                t.assertEqual(err, f'{text}\n')
                t.assertEqual(code, 1)
                t.assertEqual(out, '')

        for args in writes:
            with t.subTest(f'{args[0]} names the list file'):
                out, err, code = t.run_on(source, *args)

                t.assertEqual(out.splitlines()[-1], f'{named}/a-list.md')
                t.assertEqual(code, 0)
                t.assertEqual(err, '')

        for args in others:
            with t.subTest(f'{args[0]} reads the source'):
                out, err, code = t.run_on(source, *args)

                t.assertIn('A task', out)
                t.assertEqual(code, 0)
                t.assertEqual(err, '')

        with t.subTest('backfill reads the source'):
            write(t.source, 'a-list', '- [ ] An undated task')

            out, err, code = t.run_on(source, 'backfill')

            t.assertEqual(out, 'a-list.md: stamped 1\n')
            t.assertEqual(code, 0)
            t.assertEqual(err, '')

    def assert_view_refuses(t, source: str, text: str) -> None:
        """Run `view` on `source`: it refuses with `text`."""
        out, err, code = t.run_on(source, 'view')

        t.assertEqual(err, f'{text}\n')
        t.assertEqual(code, 1)
        t.assertEqual(out, '')

    def test_home(t) -> None:
        """Each command reads `~` as home, and a named path shows home."""
        t.assert_named('~/todo', t.source)

        with t.subTest('view names a directory with no lists'):
            t.assert_view_refuses(
                '~/empty',
                'no todo lists (no file with a "## Open" heading) '
                f'in: {t.empty}',
            )

        with t.subTest('view names a missing directory'):
            t.assert_view_refuses(
                '~/missing',
                f'todo source directory not found: {t.home}/missing',
            )

    def test_symbolic_link(t) -> None:
        """`view` names the target of a link, and other answers the link."""
        link = t.home / 'link'
        link.symlink_to(t.source)
        empty_link = t.home / 'empty-link'
        empty_link.symlink_to(t.empty)
        dangling = t.home / 'dangling-link'
        dangling.symlink_to(t.home / 'missing')

        t.assert_named(str(link), link)

        with t.subTest('view names a directory with no lists'):
            t.assert_view_refuses(
                str(empty_link),
                'no todo lists (no file with a "## Open" heading) '
                f'in: {t.empty}',
            )

        with t.subTest('view names a missing directory'):
            t.assert_view_refuses(
                str(dangling),
                f'todo source directory not found: {t.home}/missing',
            )

        with t.subTest('view names an unreadable list below the target'):
            (t.source / 'folder.md').mkdir()

            t.assert_view_refuses(
                str(link),
                f"[Errno 21] Is a directory: '{t.source}/folder.md'",
            )

    def test_missing_step(t) -> None:
        """`view` reads a path that steps back from a missing directory."""
        out, err, code = t.run_on(f'{t.home}/missing/../todo', 'view')

        t.assertIn('A task', out)
        t.assertEqual(code, 0)
        t.assertEqual(err, '')


class ParkedListTests(TestCase):
    """Round-trip tests for the commands that reach a parked list."""

    maxDiff = None

    def setUp(t) -> None:
        source = source_dir(t)
        t.env = {SOURCE_VAR: str(source)}
        t.path = write(
            source,
            'parked-list',
            '- [ ] A parked task [ID:pt01aa]',
            parked=True,
        )

    def test_show(t) -> None:
        """A selector finds an open task of a parked list."""
        out, err, code = run_cli(['show', 'parked task'], t.env)

        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        t.assertEqual(
            out,
            'A parked task\n'
            '  list  parked-list\n'
            '  id    pt01aa\n'
            '  rank  1.0\n'
            '  P     1.0\n',
        )

    def test_add(t) -> None:
        """`add` writes the task into the parked list that it names."""
        out, err, code = run_cli(['add', 'parked-list', 'A new task'], t.env)

        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        added, path = out.splitlines()
        t.assertIn('A new task', added)
        t.assertEqual(path, str(t.path))
        t.assertIn(added, t.path.read_text(encoding='utf-8'))
