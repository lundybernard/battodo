"""Tests for `scripts/import_lists.py`.

The round-trip tests run the script as a user runs it. `ListImportTests` and
`RevisionTests` load one class each, for the edits that no run makes.
"""

import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.lists import TodoSource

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
        cases = {
            'a missing source': (
                [str(missing)],
                f'{missing} is not a directory',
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
