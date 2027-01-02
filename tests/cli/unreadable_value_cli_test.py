"""CLI tests for a value that btodo cannot read.

Each one is reported on stderr with the name of its field, and the command
exits 1. The text of a Python error never reaches the user.
"""

from json import dumps, loads
from unittest import TestCase

from battodo.journal import Journal
from tests.environment import SOURCE_VAR
from tests.sources import empty_dir, held, source_dir, write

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

    def test_item_count(t) -> None:
        count = '9' * 4301
        text = 'the item count must hold at most 4300 digits, not 4301\n'

        with t.subTest('from the environment'):
            ret = run_cli(['view'], t.env | {'BATTODO_VIEW_TOP': count})
            t.assertEqual(ret, ('', text, 1))

        with t.subTest('from the option'):
            out, err, code = run_cli(['view', '--top', count], t.env)

            # The usage of the command leads the error.
            _, _, error = err.partition('error: ')
            t.assertEqual((out, code), ('', 2))
            t.assertEqual(error, f'argument --top: {text}')

    def test_source_dir(t) -> None:
        """A path that no directory can have, for a read and for `init`."""
        directory = empty_dir(t)
        loop = directory / 'a-loop'
        loop.symlink_to(loop)
        config_file = directory / 'config.toml'
        config_file.write_text(
            '[batconf]\n'
            'default_env = "test"\n'
            '\n'
            '[test.battodo]\n'
            'source_dir = "/a\\u0000dir"\n',
            encoding='utf-8',
        )
        below = f'{directory}/missing/../a-loop/a-source'
        looped = 'source_dir leads into a loop of symbolic links:'
        cases = {
            'a loop of links': (
                {SOURCE_VAR: str(loop)},
                f"{looped} '{loop}'\n",
            ),
            'a directory below a loop': (
                {SOURCE_VAR: below},
                f"{looped} '{below}'\n",
            ),
            'a null character, which only a config file can hold': (
                {'BATTODO_CONFIG_FILE': str(config_file)},
                "source_dir must hold no null character, not '/a\\x00dir'\n",
            ),
        }

        for name, (env, text) in cases.items():
            for command in ('view', 'init'):
                with t.subTest(name, command=command):
                    ret = run_cli([command], env)
                    t.assertEqual(ret, ('', text, 1))

    def test_recorded_day(t) -> None:
        """A damaged day stops the history that reads it, and no other."""
        write(
            t.source,
            'a-list',
            '- [ ] A damaged task [ID:dam01a]',
            '- [ ] A sound task [ID:sou01a]',
        )
        run_cli(['task', 'dam01a', 'done'], t.env)
        run_cli(['task', 'sou01a', 'done'], t.env)
        path = Journal(t.source).path
        records = [loads(line) for line in path.read_text().splitlines()]

        cases = {
            'the `date` of a close': ('date', 'no date'),
            'a `date` that is no text': ('date', 20260805),
            'the `completed_on` of an old close': ('completed_on', 'no date'),
        }
        for name, (key, value) in cases.items():
            with t.subTest(name):
                records[0]['payload'].pop('date', None)
                records[0]['payload'][key] = value
                lines = [f'{dumps(record)}\n' for record in records]
                path.write_text(''.join(lines), encoding='utf-8')

                ret = run_cli(['task', 'dam01a', 'history'], t.env)
                _, *sound = run_cli(['task', 'sou01a', 'history'], t.env)

                text = (
                    f'{key} of the journal record 1 in .journal/log.jsonl must '
                    'be an ISO date\n'
                )
                t.assertEqual(ret, ('', text, 1))
                t.assertEqual(sound, ['', 0])
