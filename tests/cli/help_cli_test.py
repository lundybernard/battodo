"""Golden tests for the help of the program and of every command.

Each golden holds the help as Python 3.14 and later print it. The width
of the run keeps the help of each option on one line, so a new wording
changes one line of a golden.
"""

from pathlib import Path
from re import MULTILINE, Match, sub
from sys import version_info
from unittest import TestCase
from unittest.mock import patch

from .cli_runner import run_cli

GOLDEN_DIR = Path(__file__).parent / 'data' / 'golden'
# argparse reads the width from COLUMNS, and it colors the help on a
# host that forces color.
ENV = {'COLUMNS': '400', 'PYTHON_COLORS': '0'}

COMMANDS = (
    'view',
    'add',
    'show',
    'history',
    'update',
    'done',
    'note',
    'backfill',
    'completed',
    'init',
    'skill',
)
# The commands of each noun.
NOUNS = {
    'task': ('show', 'history', 'update', 'done', 'note', 'add'),
    'list': ('add',),
}


class HelpTests(TestCase):
    """Golden tests for the output of `--help`."""

    maxDiff = None

    def setUp(t) -> None:
        # From Python 3.14, argparse names the program of a command
        # after the running script, or after its module when `__main__`
        # has a spec.
        for target, value in (
            ('sys.argv', ['btodo']),
            ('__main__.__spec__', None),
        ):
            patcher = patch(target, value)
            patcher.start()
            t.addCleanup(patcher.stop)

    def test_program(t) -> None:
        for args in (['--help'], []):
            with t.subTest(args=args):
                ret = run_cli(args, ENV)
                t.assertEqual(ret, (golden('help.txt'), '', 0))

    def test_command(t) -> None:
        for command in COMMANDS:
            with t.subTest(command):
                ret = run_cli([command, '--help'], ENV)
                t.assertEqual(ret, (golden(f'help_{command}.txt'), '', 0))

    def test_noun(t) -> None:
        for noun, verbs in NOUNS.items():
            with t.subTest(noun):
                ret = run_cli([noun, '--help'], ENV)
                t.assertEqual(ret, (golden(f'help_{noun}.txt'), '', 0))

            for verb in verbs:
                with t.subTest(f'{noun} {verb}'):
                    ret = run_cli([noun, 'an-object', verb, '--help'], ENV)
                    expected = golden(f'help_{noun}_{verb}.txt')
                    t.assertEqual(ret, (expected, '', 0))


def golden(name: str) -> str:
    """Return the golden `name` as the running interpreter prints it."""
    text = (GOLDEN_DIR / name).read_text(encoding='utf-8')
    # Through Python 3.13, which ends in October 2029, the usage of a
    # command starts with the whole usage of the program.
    if version_info < (3, 14):
        text = sub(
            r'^usage: btodo (?=[a-z])',
            'usage: btodo [<args>] <command> ',
            text,
        )
    # Through Python 3.12, which ends in October 2028, each spelling of an
    # option shows the metavar.
    if version_info < (3, 13):
        text = sub(
            r'^  (-\w(?:, --\w+)+) ([A-Z_]+)$',
            repeat_metavar,
            text,
            flags=MULTILINE,
        )
    return text


def repeat_metavar(option: Match[str]) -> str:
    """Return the line of an option with the metavar after each spelling."""
    flags, metavar = option.groups()
    return '  ' + flags.replace(',', f' {metavar},') + f' {metavar}'
