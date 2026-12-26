"""CLI tests for a value that btodo cannot read.

Each one is reported on stderr with the name of its field, and the command
exits 1. The text of a Python error never reaches the user.
"""

from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.sources import held, source_dir, write

from .cli_runner import run_cli


class UnreadableValueTests(TestCase):
    """CLI tests for the refusal of a value that btodo cannot read."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', '- [ ] A task [P:3] [LOE:2]')
        t.env = {SOURCE_VAR: str(t.source)}

    def test_supplied_number(t) -> None:
        commands = {
            'add': ('list', 'a-list', 'add', 'A new task'),
            'update': ('task', 'A task', 'update'),
        }
        options = {'-p': 'P', '--loe': 'LOE'}
        original = held(t.source)

        for option, field in options.items():
            for command, args in commands.items():
                for size in (10, 4301):
                    with t.subTest(command, option=option, size=size):
                        ret = run_cli([*args, option, '9' * size], t.env)

                        text = f'{field} must hold at most 9 digits, not'
                        t.assertEqual(ret, ('', f'{text} {size}\n', 1))
                        t.assertEqual(held(t.source), original)
