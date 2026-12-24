"""Property test for `scripts/import_lists.py` on drawn lists."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hypothesis import event, given
from hypothesis import strategies as st

from battodo.parser import OPEN_HEADING
from tests.import_script import (
    REFUSED,
    files,
    journal_texts,
    run_script,
    tree,
    write_files,
)

from .strategies import document, grammar

HINT = '<!-- Add items here, one per line -->'
TASK_RE = re.compile(r'\s*- \[[ xX]\]')
ID_RE = re.compile(r'\[ID:[^\]]*\]')
NEW_ID_RE = re.compile(r' \[ID:[0-9a-z]{6}\]$')
# The script imports each list that holds no other line.
PLAIN_LINES = ['- [ ] a', '- [x] b [P:1]', '', HINT]
OTHER_LINES = ['  - [ ] c', '    - [ ] d', f'{HINT} text -->']
LINES = st.one_of(
    st.sampled_from([*PLAIN_LINES, *OTHER_LINES]),
    grammar.task_lines,
    grammar.notes,
    grammar.comments,
)
_PLAIN_RUNS = st.lists(st.sampled_from(PLAIN_LINES), max_size=6)
TEXTS = st.one_of(
    _PLAIN_RUNS,
    st.lists(LINES, max_size=6),
).map(document)


class ImportTests(TestCase):
    """Property tests for a run with `--write`."""

    @given(st.lists(TEXTS, min_size=1, max_size=3))
    def test_replay(t, texts: list[str]) -> None:
        """The files and the journal hold the new lists, or no byte changes.

        `imported` gives the lines of each new list, and no two tasks have
        one id.
        """
        drawn = {f'list{number}': text for number, text in enumerate(texts)}
        with TemporaryDirectory() as tmp:
            source = Path(tmp).resolve() / 'source'
            source.mkdir()
            write_files(source, **drawn)
            before = tree(source)
            backup = source.parent / 'backup'

            _, _, code = run_script(
                str(source), '--write', '--backup', str(backup)
            )

            event('refused' if code else 'imported')
            if code:
                t.assertTrue(code.startswith(REFUSED), code)
                t.assertEqual(tree(source), before)
                lines = '\n'.join(texts).split('\n')
                t.assertTrue(set(lines) - {OPEN_HEADING, *PLAIN_LINES})
            else:
                written = files(source)
                t.assertEqual(journal_texts(source), written)
                t.assertEqual(tree(backup), before)
                for name, text in drawn.items():
                    lines = written[name].split('\n')
                    t.assertEqual(lines, imported(text, lines))
                written_text = '\n'.join(written.values())
                ids = ID_RE.findall(written_text)
                distinct = set(ids)
                t.assertEqual(len(ids), len(distinct))


def imported(text: str, written: list[str]) -> list[str]:
    """The lines that an import gives, worked out apart from the script.

    Only the value of each new id comes from the `written` lines.
    """
    return [
        with_new_id(line, other)
        for line, other in zip(kept(text), written, strict=True)
    ]


def kept(text: str) -> list[str]:
    """The lines with no hint, and with no blank line between two tasks."""
    lines = [line for line in text.split('\n') if not is_hint(line)]
    tasks = [
        index for index, line in enumerate(lines) if TASK_RE.match(line)
    ] or [0]
    return [
        line
        for index, line in enumerate(lines)
            if line.strip() or not tasks[0] < index < tasks[-1]
    ]  # fmt: skip


def is_hint(line: str) -> bool:
    """Whether one comment that says where to add a task is the whole line."""
    end = line.find('-->') + len('-->')
    return line.startswith('<!-- Add items here') and end == len(line)


def with_new_id(line: str, written: str) -> str:
    """The line, with the new id of `written` if it is a task with no id."""
    if not TASK_RE.match(line) or ID_RE.search(line):
        return line
    found = NEW_ID_RE.search(written)
    return f'{line}{found[0]}' if found else f'{line} and a new id'
