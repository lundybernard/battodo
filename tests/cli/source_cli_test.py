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
from .move_failure_cli_test import files
from .view_cli_test import FROZEN

SHOW = ('task', 'a task', 'show')
HISTORY = ('task', 'a task', 'history')
ADD = ('list', 'a-list', 'add', 'A task')
UPDATE = ('task', 'a task', 'update', '--priority', '1')
DONE = ('task', 'a task', 'done')
NOTE = ('task', 'a task', 'note', 'A note')
ADD_BELOW = ('task', 'a task', 'add', 'A step')
COMPLETED = ('completed',)
SOURCE_COMMANDS = (
    SHOW,
    HISTORY,
    ADD,
    UPDATE,
    DONE,
    NOTE,
    ADD_BELOW,
    COMPLETED,
)


class NoListsTests(TestCase):
    """Round-trip tests for each command on a source with no lists."""

    maxDiff = None

    def setUp(t) -> None:
        # The answer of `view` names the resolved path.
        t.source = empty_dir(t).resolve()

    def test_no_source(t) -> None:
        """Each command refuses a directory that is no source.

        The refusal names `init`, and no command writes.
        """
        lists = t.source / 'lists'
        lists.mkdir()
        write(lists, 'a-list', '- [ ] A task')
        cases = {
            'a missing directory': t.source / 'missing',
            'a directory of lists with no history': lists,
        }
        before = files(t.source)

        for case, source in cases.items():
            env = {SOURCE_VAR: str(source)}
            refusal = (
                f"'{source}' is not a btodo source: run btodo init, or "
                'correct source_dir\n'
            )
            for args in (*SOURCE_COMMANDS, ('view',), ('backfill',)):
                with t.subTest(args=args, case=case):
                    ret = run_cli(list(args), env)
                    t.assertEqual(ret, ('', refusal, 1))

        t.assertEqual(files(t.source), before)
        t.assertFalse((t.source / 'missing').exists())

    def test_no_task(t) -> None:
        """On a new source, `view` and `backfill` alone succeed."""
        source = make_source(t.source)
        env = {SOURCE_VAR: str(source)}
        no_task = "no open task matches 'a task'"
        refusals = {
            SHOW: no_task,
            HISTORY: "no task in the journal matches 'a task'",
            ADD: f"no list named 'a-list' in {source}; available: ",
            UPDATE: no_task,
            DONE: no_task,
            NOTE: no_task,
            ADD_BELOW: no_task,
            COMPLETED: f'completed log not found: {source}/completed.md',
        }

        for args, text in refusals.items():
            with t.subTest(args=args):
                out, err, code = run_cli(list(args), env)

                t.assertEqual(err, f'{text}\n')
                t.assertEqual(code, 1)
                t.assertEqual(out, '')

        with t.subTest('backfill'):
            out, err, code = run_cli(['backfill'], env)

            t.assertEqual(out, 'nothing to backfill\n')
            t.assertEqual(code, 0)
            t.assertEqual(err, '')

        t.assertEqual(files(source), {'.journal/log.jsonl': ''})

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
            ('list', 'no-list', 'add', 'A task'): (
                f"no list named 'no-list' in {t.source}; available: a-b, a, b"
            ),
            ('task', 'twin', 'show'): (
                "'twin' matches 2 open tasks: 'A twin in a-b', 'A twin in a'"
            ),
        }

        for args, text in refusals.items():
            with t.subTest(args=args):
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
            ('list', 'no-list', 'add', 'A new task'): (
                f"no list named 'no-list' in {named}; available: a-list"
            ),
            # The completion below writes the first log.
            ('completed',): f'completed log not found: {named}/completed.md',
        }
        writes = (
            ('list', 'a-list', 'add', 'A new item'),
            ('task', 'a task', 'update', '--priority', '1'),
            ('task', 'a task', 'note', 'A note'),
        )
        # These name no path. `history` reads the events of the writes
        # above, and `completed` reads the log that `done` writes.
        others = (
            ('task', 'a task', 'show'),
            ('task', 'a task', 'history'),
            ('task', 'a task', 'done'),
            ('completed',),
        )

        for args, text in refusals.items():
            with t.subTest('refuses', args=args):
                out, err, code = t.run_on(source, *args)

                t.assertEqual(err, f'{text}\n')
                t.assertEqual(code, 1)
                t.assertEqual(out, '')

        for args in writes:
            with t.subTest('names the list file', args=args):
                out, err, code = t.run_on(source, *args)

                t.assertEqual(out.splitlines()[-1], f'{named}/a-list.md')
                t.assertEqual(code, 0)
                t.assertEqual(err, '')

        for args in others:
            with t.subTest('reads the source', args=args):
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

        with t.subTest('view names a directory that is no source'):
            t.assert_view_refuses(
                '~/empty',
                f"'{t.empty}' is not a btodo source: run btodo init, or "
                'correct source_dir',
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

        for path, target in (
            (empty_link, t.empty),
            (dangling, t.home / 'missing'),
        ):
            with t.subTest(f'view names the target of {path.name}'):
                t.assert_view_refuses(
                    str(path),
                    f"'{target}' is not a btodo source: run btodo init, or "
                    'correct source_dir',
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
        out, err, code = run_cli(['task', 'parked task', 'show'], t.env)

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
        out, err, code = run_cli(
            ['list', 'parked-list', 'add', 'A new task'], t.env
        )

        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        added, path = out.splitlines()
        t.assertIn('A new task', added)
        t.assertEqual(path, str(t.path))
        t.assertIn(added, t.path.read_text(encoding='utf-8'))
