"""CLI tests for the list files that a write generates from the journal."""

from unittest import TestCase

from battodo.journal import Journal
from tests.import_script import files, journal_texts
from tests.sources import empty_dir, file_texts, held

from .failed_write_cli_test import BAD_TITLE, run_on
from .journal_read_cli_test import A_LIST, ANOTHER_LIST, an_imported_source
from .move_failure_cli_test import make_read_only

UPDATE = ['task', 'ta01ab', 'update', '-p', '4']
AS_UPDATED = A_LIST.replace('P:3', 'P:4')


class GeneratedListTests(TestCase):
    """CLI tests for each list file after a write on an imported source."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = an_imported_source(t)
        t.list = t.source / 'a-list.md'
        t.other = t.source / 'another-list.md'

    def test_no_file(t) -> None:
        """A write generates each file that btodo cannot read."""
        t.list.unlink()
        t.other.write_bytes(b'\xff')

        ret = run_on(t.source, *UPDATE)

        warnings = ''.join(
            f"warning: '{name}': no file that btodo can read, "
            'but the journal has the list; btodo reads the journal\n'
            for name in ('a-list.md', 'another-list.md')
        )
        line = '- [ ] A task [P:4] [ID:ta01ab]'
        t.assertEqual(ret, (f'{line}\n{t.list}\n', warnings, 0))
        t.assertEqual(
            files(t.source),
            {'a-list': AS_UPDATED, 'another-list': ANOTHER_LIST},
        )

    def test_failed_file(t) -> None:
        """The journal keeps a change that a list file does not take."""
        make_read_only(t, t.list)

        with t.subTest('the write is done, with a warning'):
            ret = run_on(t.source, *UPDATE)

            line = '- [ ] A task [P:4] [ID:ta01ab]'
            warning = (
                f"warning: [Errno 13] Permission denied: '{t.list}'; "
                'the journal holds the change: do not repeat the command\n'
            )
            t.assertEqual(ret, (f'{line}\n{t.list}\n', warning, 0))
            t.assertEqual(t.list.read_text(encoding='utf-8'), A_LIST)
            t.assertEqual(journal_texts(t.source)['a-list'], AS_UPDATED)

        with t.subTest('the next write refuses the old text'):
            before = file_texts(t.source)

            out, err, code = run_on(
                t.source, 'task', 'ta01ab', 'note', 'A note'
            )

            t.assertEqual(err.splitlines()[-1], refusal('P:3', 'P:4'))
            t.assertEqual((out, code), ('', 1))
            t.assertEqual(file_texts(t.source), before)

        with t.subTest('without the file, the write generates it'):
            t.list.unlink()

            _, _, code = run_on(t.source, 'task', 'ta02ab', 'note', 'A note')

            t.assertEqual(code, 0)
            t.assertEqual(files(t.source)['a-list'], AS_UPDATED)

    def test_failed_backfill(t) -> None:
        """`backfill` stamps every list, also where a list file fails."""
        make_read_only(t, t.list)

        ret = run_on(t.source, 'backfill')
        texts = journal_texts(t.source)

        stamped = 'a-list.md: stamped 1\nanother-list.md: stamped 1\n'
        warning = (
            f"warning: [Errno 13] Permission denied: '{t.list}'; "
            'the journal holds the change: do not repeat the command\n'
        )
        t.assertEqual(ret, (stamped, warning, 0))
        t.assertIn('[ADDED:', texts['a-list'])
        t.assertIn('[ADDED:', texts['another-list'])
        t.assertEqual(files(t.source), {**texts, 'a-list': A_LIST})
        t.assertEqual(
            [
                event['metadata']['source_file']
                for event in Journal(t.source).events
            ],
            ['a-list.md', 'another-list.md'] * 2,
        )

    def test_edited_file(t) -> None:
        """An edit of any list file refuses the write of any list."""
        t.list.write_text(A_LIST.replace('P:3', 'P:1'), encoding='utf-8')
        before = file_texts(t.source)
        writes = (
            ['list', 'a-list', 'add', 'A new task'],
            ['task', 'ta01ab', 'add', 'A subtask'],
            UPDATE,
            ['task', 'ta01ab', 'done'],
            ['task', 'ta01ab', 'note', 'A note'],
            ['task', 'ta02ab', 'note', 'A note'],
            ['backfill'],
        )
        for args in writes:
            with t.subTest(f'{" ".join(args)}: refused, no file changes'):
                out, err, code = run_on(t.source, *args)

                t.assertEqual(err.splitlines()[1:], [refusal('P:1', 'P:3')])
                t.assertEqual((out, code), ('', 1))
                t.assertEqual(file_texts(t.source), before)

    def test_unreadable_link(t) -> None:
        """A link to a file that btodo cannot read refuses each write."""
        target = empty_dir(t) / 'outside.md'
        t.list.unlink()
        t.list.symlink_to(target)
        journal = t.source / '.journal' / 'log.jsonl'
        before = journal.read_bytes()
        message = (
            "'a-list.md' is a symbolic link to no file that btodo can read, "
            'and btodo does not write through it: correct or remove the link'
        )
        # Each case: the files of the folder outside the source.
        cases: dict[str, dict[str, bytes]] = {
            'no target': {},
            'a target that is not UTF-8': {str(target): b'\xff'},
        }
        writes = (UPDATE, ['task', 'ta02ab', 'note', 'A note'])
        for name, outside in cases.items():
            for data in outside.values():
                target.write_bytes(data)
            for args in writes:
                with t.subTest(f'{name}: {" ".join(args)}'):
                    out, err, code = run_on(t.source, *args)

                    t.assertEqual(err.splitlines()[1:], [message])
                    t.assertEqual((out, code), ('', 1))
                    t.assertEqual(journal.read_bytes(), before)
                    t.assertEqual(held(target.parent), outside)

    def test_bad_title(t) -> None:
        """A title that a list file cannot hold reaches no file."""
        before = file_texts(t.source)

        ret = run_on(t.source, *UPDATE, '--title', BAD_TITLE)

        message = (
            f"cannot write '{t.list}': 'utf-8' codec can't encode character "
            "'\\udce9' in position 28: surrogates not allowed\n"
        )
        t.assertEqual(ret, ('', message, 1))
        t.assertEqual(file_texts(t.source), before)


def refusal(found: str, expected: str) -> str:
    """The refusal of a file whose task has the priority `found`."""
    return (
        f"'a-list.md':5: '- [ ] A task [{found}] [ID:ta01ab]', "
        f"but the journal has '- [ ] A task [{expected}] [ID:ta01ab]': "
        'undo the edit, or remove the file, then look at the task: '
        'repeat the command only if the journal lacks the change'
    )
