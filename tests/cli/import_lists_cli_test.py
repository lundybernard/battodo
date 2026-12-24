"""Tests for `scripts/import_lists.py`.

The round-trip tests run the script as a user runs it. `ListImportTests` and
`RevisionTests` load one class each, for the edits that no run makes.
"""

import sys
from contextlib import redirect_stderr, redirect_stdout
from fcntl import LOCK_EX, LOCK_NB, flock
from io import StringIO
from json import loads
from os import O_RDONLY, close, fsync, utime
from os import open as os_open
from pathlib import Path
from runpy import run_path
from shutil import copytree, rmtree
from tempfile import TemporaryDirectory
from typing import Any, cast
from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.journal import Journal
from battodo.list_text import ListText
from battodo.lists import TodoSource
from battodo.mutate.replacement import Replacement
from battodo.projection import Projection

from .source_lock_cli_test import SHORT, held

SCRIPT = Path(__file__).parents[2] / 'scripts' / 'import_lists.py'
# A list with each line that the import changes, and each that it keeps.
ALPHA = """# Alpha

<!-- battodo:parked -->
Active: some words
Blocked by: some words

## Open

<!-- Add items here, one per line -->

- [ ] One [P:3] [ID:one111]
      its description

  - [ ] One a
    - [ ] One a deep [LOE:2]
  - [x] One b [ID:oneb11]

- [ ] Two [P:1]
- [ ] Two [P:1]

## Notes

free text
"""
# A list with no line end at the end.
BETA = '# Beta\n\n## Open\n\n- [x] Three'
GAMMA = '# Gamma\n\n## Open\n\n## Done\n'
# The text of each list after the import.
WRITTEN = {
    'alpha': """# Alpha

<!-- battodo:parked -->
Active: some words
Blocked by: some words

## Open


- [ ] One [P:3] [ID:one111]
      its description
  - [ ] One a [ID:51rx89]
    - [ ] One a deep [LOE:2] [ID:0tzqr5]
  - [x] One b [ID:oneb11]
- [ ] Two [P:1] [ID:rgbv3b]
- [ ] Two [P:1] [ID:hp1sbm]

## Notes

free text
""",
    'beta': '# Beta\n\n## Open\n\n- [x] Three [ID:m6kf0n]',
    'gamma': GAMMA,
}
CHANGES = """alpha.md: 4 new ids, 3 lines go
--- alpha.md
+++ alpha.md
@@ -9 +8,0 @@
-<!-- Add items here, one per line -->
@@ -13,3 +12,2 @@
-
-  - [ ] One a
-    - [ ] One a deep [LOE:2]
+  - [ ] One a [ID:51rx89]
+    - [ ] One a deep [LOE:2] [ID:0tzqr5]
@@ -17,3 +15,2 @@
-
-- [ ] Two [P:1]
-- [ ] Two [P:1]
+- [ ] Two [P:1] [ID:rgbv3b]
+- [ ] Two [P:1] [ID:hp1sbm]
beta.md: 1 new ids, 0 lines go
--- beta.md
+++ beta.md
@@ -5 +5 @@
-- [x] Three
+- [x] Three [ID:m6kf0n]
gamma.md: 0 new ids, 0 lines go
"""
# One record from before the import, which a cut line can follow.
RECORD = (
    '{"seq": 1, "event_id": "ffff-1", "stream_id": "task/one111",'
    ' "stream_seq": 1, "type": "TaskAdded", "schema_version": 1,'
    ' "occurred_at": "2026-08-04T17:30:00+00:00",'
    ' "recorded_at": "2026-08-04T17:30:00+00:00",'
    ' "metadata": {"actor": "agent", "source_file": "alpha.md"},'
    ' "payload": {"delta": {"ID": [null, "one111"]}, "snapshot":'
    ' {"title": "One", "done": false, "fields": {"ID": "one111"},'
    ' "list": "alpha"}}}\n'
)
REFUSED = 'refused, no list or journal is written'
CANNOT_REBUILD = 'the journal cannot rebuild the line'
NO_GAMMA = "the journal holds the list 'gamma', but it has no list file"
ANOTHER_LINE = 'the new text has another line than'
# A list with each kind of line that `Revision` tells apart.
REVISED = """# A
- [ ] x
<!-- c -->
## Open

- [ ] a
      b

      c

<!-- Add items here -->

- [ ] d [ID:ddd111]

## Done
- [x] e

- [x] f
end"""


class DryRunTests(TestCase):
    """Round-trip tests for a run without `--write`."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)

    def test_change(t) -> None:
        write_files(t.source, alpha=ALPHA, beta=BETA, gamma=GAMMA)
        (t.source / 'notes.md').write_text('# Notes\n\n- [ ] no list\n')
        (t.source / '.journal').mkdir()
        (t.source / '.journal' / 'log.jsonl').write_text(RECORD)
        before = tree(t.source)

        out, err, code = run_script(str(t.source))

        t.assertEqual(out, f'{CHANGES}dry run: nothing is written\n')
        t.assertEqual(err, '')
        t.assertIsNone(code)
        t.assertEqual(tree(t.source), before)

    def test_id_of_a_closed_task(t) -> None:
        # The first id for this task is i50m0s, which the journal holds.
        write_files(t.source, **{'a-list': '## Open\n- [ ] a\n'})
        (t.source / '.journal').mkdir()
        (t.source / '.journal' / 'log.jsonl').write_text(
            RECORD.replace('one111', 'i50m0s')
        )

        out, _, _ = run_script(str(t.source))

        t.assertIn('+- [ ] a [ID:i1igo5]\n', out)

    def test_file_that_the_source_skips(t) -> None:
        write_files(t.source, gamma=GAMMA)
        (t.source / '.a-list.md').write_bytes(b'\xff')

        ret = run_script(str(t.source))

        change = 'gamma.md: 0 new ids, 0 lines go\n'
        printed = f'{change}dry run: nothing is written\n'
        t.assertEqual(ret, (printed, '', None))

    @patch('battodo.lock.WAIT', SHORT)
    def test_held_lock(t) -> None:
        write_files(t.source, alpha=ALPHA)

        with held(t.source):
            ret = run_script(str(t.source))

        refusal = (
            f"'{t.source}' is in use by another btodo: run the command again"
        )
        t.assertEqual(ret, ('', '', refusal))


class ArgumentTests(TestCase):
    """Round-trip tests for the arguments that the script refuses."""

    def test_arguments(t) -> None:
        source = a_source(t)
        write_files(source, alpha=ALPHA)
        before = tree(source)
        missing = source / 'missing'
        inside, above = source / 'backup', source.parent
        link = above / 'link'
        link.symlink_to(source)
        write = [str(source), '--write', '--backup']
        cases = {
            'a missing source': (
                [str(missing)],
                f'{missing} is not a directory',
            ),
            'a write without a backup': (
                [str(source), '--write'],
                '--write needs --backup',
            ),
            'a backup in the source': (
                [*write, str(inside)],
                f'{inside} is in the source directory',
            ),
            'a backup in the source, through a link': (
                [*write, str(link / 'backup')],
                f'{link / "backup"} is in the source directory',
            ),
            'a backup in the source that a link names': (
                [str(link), *write[1:], str(inside)],
                f'{inside} is in the source directory',
            ),
            'a backup directory that exists': (
                [*write, str(above)],
                f'{above} exists',
            ),
        }
        for name, (args, refusal) in cases.items():
            with t.subTest(f'refuses {name}'):
                out, err, code = run_script(*args)

                t.assertEqual(out, '')
                t.assertEqual(last_line(err), refusal)
                t.assertEqual(code, 2)
                t.assertEqual(tree(source), before)


class ListImportTests(TestCase):
    """Tests for `ListImport` in the script."""

    def test_check(t) -> None:
        source = a_source(t)
        write_files(source, **{'a-list': '# A\n\n## Open\n'})
        todo = TodoSource(source).lists[0]
        # A wrong edit: line 1, which is no task, gets an id.
        one = run_path(str(SCRIPT))['ListImport'](todo, {0: 'aaa111'})

        with t.assertRaises(ValueError) as caught:
            one.check('# A [ID:aaa111]\n\n## Open\n')

        t.assertEqual(
            str(caught.exception), f"a-list.md:1: {ANOTHER_LINE}: '# A'"
        )


class RevisionTests(TestCase):
    """Tests for `Revision` in the script.

    Each case replaces one part of `REVISED` to make the new text.
    """

    def setUp(t) -> None:
        t.revision = run_path(str(SCRIPT))['Revision']

    def test_check(t) -> None:
        allowed = {
            'no change': ('', ''),
            'a new id of a task': ('- [ ] a\n', '- [ ] a [ID:aaa111]\n'),
            'a lost hint': ('<!-- Add items here -->\n', ''),
            'lost blank lines between two tasks': (
                '\n\n<!-- Add items here -->\n\n',
                '\n<!-- Add items here -->\n',
            ),
            # The import makes neither edit below. The check does not know
            # the ids of a task or the section of a line.
            'a second id of a task': (
                '[ID:ddd111]\n',
                '[ID:ddd111] [ID:ddd222]\n',
            ),
            'a lost blank line between two closed tasks': (
                '- [x] e\n\n',
                '- [x] e\n',
            ),
        }
        for name, (part, other) in allowed.items():
            with t.subTest(f'allows {name}'):
                new = REVISED.replace(part, other)

                ret = t.revision(
                    'a-list.md', REVISED.split('\n'), new.split('\n')
                ).check()

                t.assertIsNone(ret)
        refused = {
            'a lost comment': ('<!-- c -->\n', '', 3, '<!-- c -->'),
            'a lost last task': (
                '- [ ] d [ID:ddd111]\n',
                '',
                13,
                '- [ ] d [ID:ddd111]',
            ),
            'a lost last line': ('\nend', '', 19, 'end'),
            'a lost blank line below a heading': (
                '## Open\n\n',
                '## Open\n',
                5,
                '',
            ),
            'a lost blank line in a description': ('b\n\n', 'b\n', 8, ''),
            'a lost blank line after the last task': (
                '\n\n## Done',
                '\n## Done',
                14,
                '',
            ),
            'a new id of a heading': ('# A\n', '# A [ID:aaa111]\n', 1, '# A'),
            'two new ids of a task': (
                '- [ ] a\n',
                '- [ ] a [ID:aaa111] [ID:aaa222]\n',
                6,
                '- [ ] a',
            ),
            'another new field of a task': (
                '- [ ] a\n',
                '- [ ] a [P:1]\n',
                6,
                '- [ ] a',
            ),
            'other text in a task': (
                '- [ ] a\n',
                '- [ ] b [ID:aaa111]\n',
                6,
                '- [ ] a',
            ),
            'a new line': ('# A\n', '# A\nnew\n', 2, '- [ ] x'),
            'a new last line': ('end', 'end\nnew', 20, None),
            'two lines that swap': (
                '- [ ] x\n<!-- c -->\n',
                '<!-- c -->\n- [ ] x\n',
                2,
                '- [ ] x',
            ),
        }
        for name, (part, other, number, line) in refused.items():
            with t.subTest(f'refuses {name}'):
                new = REVISED.replace(part, other)
                revision = t.revision(
                    'a-list.md', REVISED.split('\n'), new.split('\n')
                )

                with t.assertRaises(ValueError) as caught:
                    revision.check()

                t.assertEqual(
                    str(caught.exception),
                    f'a-list.md:{number}: {ANOTHER_LINE}: {line!r}',
                )


class RefusalTests(TestCase):
    """Round-trip tests for a source that the script refuses.

    Each case holds the lines below the `## Open` heading, which is line 3
    of the list, and the refusal.
    """

    maxDiff = None

    def test_list(t) -> None:
        cases = {
            'a comment after the last task': (
                '- [ ] a\n\n- [ ] b\n\n<!-- c -->\n\n## Done\n',
                "a-list.md:8: a line after the last task: '<!-- c -->'",
            ),
            'a comment between two tasks': (
                '- [ ] a\n<!-- c -->\n- [ ] b\n',
                f"a-list.md:5: {CANNOT_REBUILD}: '<!-- c -->'",
            ),
            'a comment and blank lines between two tasks': (
                '- [ ] a\n\n<!-- c -->\n\n- [ ] b\n',
                f"a-list.md:6: {CANNOT_REBUILD}: '<!-- c -->'",
            ),
            'other text after a hint between two tasks': (
                '- [ ] a\n<!-- Add items here --> b <!-- c -->\n- [ ] d\n',
                (
                    f'a-list.md:5: {CANNOT_REBUILD}: '
                    "'<!-- Add items here --> b <!-- c -->'"
                ),
            ),
            'a heading between two tasks': (
                '- [ ] a\n### h\n- [ ] b\n',
                f"a-list.md:5: {CANNOT_REBUILD}: '### h'",
            ),
            'a refused line below a blank line that goes': (
                '- [ ] a\n\n- [ ] b\n### h\n',
                f"a-list.md:7: {CANNOT_REBUILD}: '### h'",
            ),
            'an indent of four spaces': (
                '- [ ] a\n    - [ ] b [ID:bbb111]\n',
                f"a-list.md:5: {CANNOT_REBUILD}: '    - [ ] b [ID:bbb111]'",
            ),
            'a capital X': (
                '- [X] a [ID:aaa111]\n',
                f"a-list.md:4: {CANNOT_REBUILD}: '- [X] a [ID:aaa111]'",
            ),
            'one field twice': (
                '- [ ] a [P:1] [P:2] [ID:a]\n',
                f"a-list.md:4: {CANNOT_REBUILD}: '- [ ] a [P:1] [P:2] [ID:a]'",
            ),
            'two spaces before a field': (
                '- [ ] a  [P:1] [ID:aaa111]\n',
                f"a-list.md:4: {CANNOT_REBUILD}: '- [ ] a  [P:1] [ID:aaa111]'",
            ),
            'a space at the end of a task line': (
                '- [ ] a \n',
                f"a-list.md:4: {CANNOT_REBUILD}: '- [ ] a  [ID:i50m0s]'",
            ),
            'an empty id': (
                '- [ ] a [ID:]\n',
                f"a-list.md:4: {CANNOT_REBUILD}: '- [ ] a [ID:] [ID:i50m0s]'",
            ),
            'a blank line in a description': (
                '- [ ] a [ID:aaa111]\n      b\n\n      c\n- [ ] d\n',
                f"a-list.md:6: {CANNOT_REBUILD}: ''",
            ),
            'a second open section': (
                '- [ ] a\n\n## Open\n',
                'a-list.md:6: a second ## Open heading',
            ),
            'one id on two tasks': (
                '- [ ] a [ID:aaa111]\n- [ ] b [ID:aaa111]\n',
                'a-list.md:5: the id aaa111 is also at a-list.md:4',
            ),
            'a carriage return': (
                '- [ ] a\n- [ ] b\r\n',
                "a-list.md:5: the file holds another line than: '- [ ] b'",
            ),
        }
        for name, (body, refusal) in cases.items():
            with t.subTest(f'refuses {name}'):
                source = a_source(t)
                write_files(source, **{'a-list': f'# A\n\n## Open\n{body}'})
                before = tree(source)

                ret = run_script(str(source))

                t.assertEqual(ret, ('', '', f'{REFUSED}: {refusal}'))
                t.assertEqual(tree(source), before)

    def test_encoding(t) -> None:
        source = a_source(t)
        (source / 'a-list.md').write_bytes(b'# A\n\n## Open\n- [ ] a\xff\n')
        before = tree(source)

        ret = run_script(str(source))

        refusal = 'a-list.md:4: the line is not UTF-8'
        t.assertEqual(ret, ('', '', f'{REFUSED}: {refusal}'))
        t.assertEqual(tree(source), before)

    def test_journal(t) -> None:
        source = a_source(t)
        write_files(source, alpha=ALPHA)
        (source / '.journal').mkdir()
        (source / '.journal' / 'log.jsonl').write_text(RECORD + RECORD[:60])
        before = tree(source)

        ret = run_script(str(source))

        refusal = '.journal/log.jsonl: lines that hold no record: 2'
        t.assertEqual(ret, ('', '', f'{REFUSED}: {refusal}'))
        t.assertEqual(tree(source), before)


class WriteTests(TestCase):
    """Round-trip tests for a run with `--write`."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        write_files(t.source, alpha=ALPHA, beta=BETA, gamma=GAMMA)
        (t.source / '.journal').mkdir()
        t.log = t.source / '.journal' / 'log.jsonl'
        t.log.write_text(RECORD)
        t.before = tree(t.source)
        t.backup = t.source.parent / 'backup'
        t.args = [str(t.source), '--write', '--backup', str(t.backup)]

    def test_write(t) -> None:
        out, err, code = run_script(*t.args)

        t.assertEqual(out, f'{CHANGES}{written(3, t.backup)}')
        t.assertEqual(err, '')
        t.assertIsNone(code)
        t.assertEqual(files(t.source), WRITTEN)
        t.assertEqual(replayed(t.source), WRITTEN)
        t.assertEqual(tree(t.backup), t.before)

    def test_record(t) -> None:
        run_script(*t.args)

        ret = t.log.read_text()

        t.assertTrue(ret.startswith(RECORD))
        _, _, beta, _ = map(loads, ret.splitlines())
        t.assertEqual(beta['type'], 'ListImported')
        t.assertEqual(beta['stream_id'], 'list/zog84a')
        t.assertEqual(
            beta['metadata'], {'actor': 'import', 'source_file': 'beta.md'}
        )
        t.assertEqual(
            beta['payload'],
            {
                'snapshot': {
                    'name': 'beta',
                    'header': ['# Beta', '', '## Open', ''],
                    'footer': [],
                    'children': [
                        {
                            'title': 'Three',
                            'done': True,
                            'fields': {'ID': 'm6kf0n'},
                        }
                    ],
                }
            },
        )

    def test_second_run(t) -> None:
        run_script(*t.args)
        after = tree(t.source)
        second = t.source.parent / 'second'
        runs = {
            'a dry run': [str(t.source)],
            'a write': [*t.args[:-1], str(second)],
        }
        for name, args in runs.items():
            with t.subTest(f'{name} has nothing to import'):
                ret = run_script(*args)

                t.assertEqual(ret, ('nothing to import\n', '', None))
                t.assertEqual(tree(t.source), after)
                t.assertFalse(second.exists())

    def test_new_list(t) -> None:
        run_script(*t.args)
        write_files(t.source, delta='# Delta\n\n## Open\n')

        ret = run_script(*t.args[:-1], str(t.source.parent / 'second'))

        change = 'delta.md: 0 new ids, 0 lines go\n'
        done = written(1, t.source.parent / 'second')
        t.assertEqual(ret, (f'{change}{done}', '', None))
        t.assertEqual(replayed(t.source), files(t.source))

    def test_crash(t) -> None:
        append = Journal.append
        for count in (0, 1):
            with t.subTest(f'a run after a crash past record {count}'):
                source, backup = t.source.parent / f'{count}', t.backup
                copytree(t.source, source)
                args = [str(source), '--write', '--backup']
                effects = [append] * count + [crash]
                with patch.object(
                    Journal,
                    'append',
                    autospec=True,
                    side_effect=in_turn(effects),
                ):
                    t.assertRaises(
                        InterruptedError,
                        run_script,
                        *args,
                        str(backup / f'{count}'),
                    )

                _, err, code = run_script(
                    *args, str(backup / f'{count}-again')
                )

                t.assertEqual(err, '')
                t.assertIsNone(code)
                t.assertEqual(files(source), WRITTEN)
                t.assertEqual(replayed(source), WRITTEN)
                t.assertEqual(
                    [event['type'] for event in Journal(source).events],
                    ['TaskAdded', *['ListImported'] * 3],
                )

    def test_crash_in_a_list_file(t) -> None:
        printed: list[str] = []

        def stop(descriptor: int) -> None:
            printed.append(cast(StringIO, sys.stdout).getvalue())
            raise KeyboardInterrupt

        # The stop comes in the second list, after its text is written.
        with patch('battodo.mutate.replacement.fsync', autospec=True) as sync:
            sync.side_effect = in_turn([fsync, stop])
            t.assertRaises(KeyboardInterrupt, run_script, *t.args)
        stopped = tree(t.source)

        _, _, code = run_script(*t.args[:-1], str(t.source.parent / 'second'))

        t.assertEqual(printed, [f'{CHANGES}{writing(3, t.backup)}'])
        alpha = {'alpha.md': WRITTEN['alpha'].encode()}
        t.assertEqual(stopped, {**t.before, **alpha})
        t.assertIsNone(code)
        t.assertEqual(files(t.source), WRITTEN)
        t.assertEqual(replayed(t.source), WRITTEN)

    def test_crash_in_a_journal_line(t) -> None:
        def cut(*args: Any, **kwargs: Any) -> None:
            t.log.write_text(RECORD + RECORD[:60])
            raise InterruptedError

        with patch.object(Journal, 'append', autospec=True, side_effect=cut):
            t.assertRaises(InterruptedError, run_script, *t.args)
        again = [*t.args[:-1], str(t.source.parent / 'second')]
        refusal = '.journal/log.jsonl: lines that hold no record: 2'

        # Two cycles: the refusal is what sends the owner to the backup.
        _, _, refused = run_script(*again)
        t.assertEqual(refused, f'{REFUSED}: {refusal}')

        rmtree(t.source)
        copytree(t.backup, t.source)

        _, _, code = run_script(*again)

        t.assertIsNone(code)
        t.assertEqual(files(t.source), WRITTEN)
        t.assertEqual(replayed(t.source), WRITTEN)

    def test_lock_for_the_whole_run(t) -> None:
        steps: list[tuple[str, bool]] = []

        def watched(step: Any) -> Any:
            def call(*args: Any, **kwargs: Any) -> Any:
                steps.append((step.__qualname__, is_locked(t.source)))
                return step(*args, **kwargs)

            return call

        with (
            patch.object(TodoSource, '__init__', watched(TodoSource.__init__)),
            patch.object(Replacement, 'write', watched(Replacement.write)),
            patch.object(Journal, 'append', watched(Journal.append)),
        ):
            _, _, code = run_script(*t.args)

        t.assertIsNone(code)
        t.assertEqual(
            steps,
            [
                ('TodoSource.__init__', True),
                *[('Replacement.write', True)] * 2,
                *[('Journal.append', True)] * 3,
                # The last check reads the source again.
                ('TodoSource.__init__', True),
            ],
        )

    def test_list_with_no_change(t) -> None:
        gamma = t.source / 'gamma.md'
        utime(gamma, (0, 0))

        run_script(*t.args)

        t.assertEqual(gamma.stat().st_mtime, 0)

    def test_linked_source(t) -> None:
        link = t.source.parent / 'link'
        link.symlink_to(t.source)

        _, err, code = run_script(str(link), *t.args[1:])

        t.assertEqual(err, '')
        t.assertIsNone(code)
        t.assertTrue(link.is_symlink())
        t.assertEqual(files(t.source), WRITTEN)
        t.assertEqual(replayed(t.source), WRITTEN)
        copies = [t.backup, *t.backup.rglob('*')]
        t.assertFalse(any(path.is_symlink() for path in copies))
        t.assertEqual(tree(t.backup), t.before)

    def test_change_during_the_run(t) -> None:
        def copy_and_edit(source: Path, backup: Path) -> None:
            write_files(source, beta=f'{BETA}\n- [ ] Late')

        with patch('shutil.copytree', autospec=True) as copy:
            copy.side_effect = copy_and_edit
            _, _, code = run_script(*t.args)

        t.assertEqual(
            code,
            f'{REFUSED}: beta.md:6: the file holds another line than: None',
        )
        late = {'beta.md': f'{BETA}\n- [ ] Late'.encode()}
        t.assertEqual(tree(t.source), {**t.before, **late})

    def test_change_after_the_import(t) -> None:
        run_script(*t.args)
        cases = {
            'another line': (
                '# Gamma\n\n## Open\n\n## Doing\n',
                "gamma.md:5: the journal gives another line than: '## Doing'",
            ),
            'carriage returns': (
                GAMMA.replace('\n', '\r\n'),
                "gamma.md:1: the file holds another line than: '# Gamma'",
            ),
            'no open section': ('# Gamma\n', NO_GAMMA),
        }
        for name, (text, refusal) in cases.items():
            with t.subTest(f'refuses {name}'):
                write_files(t.source, gamma=text)
                edited = tree(t.source)

                ret = run_script(str(t.source))

                t.assertEqual(ret, ('', '', f'{REFUSED}: {refusal}'))
                t.assertEqual(tree(t.source), edited)

    def test_missing_list_file(t) -> None:
        run_script(*t.args)
        (t.source / 'gamma.md').unlink()
        write_files(t.source, delta='# Delta\n\n## Open\n- [ ] Four\n')
        edited = tree(t.source)
        second = t.source.parent / 'second'

        ret = run_script(*t.args[:-1], str(second))

        t.assertEqual(ret, ('', '', f'{REFUSED}: {NO_GAMMA}'))
        t.assertEqual(tree(t.source), edited)
        t.assertFalse(second.exists())

    def test_other_text_in_the_write(t) -> None:
        write = Replacement.write

        # An editor, which takes no lock, changes the list after each write.
        def write_other(replacement: Replacement) -> None:
            write(replacement)
            text = files(t.source)['alpha']
            write_files(
                t.source, alpha=text.replace('free text', 'other text')
            )

        with patch.object(
            Replacement, 'write', autospec=True, side_effect=write_other
        ):
            _, _, code = run_script(*t.args)

        t.assertEqual(
            code,
            'the import is not complete: alpha.md:20: '
            "the journal gives another line than: 'other text'\n"
            f'{advice(t.backup)}',
        )

    @patch.object(Journal, 'append', autospec=True)
    def test_check_after_the_write(t, append: MagicMock) -> None:
        _, _, code = run_script(*t.args)

        append.assert_called()
        t.assertEqual(
            code,
            'the import is not complete: the journal does not hold alpha.md\n'
            f'{advice(t.backup)}',
        )


class AcceptedShapeTests(TestCase):
    """Round-trip tests for the shapes of a list that the script imports."""

    def test_list(t) -> None:
        cases = {
            'a hint after the last task': (
                '- [ ] a\n\n<!-- Add items here -->\n\n## Done\n',
                '- [ ] a [ID:i50m0s]\n\n\n## Done\n',
            ),
            'no line end at the end': ('- [ ] a', '- [ ] a [ID:i50m0s]'),
            'a closed top-level task': (
                '- [x] a\n- [ ] b\n',
                '- [x] a [ID:i50m0s]\n- [ ] b [ID:2lbroc]\n',
            ),
            'a hint between two tasks': (
                '- [ ] a\n\n<!-- Add items here -->\n\n- [ ] b\n',
                '- [ ] a [ID:i50m0s]\n- [ ] b [ID:2lbroc]\n',
            ),
            'blank lines around the tasks': (
                '\n\n- [ ] a\n\n\n## Done\n',
                '\n\n- [ ] a [ID:i50m0s]\n\n\n## Done\n',
            ),
            'no task': ('\n## Done\n', '\n## Done\n'),
        }
        for name, (body, expected) in cases.items():
            with t.subTest(f'imports {name}'):
                source = a_source(t)
                write_files(source, **{'a-list': f'# A\n\n## Open\n{body}'})
                backup = source.parent / 'backup'

                _, _, code = run_script(
                    str(source), '--write', '--backup', str(backup)
                )

                t.assertIsNone(code)
                text = f'# A\n\n## Open\n{expected}'
                t.assertEqual(files(source), {'a-list': text})
                t.assertEqual(replayed(source), {'a-list': text})


def files(source: Path) -> dict[str, str]:
    """The text of each list file, by the name of the list."""
    return {
        path.stem: path.read_bytes().decode() for path in source.glob('*.md')
    }


def replayed(source: Path) -> dict[str, str]:
    """The text that the journal gives for each list."""
    lists = Projection(Journal(source).events).lists
    return {name: ListText(state).text for name, state in lists.items()}


def written(count: int, backup: Path) -> str:
    """The last three lines of a run that imported `count` lists."""
    done = f'imported {count} lists; the backup is {backup}\n'
    return f'{writing(count, backup)}{done}'


def writing(count: int, backup: Path) -> str:
    """The two lines that a run prints before it writes `count` lists."""
    return (
        f'writing {count} lists; '
        'if the run stops, run again with a new backup directory\n'
        f'if that run refuses the journal, restore the backup {backup} first\n'
    )


def advice(backup: Path) -> str:
    """What a run says to do after an import that is not complete."""
    return (
        f'restore the backup {backup}, '
        'then run again with a new backup directory'
    )


def is_locked(source: Path) -> bool:
    """Whether a program holds the lock on the source."""
    descriptor = os_open(source, O_RDONLY)
    try:
        flock(descriptor, LOCK_EX | LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        close(descriptor)
    return False


def crash(*args: Any, **kwargs: Any) -> None:
    """Stop the run, as the end of its process does."""
    raise InterruptedError


def in_turn(functions: list[Any]) -> Any:
    """A function that calls the next of `functions` at each call."""
    rest = iter(functions)
    return lambda *args, **kwargs: next(rest)(*args, **kwargs)


def a_source(t: TestCase) -> Path:
    """An empty source directory, in a directory of its own."""
    tmp = TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    source = Path(tmp.name).resolve() / 'source'
    source.mkdir()
    return source


def write_files(source: Path, **texts: str) -> None:
    """Write each text to the file of the list that carries its name."""
    for name, text in texts.items():
        (source / f'{name}.md').write_bytes(text.encode())


def tree(directory: Path) -> dict[str, bytes]:
    """The bytes of each file below the directory, by its relative path."""
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob('*')
            if path.is_file()
    }  # fmt: skip


def run_script(*args: str) -> tuple[str, str, Any]:
    """Run the script. Returns stdout, stderr and the exit code.

    The code of a refusal is its message, which Python prints on stderr,
    with exit code 1. The code is None when the script ends by itself.
    """
    out, err = StringIO(), StringIO()
    with (
        patch.object(sys, 'argv', [str(SCRIPT), *args]),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        try:
            run_path(str(SCRIPT), run_name='__main__')
        except SystemExit as exit:
            return out.getvalue(), err.getvalue(), exit.code
    return out.getvalue(), err.getvalue(), None


def last_line(err: str) -> str:
    """The message of an argparse error, without the usage above it."""
    return err.splitlines()[-1].removeprefix('import_lists.py: error: ')
