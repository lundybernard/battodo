"""CLI tests for a supplied text that breaks the format of a task line.

A task is one line of its list, so a title, a repeat or tags that would
split the line are refused. So are a title or tags that would read back as
something else. Each test compares the whole output and the exit code of
each write, and what the write leaves in the source.
"""

from collections.abc import Callable
from itertools import product
from json import dumps, loads
from pathlib import Path
from unittest import TestCase

from battodo.journal import Journal
from tests.environment import SOURCE_VAR
from tests.integration.lists_test import write
from tests.integration.projection_test import an_import, replayed
from tests.integration.refusal_order_test import held
from tests.sources import source_dir

from .cli_runner import run_cli
from .empty_input_cli_test import (
    a_source_of_a_closed_task,
    a_source_of_an_open_task,
)

# Each line break that ends a task line when its list is read again.
LINE_ENDS = ('\n', '\r', '\r\n')
# U+2028 LINE SEPARATOR and U+0085 NEXT LINE. `str.splitlines` ends a line at
# each, and the reader of a list does not.
OTHER_LINE_ENDS = ('\u2028', '\x85')
# Each field that the reader of a list knows.
KNOWN_FIELDS = (
    'P',
    'LOE',
    'DUE',
    'BUMPED',
    'ADDED',
    'REPEAT',
    'TAGS',
    'ID',
)
# Each holds a bracket and no start of a known field.
OTHER_TITLES = (
    'Fix [p:5] now',
    'Fix [Due:5] now',
    'Fix [ P:5] now',
    'Fix [P] now',
    'Fix [XP:5] now',
    'Fix [WIP] now',
    'Fix [X:1] now',
    'Fix [id:abc now',
    'Fix a]b now]',
)
OTHER_TAGS = ('x[p:5', 'x[Due:5', 'x[ P:5', 'x[P', 'x[XP:5', 'x[WIP', 'x[X:1')


class LineTextTests(TestCase):
    """CLI tests for each write that puts a supplied text on a task line."""

    maxDiff = None

    def assert_refused(t, option: str, text: str, refusal: str) -> None:
        """Each write of `text` is refused, and no file changes."""
        for name, (a_source, args) in writes(option, text).items():
            with t.subTest(name, option=option, text=text):
                source = a_source(t)
                before = held(source)

                ret = run_cli(args, {SOURCE_VAR: str(source)})

                t.assertEqual(ret, ('', f'{refusal}\n', 1))
                t.assertEqual(held(source), before)

    def test_line_break(t) -> None:
        """A line break is refused, as is a trailing one."""
        for end in LINE_ENDS:
            refused = {
                'title': (f'A{end}title', 'title'),
                'repeat': (f'7d{end}', 'REPEAT'),
                'tags': (f'a-tag{end}', 'TAGS'),
            }
            for option, (text, name) in refused.items():
                t.assert_refused(
                    option,
                    text,
                    f'{name} must hold no line break, not {text!r}',
                )

    def test_other_line_end(t) -> None:
        """A title and tags that hold one are accepted and read back whole."""
        for end in OTHER_LINE_ENDS:
            with t.subTest(end=end):
                env = {SOURCE_VAR: str(a_source_of_an_open_task(t))}
                title, tag = f'A{end}title', f'a{end}tag'
                options = ['--title', title, '--tags', tag]

                _, err, code = run_cli(
                    ['task', 'ta01ab', 'update', *options], env
                )
                out, *_ = run_cli(
                    ['task', 'ta01ab', 'show', '--format', 'json'], env
                )
                shown = loads(out)

                t.assertEqual((err, code), ('', 0))
                t.assertEqual((shown['title'], shown['tags']), (title, [tag]))

    def test_field_marker(t) -> None:
        """The start of a known field is refused, closed or not."""
        forms = ('Fix [P:] now', 'Fix [P: 5] now', '[[P:5]]', 'Fix [P:5 now')
        texts = {
            **{f'Fix [{name}:5] now': f'[{name}:' for name in KNOWN_FIELDS},
            **dict.fromkeys(forms, '[P:'),
        }
        options = {'title': 'title', 'tags': 'TAGS'}
        for (text, marker), (option, name) in product(
            texts.items(), options.items()
        ):
            t.assert_refused(
                option,
                text,
                f'{name} must hold no field marker {marker!r}, not {text!r}',
            )

    def test_closing_bracket_in_tags(t) -> None:
        """A `]` ends the field early, so tags that hold one are refused."""
        for text in (']', ']x', 'x]y', 'x]', 'x,y],z', 'x[WIP]'):
            t.assert_refused(
                'tags', text, f"TAGS must hold no ']', not {text!r}"
            )

    def test_other_bracket(t) -> None:
        """A bracket that starts no known field reads back whole."""
        cases = [
            *(('title', title, title) for title in OTHER_TITLES),
            *(('tags', tag, [tag]) for tag in OTHER_TAGS),
        ]
        for option, text, expected in cases:
            with t.subTest(option=option, text=text):
                env = {SOURCE_VAR: str(a_source_of_an_open_task(t))}
                args = ['task', 'ta01ab', 'update', f'--{option}', text]

                _, err, code = run_cli(args, env)
                out, *_ = run_cli(
                    ['task', 'ta01ab', 'show', '--format', 'json'], env
                )

                t.assertEqual((err, code), ('', 0))
                t.assertEqual(loads(out)[option], expected)

    def test_bracket_in_a_repeat(t) -> None:
        """A repeat that holds one is no recurrence."""
        for text in ('7d[P:3', '7d [LOE:2]', '7d]'):
            t.assert_refused(
                'repeat', text, f'unrecognised REPEAT value: {text!r}'
            )

    def test_outer_spaces_of_a_title(t) -> None:
        """The list, the journal and its replay hold the title without them."""
        original = a_source_of_an_open_task(t) / 'a-list.md'
        imported = an_import('a-list', original.read_text(encoding='utf-8'))
        cases = writes('title', '  A new title  ')
        for name in ('add', 'add below a task', 'update', 'reopen'):
            with t.subTest(name):
                a_source, args = cases[name]
                source = a_source(t)

                _, err, code = run_cli(args, {SOURCE_VAR: str(source)})
                text = (source / 'a-list.md').read_text(encoding='utf-8')
                events = Journal(source).events
                replay = replayed([imported, *events])

                t.assertEqual((err, code), ('', 0))
                t.assertIn('- [ ] A new title [', text)
                t.assertIn('"A new title"', dumps(events))
                t.assertEqual(replay, {'a-list': text})

    def test_reopen_of_an_empty_title(t) -> None:
        """The list and the replay of its journal hold the same line."""
        source = source_dir(t)
        env = {SOURCE_VAR: str(source)}
        line = '- [ ] [P:1] [ID:ta01ab]'
        path = write(source, 'a-list', line)
        imported = an_import('a-list', path.read_text(encoding='utf-8'))
        run_cli(['task', 'ta01ab', 'done', '--date', '2026-08-05'], env)

        ret = run_cli(['task', 'ta01ab', 'update'], env)
        text = path.read_text(encoding='utf-8')
        replay = replayed([imported, *Journal(source).events])

        t.assertEqual(replay, {'a-list': text})
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))


def writes(
    option: str, text: str
) -> dict[str, tuple[Callable[[TestCase], Path], list[str]]]:
    """The source and the arguments of each write that takes `text`.

    `option` names the input of `text`. An add takes a title with no
    option.
    """
    named = [f'--{option}', text]
    added = [text] if option == 'title' else ['A new task', *named]
    return {
        'add': (a_source_of_an_open_task, ['list', 'a-list', 'add', *added]),
        'add below a task': (
            a_source_of_an_open_task,
            ['task', 'ta01ab', 'add', *added],
        ),
        'update': (
            a_source_of_an_open_task,
            ['task', 'ta01ab', 'update', *named],
        ),
        'move': (
            a_source_of_two_lists,
            ['task', 'ta01ab', 'update', *named, '--list', 'b-list'],
        ),
        'reopen': (
            a_source_of_a_closed_task,
            ['task', 'ta01ab', 'update', *named],
        ),
    }


def a_source_of_two_lists(t: TestCase) -> Path:
    """A source of an open task in `a-list`, beside an empty `b-list`."""
    source = a_source_of_an_open_task(t)
    write(source, 'b-list')
    return source
