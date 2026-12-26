"""CLI tests for a control character in a supplied text and in a stored one.

A write refuses it in each text that a call names. A source can hold one
from before that rule, and each command still reads and writes its task.
"""

from datetime import datetime
from itertools import product
from json import loads
from pathlib import Path
from typing import Any
from unicodedata import category
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, TZ
from tests.import_script import files, journal_texts
from tests.journals import ENVELOPE, a_record, write_journal
from tests.sources import empty_dir, file_texts, make_source, source_dir

from .failed_write_cli_test import run_on
from .journal_read_cli_test import an_imported_source

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# Each character that a case supplies, and what a refusal calls it.
KINDS = {
    '\t': 'tab',
    '\x00': 'control character U+0000',
    '\x1b': 'control character U+001B',
    '\x7f': 'control character U+007F',
    '\x85': 'control character U+0085',
    '\x9b': 'control character U+009B',
}
# The texts of a source from before the rule.
LIST_TITLE = 'An old\x1b list'
TITLE = 'An old\x1b[2J title\x00 of\x9b parts'
SHOWN_TITLE = 'An old\ufffd[2J title\ufffd of\ufffd parts'
TAG = 'an-old\x1b-tag'
LINE = 'An\told\x07 line.'
TASK = f"""\
- [ ] {TITLE} [P:3] [TAGS:{TAG}] [ID:st01ab]
      {LINE}
"""
STORED = f'# {LIST_TITLE}\n\n## Open\n\n{TASK}'


class SuppliedControlTests(TestCase):
    """CLI tests for each command that takes a text."""

    maxDiff = None

    def assert_refused(t, args: list[str], refusal: str) -> None:
        """The command exits 1 with the refusal, and no file changes.

        Each command gets a source of its own, so a command that writes
        changes no other case.
        """
        source = an_imported_source(t)
        before = file_texts(source)

        ret = run_on(source, *args)

        t.assertEqual(ret, ('', f'{refusal}\n', 1))
        t.assertEqual(file_texts(source), before)

    def test_one_line(t) -> None:
        """The refusal names the text and the kind of the character."""
        for character, kind in KINDS.items():
            text = f'A{character}text'
            for name, commands in one_line_inputs(text).items():
                for args in commands:
                    with t.subTest(args=args):
                        t.assert_refused(
                            args, f'{name} must hold no {kind}, not {text!r}'
                        )

    def test_repeat(t) -> None:
        """The repeat parser reads past one of white space at an end."""
        for character in ('\t', '\x85'):
            text = f'7d{character}'
            with t.subTest(text=text):
                t.assert_refused(
                    ['task', 'ta01ab', 'update', '--repeat', text],
                    f'REPEAT must hold no {KINDS[character]}, not {text!r}',
                )

    def test_description(t) -> None:
        """A line of a description holds none, at its start included."""
        commands = (
            ['list', 'a-list', 'add', 'A new task'],
            ['task', 'ta01ab', 'add', 'A new task'],
            ['task', 'ta01ab', 'update'],
        )
        for command, (character, kind) in product(commands, KINDS.items()):
            line = f'{character}A line.'
            with t.subTest(command=command, line=line):
                t.assert_refused(
                    [*command, '--description', f'A first line.\n{line}'],
                    f'description line {line!r} holds a {kind}',
                )


def one_line_inputs(text: str) -> dict[str, list[list[str]]]:
    """Each command that takes `text`, by the name that a refusal gives it."""
    task, a_list = ['task', 'ta01ab'], ['list', 'a-list']
    pair = f'a_key={text}'
    return {
        'title': [
            [*a_list, 'add', text],
            [*a_list, 'update', '--title', text],
            ['list', 'a-new-list', 'create', '--title', text],
            [*task, 'add', text],
            [*task, 'update', '--title', text],
        ],
        'TAGS': [
            [*a_list, 'add', 'A new task', '--tags', text],
            [*task, 'add', 'A new task', '--tags', text],
            [*task, 'update', '--tags', text],
        ],
        "attribute 'note'": [
            [*a_list, 'add', 'A new task', '--note', text],
            [*task, 'add', 'A new task', '--note', text],
            [*task, 'update', '--priority', '5', '--note', text],
            [*task, 'done', '--note', text],
            [*task, 'note', text],
        ],
        "attribute 'a_key'": [
            [*a_list, 'add', 'A new task', '--attrs', pair],
            [*task, 'add', 'A new task', '--attrs', pair],
            [*task, 'update', '--priority', '5', '--attrs', pair],
            [*task, 'done', '--attrs', pair],
            [*task, 'note', '--attrs', pair],
        ],
    }


class StoredControlTests(TestCase):
    """CLI tests for the commands on a source from before the rule."""

    maxDiff = None

    def setUp(t) -> None:
        clock = t.enterContext(patch(CLOCK, autospec=True))
        clock.now.return_value = FROZEN

    def test_update(t) -> None:
        """An update checks no text that it does not name, and keeps it."""
        texts = {TITLE, TAG, LINE, LIST_TITLE}
        update = ['task', 'st01ab', 'update']
        cases: dict[str, tuple[list[str], set[str]]] = {
            'a priority': ([*update, '--priority', '5'], set()),
            'a title': ([*update, '--title', 'A new title'], {TITLE}),
            'tags': ([*update, '--tags', 'a-tag'], {TAG}),
            'a description': ([*update, '--description', 'A line.'], {LINE}),
            'a move': ([*update, '--list', 'a-list'], set()),
            'a note': (['task', 'st01ab', 'note', 'A note'], set()),
            'a subtask': (['task', 'st01ab', 'add', 'A step'], set()),
            'a parked list': (
                ['list', 'stored', 'update', '--parked', 'yes'],
                set(),
            ),
        }
        for name, (args, replaced) in cases.items():
            with t.subTest(name):
                source = a_stored_source(t)

                _, err, code = run_on(source, *args)
                held = '\n'.join(files(source).values())

                t.assertEqual((err, code), ('', 0))
                t.assertEqual(
                    {text for text in texts if text in held}, texts - replaced
                )
                t.assertEqual(journal_texts(source), files(source))

    def test_reopen(t) -> None:
        """A close and a reopen give the task back as it was."""
        source = a_stored_source(t)
        run_on(source, 'task', 'st01ab', 'done')

        _, err, code = run_on(source, 'task', 'st01ab', 'update')

        t.assertEqual((err, code), ('', 0))
        t.assertIn(TASK, files(source)['stored'])
        t.assertIn(TASK, journal_texts(source)['stored'])

    def test_json(t) -> None:
        """The JSON output holds each text exactly, and in escapes."""
        source = a_stored_source(t)
        shown = json_of(t, source, 'task', 'st01ab', 'show')
        view = json_of(t, source, 'view', '--all')
        run_on(source, 'task', 'st01ab', 'done')

        history = json_of(t, source, 'task', 'st01ab', 'history')
        completed = json_of(t, source, 'completed')

        t.assertEqual(
            (shown['title'], shown['tags'], shown['description']),
            (TITLE, [TAG], LINE),
        )
        listed = {
            task['title']
            for group in view['categories']
            for task in group['tasks']
        }
        t.assertIn(TITLE, listed)
        t.assertEqual(history['title'], TITLE)
        (group,) = completed['categories']
        t.assertEqual([each['title'] for each in group['entries']], [TITLE])


class ShownControlTests(TestCase):
    """CLI tests for the text output on a source from before the rule."""

    maxDiff = None

    def setUp(t) -> None:
        clock = t.enterContext(patch(CLOCK, autospec=True))
        clock.now.return_value = FROZEN

    def test_output(t) -> None:
        """Each command that prints the title shows it without one."""
        source = a_stored_source(t)
        for args in (
            ['view', '--all'],
            ['task', 'st01ab', 'show'],
            ['task', 'st01ab', 'update', '--priority', '5'],
            ['task', 'st01ab', 'note', 'A note'],
            ['task', 'st01ab', 'done'],
            ['task', 'st01ab', 'history'],
            ['completed'],
        ):
            with t.subTest(args=args):
                out, err, code = run_on(source, *args)

                t.assertEqual((err, code), ('', 0))
                t.assertIn(SHOWN_TITLE, out)
                t.assertEqual(controls(out), {'\n'})

    def test_error(t) -> None:
        """An error that lists stored titles holds one line for each."""
        source = source_dir(t)
        # A journal can hold a line feed too.
        closes = (('st01ab', TITLE), ('lf01ab', 'A title\nof two lines'))
        records = [
            ENVELOPE
            | a_record('TaskCompleted', task_id, snapshot={'title': title})
            | {'seq': seq}
            for seq, (task_id, title) in enumerate(closes, 1)
        ]
        write_journal(source, records)
        expected = (
            "'a' matches 2 tasks in the journal:\n"
            'lf01ab  2026-10-02  A title\ufffdof two lines\n'
            f'st01ab  2026-10-02  {SHOWN_TITLE}\n'
        )

        ret = run_on(source, 'task', 'a', 'history')

        t.assertEqual(ret, ('', expected, 1))

    def test_error_of_a_path(t) -> None:
        source = make_source(empty_dir(t) / 'a\x1b-source')
        shown = f'{source.parent}/a\ufffd-source'

        ret = run_on(source, 'completed')

        t.assertEqual(
            ret, ('', f'completed log not found: {shown}/completed.md\n', 1)
        )

    def test_usage_error(t) -> None:
        """The parser quotes the text that the user typed."""
        source = a_stored_source(t)
        for args in (['--a\x1bn'], ['view', '--a\x1bn']):
            with t.subTest(args=args):
                out, err, code = run_on(source, *args)

                t.assertEqual((out, code), ('', 2))
                t.assertIn('error: unrecognized arguments: --a\ufffdn\n', err)
                t.assertEqual(controls(err), {'\n'})


def a_stored_source(t: TestCase) -> Path:
    """A source whose journal and whose files hold control characters."""
    return an_imported_source(t, stored=STORED)


def json_of(t: TestCase, source: Path, *args: str) -> Any:
    """The JSON output of a command that prints no control character."""
    out, err, code = run_on(source, *args, '--format', 'json')
    t.assertEqual((err, code), ('', 0))
    t.assertEqual(controls(out), {'\n'})
    return loads(out)


def controls(text: str) -> set[str]:
    """Each control character that `text` holds."""
    return {character for character in text if category(character) == 'Cc'}
