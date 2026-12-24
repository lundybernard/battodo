"""Round-trip tests for a command on a source with imported lists.

The import script makes each source here, as the owner of a source runs it.
"""

from json import loads
from pathlib import Path
from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.import_script import run_script, write_files
from tests.sources import empty_dir, file_texts, source_dir

from .cli_runner import run_cli

A_LIST = '# A list\n\n## Open\n\n- [ ] A task [P:3] [ID:ta01ab]\n'
ANOTHER_LIST = (
    '# Another list\n\n## Open\n\n- [ ] Another task [P:1] [ID:ta02ab]\n'
)
BY_HAND = '# By hand\n\n## Open\n\n- [ ] A task by hand [ID:ta03ab]\n'
# What a command prints on stderr after an edit of the title in `A_LIST`.
EDIT_WARNING = (
    "warning: a-list.md:5: '- [ ] An edited task [P:3] [ID:ta01ab]', "
    "but the journal has '- [ ] A task [P:3] [ID:ta01ab]'; "
    'btodo reads the journal\n'
)


class JournalReadTests(TestCase):
    """Round-trip tests for the lists that the journal gives a command."""

    def setUp(t) -> None:
        t.source = an_imported_source(t)
        t.env = {SOURCE_VAR: str(t.source)}
        t.list = t.source / 'a-list.md'
        t.view = ['view', '--all', '--format', 'json']

    def test_edited_file(t) -> None:
        t.list.write_text(A_LIST.replace('A task', 'An edited task'))

        with t.subTest('view shows the task of the journal'):
            out, _, code = run_cli(t.view, t.env)
            t.assertEqual(titles(out), ['A task', 'Another task'])
            t.assertEqual(code, 0)

        with t.subTest('show does too'):
            args = ['task', 'ta01ab', 'show', '--format', 'json']
            out, _, code = run_cli(args, t.env)
            t.assertEqual((loads(out)['title'], code), ('A task', 0))

    def test_missing_file(t) -> None:
        t.list.unlink()

        out, _, code = run_cli(t.view, t.env)

        t.assertEqual(titles(out), ['A task', 'Another task'])
        t.assertEqual(code, 0)

    def test_file_by_hand(t) -> None:
        write_files(t.source, **{'by-hand': BY_HAND})
        before = file_texts(t.source)

        with t.subTest('view leaves its task out'):
            out, _, code = run_cli(t.view, t.env)
            t.assertEqual(titles(out), ['A task', 'Another task'])
            t.assertEqual(code, 0)

        with t.subTest('a command that names it is refused'):
            args = ['list', 'by-hand', 'add', 'A new task']

            out, err, code = run_cli(args, t.env)

            t.assertEqual(
                err.splitlines()[-1],
                f"no list named 'by-hand' in {t.source}; "
                'available: a-list, another-list',
            )
            t.assertEqual((out, code), ('', 1))
            t.assertEqual(file_texts(t.source), before)

    def test_write_over_an_edit(t) -> None:
        t.list.write_text(A_LIST.replace('A task', 'An edited task'))
        before = file_texts(t.source)
        writes = (
            ['list', 'a-list', 'add', 'A new task'],
            ['task', 'ta01ab', 'add', 'A subtask'],
            ['task', 'ta01ab', 'update', '-p', '4'],
            ['task', 'ta01ab', 'done'],
            ['task', 'ta01ab', 'note', 'A note'],
            ['backfill'],
        )
        for args in writes:
            with t.subTest(f'{" ".join(args)}: refused, no file changes'):
                out, err, code = run_cli(args, t.env)

                t.assertEqual(
                    err,
                    f"{EDIT_WARNING}'{t.list}' changed after btodo read it: "
                    'read the list again, then repeat the change\n',
                )
                t.assertEqual((out, code), ('', 1))
                t.assertEqual(file_texts(t.source), before)

    def test_unreadable_journal_line(t) -> None:
        log = t.source / '.journal' / 'log.jsonl'
        log.write_text(f'{log.read_text()}{{"seq": 3, "event\n')
        warning = f'warning: {log}: skipped each unreadable line: 3\n'
        show = ['task', 'ta01ab', 'show']

        t.list.write_text(A_LIST.replace('A task', 'An edited task'))
        for args in (t.view, show):
            with t.subTest(f'{" ".join(args)}: above the warning on a list'):
                _, err, code = run_cli(args, t.env)
                t.assertEqual((err, code), (warning + EDIT_WARNING, 0))

        t.list.write_text(A_LIST)
        for args in (t.view, show, ['task', 'ta01ab', 'note', 'A note']):
            with t.subTest(f'{" ".join(args)}: one time, on its own'):
                _, err, code = run_cli(args, t.env)
                t.assertEqual((err, code), (warning, 0))

    def test_unreadable_import(t) -> None:
        """An unreadable import does not give the lists back to the files."""
        log = t.source / '.journal' / 'log.jsonl'
        # Each line loses its last bracket, as a cut line does.
        log.write_text(log.read_text().replace('}\n', '\n'))
        before = file_texts(t.source)
        warnings = [
            f'warning: {log}: skipped each unreadable line: 1, 2',
            *(
                f'warning: {name}.md is not in the journal; '
                'btodo does not read it'
                for name in ('a-list', 'another-list')
            ),
        ]
        no_lists = (
            'no todo lists (no file with a "## Open" heading) '
            f'in: {t.source.resolve()}'
        )
        cases = {
            'view finds no list': (t.view, no_lists),
            'a write is refused': (
                ['list', 'a-list', 'add', 'A new task'],
                f"no list named 'a-list' in {t.source}; available: ",
            ),
        }
        for name, (args, refusal) in cases.items():
            with t.subTest(name):
                out, err, code = run_cli(args, t.env)

                t.assertEqual(err.splitlines(), [*warnings, refusal])
                t.assertEqual((out, code), ('', 1))
                t.assertEqual(file_texts(t.source), before)

    def test_completed_log(t) -> None:
        (t.source / 'completed.md').write_bytes(b'\xff')
        _, err, code = run_cli(t.view, t.env)
        t.assertEqual((err, code), ('', 0))

    def test_warnings(t) -> None:
        (t.source / 'completed.md').write_text('')
        no_file = (
            'warning: a-list.md: no file that btodo can read, '
            'but the journal has the list; btodo reads the journal\n'
        )
        # Each case: the bytes of the list file, or None to remove it.
        cases = {
            'an edited line': (
                A_LIST.replace('P:3', 'P:1').encode(),
                (
                    "warning: a-list.md:5: '- [ ] A task [P:1] [ID:ta01ab]', "
                    "but the journal has '- [ ] A task [P:3] [ID:ta01ab]'; "
                    'btodo reads the journal\n'
                ),
            ),
            'a file that is not UTF-8': (b'\xff', no_file),
            'no file': (None, no_file),
        }
        by_hand = (
            'warning: by-hand.md is not in the journal; '
            'btodo does not read it\n'
        )
        reads = (t.view, ['task', 'ta01ab', 'show'])
        expected = [run_cli(args, t.env) for args in reads]
        write_files(t.source, **{'by-hand': BY_HAND})
        for name, (data, warning) in cases.items():
            t.list.unlink()
            if data is not None:
                t.list.write_bytes(data)
            for args, (out, _, code) in zip(reads, expected):
                with t.subTest(f'{name}: {args[0]} warns, and goes on'):
                    ret = run_cli(args, t.env)
                    t.assertEqual(ret, (out, warning + by_hand, code))

        with t.subTest('completed reads no list, so it is silent'):
            _, err, code = run_cli(['completed'], t.env)
            t.assertEqual((err, code), ('', 0))

    def test_silent(t) -> None:
        # The last read compares the lists that each write left.
        commands = (
            ['backfill'],
            ['list', 'a-list', 'add', 'A new task', '--due', '2026-08-05'],
            ['task', 'ta01ab', 'add', 'A subtask'],
            ['task', 'ta01ab', 'update', '-p', '4', '--list', 'another-list'],
            ['task', 'ta02ab', 'note', 'A note'],
            ['task', 'ta01ab', 'done'],
            ['task', 'ta01ab', 'update'],
            t.view,
        )
        for args in commands:
            with t.subTest(' '.join(args)):
                _, err, code = run_cli(args, t.env)
                t.assertEqual((err, code), ('', 0))


def an_imported_source(t: TestCase) -> Path:
    """A source whose journal holds the import of its two lists."""
    source = source_dir(t)
    write_files(source, **{'a-list': A_LIST, 'another-list': ANOTHER_LIST})
    backup = str(empty_dir(t) / 'copy')
    _, err, code = run_script(str(source), '--write', '--backup', backup)
    # Without the import, each command reads the files and prints no warning.
    t.assertEqual((err, code), ('', None))
    return source


def titles(view: str) -> list[str]:
    """The title of each task in the JSON form of a view."""
    return [
        task['title']
        for category in loads(view)['categories']
        for task in category['tasks']
    ]  # fmt: skip
