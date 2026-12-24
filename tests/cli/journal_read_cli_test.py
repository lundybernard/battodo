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
                    err.splitlines()[-1],
                    f"'{t.list}' changed after btodo read it: read the list "
                    'again, then repeat the change',
                )
                t.assertEqual((out, code), ('', 1))
                t.assertEqual(file_texts(t.source), before)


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
