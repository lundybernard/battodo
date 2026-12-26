"""CLI tests for a value that btodo cannot read.

Each one is reported on stderr with the name of its field, and the command
exits 1. The text of a Python error never reaches the user.
"""

from json import loads
from unittest import TestCase

from battodo.journal import Journal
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

    def test_stored_priority(t) -> None:
        """A record from before the limit stops no view and no change."""
        for size in (310, 4301):
            with t.subTest(size=size):
                source, priority = source_dir(t), '9' * size
                env = {SOURCE_VAR: str(source)}
                add = ['list', 'b-list', 'add', 'A stored task']
                run_cli(['list', 'b-list', 'create'], env)
                run_cli([*add, '-p', '123456789'], env)
                for path in (source / 'b-list.md', Journal(source).path):
                    text = path.read_text(encoding='utf-8')
                    path.write_text(
                        text.replace('123456789', priority), encoding='utf-8'
                    )

                out, *shown = run_cli(['view', '--format', 'json'], env)
                line, *changed = run_cli(
                    ['task', 'A stored task', 'update', '--loe', '3'], env
                )

                t.assertEqual(shown, ['', 0])
                t.assertEqual(changed, ['', 0])
                (category,) = loads(out)['categories']
                (task,) = category['tasks']
                t.assertEqual(task['priority'], 5.0)
                t.assertIn(f'- [ ] A stored task [P:{priority}] ', line)
                t.assertIn(' [LOE:3]\n', line)
