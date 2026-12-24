"""CLI tests for a supplied text that breaks the format of a task line.

A task is one line of its list, so a title, a repeat or tags that would
split the line are refused. Each test compares the whole output and the
exit code of each write, and what the write leaves in the source.
"""

from collections.abc import Callable
from json import loads
from pathlib import Path
from unittest import TestCase

from tests.integration.refusal_order_test import held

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


class LineTextTests(TestCase):
    """CLI tests for each write that puts a supplied text on a task line."""

    maxDiff = None

    def assert_refused(t, option: str, text: str, refusal: str) -> None:
        """Each write of `text` is refused, and no file changes."""
        for write, (a_source, args) in writes(option, text).items():
            with t.subTest(write, option=option, text=text):
                source = a_source(t)
                before = held(source)

                ret = run_cli(args, {'BATTODO_VIEW_SOURCE_DIR': str(source)})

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
                env = {
                    'BATTODO_VIEW_SOURCE_DIR': str(a_source_of_an_open_task(t))
                }
                title, tag = f'A{end}title', f'a{end}tag'
                options = ['--title', title, '--tags', tag]

                _, err, code = run_cli(['update', 'ta01ab', *options], env)
                out, *_ = run_cli(['show', 'ta01ab', '--format', 'json'], env)
                shown = loads(out)

                t.assertEqual((err, code), ('', 0))
                t.assertEqual((shown['title'], shown['tags']), (title, [tag]))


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
        'add': (a_source_of_an_open_task, ['add', 'a-list', *added]),
        'add --parent': (
            a_source_of_an_open_task,
            ['add', 'a-list', *added, '--parent', 'ta01ab'],
        ),
        'update': (a_source_of_an_open_task, ['update', 'ta01ab', *named]),
        'reopen': (a_source_of_a_closed_task, ['update', 'ta01ab', *named]),
    }
