"""Contract tests for the seam between the parser and the configuration.

A config option resolves through the real `Configuration`. A command
input passes beside it, so no environment variable and no config file
reaches it. The contract only exists when the real parser and the real
`get_config` meet, so both are real here. The config file is stood in
for, unless a test writes one.
"""

from datetime import datetime
from json import loads
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, patch

from batconf import TomlSource
from batconf.types import SourceInterfaceP

from battodo.cli.main import _command_inputs, argparser
from battodo.conf import get_config
from battodo.journal import Journal
from battodo.repeat import RepeatError
from battodo.view import TOP_N
from tests.environment import CLOCK, SOURCE_VAR, TZ, isolate_environ
from tests.sources import make_source, source_dir

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# A day other than the clock's, so a value that leaks in shows.
STRAY_DATE = '2020-01-01'
# No category window shuts this list: the display order does not name
# it.
A_LIST = (
    '# A list\n'
    '\n'
    '## Open\n'
    '\n'
    '- [ ] A task [P:3] [ID:ta01ab]\n'
    '- [ ] A task with no id [P:2]\n'
)
# A chore whose one open step repeats.
A_STEPPED_LIST = (
    '## Open\n'
    '- [ ] A chore [P:3] [ID:ch01ab]\n'
    '  - [ ] A repeating step [DUE:2026-08-01] [REPEAT:7d] [ID:rs01ab]\n'
    '  - [x] A closed step [LOE:1]\n'
)


class NullFileSource:
    """Stands in for the config file; the filesystem is out of scope."""

    def get(self, key: str, path: str | None = None) -> None:
        return None


class CliArgsResolutionTests(TestCase):
    """Parsed config options must resolve through the real Configuration.

    Cross-module by necessity: the contract under test is the seam
    between argparse dests and batconf's dotted config paths, which only
    exists when the real parser and the real get_config meet.
    """

    def setUp(t):
        # The environment source outranks the schema defaults: an
        # ambient BATTODO_* var would answer before them.
        t.enterContext(isolate_environ())

    def resolve(t, argv):
        args = argparser().parse_args(argv)
        return get_config(cli_args=args, config_file=NullFileSource())

    def test_cli_args(t):
        with t.subTest('a format reaches the command'):
            conf = t.resolve(['view', '--format', 'json'])
            t.assertEqual(conf.format, 'json')

        with (
            t.subTest('and the environment answers when no flag is given'),
            patch.dict(environ, {'BATTODO_FORMAT': 'json'}),
        ):
            conf = t.resolve(['view'])
            t.assertEqual(conf.format, 'json')

        with t.subTest('and the schema answers when no source does'):
            conf = t.resolve(['view'])
            t.assertEqual(conf.format, 'text')

        with t.subTest('the log level reaches the command'):
            conf = t.resolve(['--debug', 'view'])
            t.assertEqual(conf.loglevel, 'DEBUG')

        with t.subTest('and the schema answers when no flag is given'):
            conf = t.resolve(['view'])
            t.assertEqual(conf.loglevel, 'ERROR')

        with t.subTest('a count reaches the command as a string'):
            conf = t.resolve(['view', '--top', '2'])
            t.assertEqual(conf.view.top, '2')

        with t.subTest('and the schema answers when no source does'):
            conf = t.resolve(['view'])
            t.assertEqual(conf.view.top, str(TOP_N))


class CommandLibraryTests(TestCase):
    """Contract tests for the call that each command of battodo.cli makes.

    The `dest` of an input is the keyword of a `lib` function, and a type
    checker does not see a mismatch. Each stand-in has the signature of its
    function, so it refuses an unknown keyword.
    """

    def setUp(t):
        env = {'BATTODO_VIEW_TIME_ZONE': 'UTC', SOURCE_VAR: str(source_dir(t))}
        t.enterContext(isolate_environ(env))
        t.conf = get_config(config_file=NullFileSource())
        datetime = t.enterContext(patch(CLOCK, autospec=True))
        datetime.now.return_value = FROZEN

    def test_output(t):
        task = {'selector': 'a-selector'}
        record = {'attrs': 'k=v', 'note': 'a-note'}
        write = {'front_end': 'cli'}
        fields = {
            'title': 'a-title',
            'due': 'a-day',
            'repeat': '7d',
            'tags': 'a,b',
            'description': 'a-text',
        }
        field_options = (
            '--due a-day --repeat 7d --tags a,b --description a-text'
        )
        record_options = '--attrs k=v --note a-note'
        # Each command: its function, its text presenter, the inputs.
        cases: dict[str, tuple[str, str, dict[str, Any]]] = {
            f'list a-list add a-title -p 4 --loe 2 {field_options} '
            f'{record_options}': (
                'todo_list.add_item',
                'todo_list.TaskReceiptView',
                write
                | {'list_name': 'a-list', 'priority': '4', 'loe': '2'}
                | fields
                | record,
            ),
            f'task a-selector add a-title --loe 2 {field_options} '
            f'{record_options}': (
                'task.add_subtask',
                'task.TaskReceiptView',
                write | {'loe': '2'} | task | fields | record,
            ),
            f'task a-selector update --title a-title --list a-list -p 4 '
            f'--loe 2 --date a-day --with-subtasks {field_options} '
            f'{record_options}': (
                'task.update_item',
                'task.TaskReceiptView',
                write
                | {
                    'list_name': 'a-list',
                    'priority': '4',
                    'date': 'a-day',
                    'with_subtasks': True,
                }
                | {'loe': '2'}
                | task
                | fields
                | record,
            ),
            f'task a-selector done --date a-day --scratch {record_options}': (
                'task.complete_item',
                'task.CloseReceiptView',
                write | {'date': 'a-day', 'scratch': True} | task | record,
            ),
            'task a-selector note a-note --attrs k=v --date a-day': (
                'task.annotate_item',
                'task.TaskReceiptView',
                write
                | {'text': 'a-note', 'attrs': 'k=v', 'date': 'a-day'}
                | task,
            ),
            'backfill': (
                'program.backfill_items',
                'program.BackfillReceiptView',
                write,
            ),
            'task a-selector show': ('task.get_item', 'task.ItemView', task),
            'task a-selector history': (
                'task.get_history',
                'task.HistoryView',
                task,
            ),
            'view --all': (
                'program.get_view',
                'program.View',
                {'show_all': True},
            ),
            'completed month': (
                'program.get_completed',
                'program.DigestView',
                {'period': 'month'},
            ),
        }
        for line, (function, view, inputs) in cases.items():
            with (
                t.subTest(line),
                patch(f'battodo.cli.{function}', autospec=True) as called,
                patch(f'battodo.cli.{view}', autospec=True) as presenter,
            ):
                args = argparser().parse_args(line.split())

                ret = args.command.output(t.conf, _command_inputs(args))

                t.assertIs(ret, presenter.return_value.text)
                presenter.assert_called_once_with(called.return_value)
                called.assert_called_once_with(t.conf, FROZEN, **inputs)

        with (
            t.subTest('init takes the configuration alone'),
            patch('battodo.cli.program.init_source', autospec=True) as called,
            patch(
                'battodo.cli.program.SourceReceiptView', autospec=True
            ) as presenter,
        ):
            args = argparser().parse_args(['init'])

            ret = args.command.output(t.conf, _command_inputs(args))

            t.assertIs(ret, presenter.return_value.text)
            presenter.assert_called_once_with(called.return_value)
            called.assert_called_once_with(t.conf)

        with (
            t.subTest('skill takes no argument'),
            patch('battodo.cli.program.get_manual', autospec=True) as called,
        ):
            args = argparser().parse_args(['skill'])

            ret = args.command.output(t.conf, _command_inputs(args))

            t.assertIs(ret, called.return_value)
            called.assert_called_once_with()


class CommandInputTests(TestCase):
    """Contract tests for the command inputs of battodo.cli.

    A command input passes beside the configuration, so no environment
    variable and no config file reaches it. Each run reads and writes a
    real list in a temporary source directory.
    """

    maxDiff = None

    def setUp(t):
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        t.root = Path(tmp.name)
        t.source = make_source(t.root / 'todo')
        (t.source / 'a-list.md').write_text(A_LIST, encoding='utf-8')

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

    def run_command(
        t,
        argv: list[str],
        env: dict[str, str],
        config_file: SourceInterfaceP | None = None,
    ) -> str:
        """Run one command with `env` over an isolated environment.

        The configuration reads its sources lazily, so the command runs
        inside the patched environment. Returns the output as the CLI
        prints it.
        """
        args = argparser().parse_args(argv)
        with isolate_environ({SOURCE_VAR: str(t.source)} | env):
            conf = get_config(
                cli_args=args,
                config_file=config_file or NullFileSource(),
            )
            output = args.command.output(conf, _command_inputs(args))
        return f'{output}\n'

    @patch('battodo.lists.new_task_id', autospec=True)
    def test_add(t, new_task_id: MagicMock):
        new_task_id.side_effect = (f'nw{n:02}id' for n in range(1, 6))
        listed = t.source / 'a-list.md'

        with t.subTest('BATTODO_PRIORITY does not reach add'):
            ret = t.run_command(
                ['list', 'a-list', 'add', 'A new task'],
                {'BATTODO_PRIORITY': '4'},
            )

            t.assertEqual(
                ret,
                f'- [ ] A new task [ADDED:2026-08-05] [ID:nw01id]\n{listed}\n',
            )

        with t.subTest('BATTODO_LOE does not reach add'):
            ret = t.run_command(
                ['list', 'a-list', 'add', 'Another new task'],
                {'BATTODO_LOE': '8'},
            )

            t.assertEqual(
                ret,
                '- [ ] Another new task [ADDED:2026-08-05] [ID:nw02id]\n'
                f'{listed}\n',
            )

        with t.subTest('--repeat reaches a subtask'):
            ret = t.run_command(
                [
                    'task',
                    'ta01ab',
                    'add',
                    'A new step',
                    '--repeat',
                    '7d',
                ],
                {},
            )

            t.assertEqual(
                ret,
                f'  - [ ] A new step [REPEAT:7d] [ID:nw03id]\n{listed}\n',
            )

        with t.subTest('--attrs and --note reach the event'):
            t.run_command(
                [
                    'list',
                    'a-list',
                    'add',
                    'A task with an attribute',
                    '--attrs',
                    'a_number=4.50',
                ],
                {},
            )

            event = Journal(t.source).events[-1]
            t.assertEqual(event['payload']['attrs'], {'a_number': '4.50'})

        with t.subTest('and the event of a subtask'):
            t.run_command(
                [
                    'task',
                    'ta01ab',
                    'add',
                    'A noted subtask',
                    '--note',
                    'A note',
                ],
                {},
            )

            event = Journal(t.source).events[-1]
            t.assertEqual(event['payload']['attrs'], {'note': 'A note'})

    def test_view(t):
        with t.subTest('BATTODO_SHOW_ALL does not reach view'):
            ret = t.run_command(
                ['view', '--format', 'json'],
                {'BATTODO_SHOW_ALL': 'false', 'BATTODO_VIEW_TOP': '1'},
            )

            # One of the two open tasks shows. The other is abridged.
            t.assertEqual(loads(ret)['categories'][0]['hidden'], 1)

    def test_done(t):
        listed = t.source / 'a-list.md'

        with t.subTest('BATTODO_DATE does not reach done'):
            listed.write_text(A_LIST, encoding='utf-8')

            ret = t.run_command(
                ['task', 'ta01ab', 'done'],
                {'BATTODO_DATE': STRAY_DATE},
            )

            t.assertEqual(ret, '2026-08-05 | a-list | DONE | A task [P:3]\n')

        with t.subTest('a date in the config file does not reach done'):
            listed.write_text(A_LIST, encoding='utf-8')
            config_file = t.root / 'battodo.toml'
            config_file.write_text(
                f'[test.battodo]\ndate = "{STRAY_DATE}"\n',
                encoding='utf-8',
            )
            dated_config = TomlSource(str(config_file), config_env='test')

            ret = t.run_command(
                ['task', 'A task with no id', 'done'], {}, dated_config
            )

            t.assertEqual(
                ret, '2026-08-05 | a-list | DONE | A task with no id [P:2]\n'
            )

        with t.subTest('--date reschedules a repeating subtask from that day'):
            listed.write_text(A_STEPPED_LIST, encoding='utf-8')

            ret = t.run_command(
                ['task', 'rs01ab', 'done', '--date', '2026-08-03'], {}
            )

            t.assertEqual(
                ret,
                '2026-08-03 | a-list | DONE | A chore > A repeating step '
                '[DUE:2026-08-01] [REPEAT:7d]\n',
            )
            t.assertEqual(
                listed.read_text(encoding='utf-8'),
                A_STEPPED_LIST.replace('2026-08-01', '2026-08-10'),
            )

        with t.subTest('a task that a repeating subtask holds open'):
            listed.write_text(A_STEPPED_LIST, encoding='utf-8')

            with t.assertRaises(ValueError) as caught:
                t.run_command(['task', 'ch01ab', 'done'], {})

            t.assertEqual(
                str(caught.exception),
                "'A chore' has a repeating subtask, 'A repeating step' "
                '[ID:rs01ab]: remove its repeat first',
            )
            t.assertEqual(listed.read_text(encoding='utf-8'), A_STEPPED_LIST)

        with t.subTest('--scratch, --attrs and --note reach the event'):
            listed.write_text(A_LIST, encoding='utf-8')

            t.run_command(
                [
                    'task',
                    'ta01ab',
                    'done',
                    '--scratch',
                    '--attrs',
                    'a_key=0',
                    '--note',
                    'A note',
                ],
                {},
            )

            event = Journal(t.source).events[-1]
            t.assertEqual(
                (event['type'], event['payload']['attrs']),
                ('TaskScratched', {'a_key': '0', 'note': 'A note'}),
            )

    def test_note(t):
        with t.subTest('TEXT and --attrs reach the event'):
            t.run_command(
                ['task', 'ta01ab', 'note', 'A note', '--attrs', 'a_key=0'],
                {},
            )

            event = Journal(t.source).events[-1]
            t.assertEqual(
                event['payload']['attrs'],
                {'a_key': '0', 'note': 'A note'},
            )

        with t.subTest('BATTODO_ATTRS does not reach note'):
            t.run_command(
                ['task', 'ta01ab', 'note', 'A second note'],
                {'BATTODO_ATTRS': 'a_key=9'},
            )

            event = Journal(t.source).events[-1]
            t.assertEqual(event['payload']['attrs'], {'note': 'A second note'})

    def test_history(t):
        t.run_command(['task', 'ta01ab', 'note', 'A note'], {})

        with t.subTest('the selector and BATTODO_FORMAT reach history'):
            ret = t.run_command(
                ['task', 'ta01ab', 'history'],
                {'BATTODO_FORMAT': 'json'},
            )

            history = loads(ret)
            t.assertEqual(history['id'], 'ta01ab')
            t.assertEqual(history['title'], 'A task')
            t.assertEqual(history['entries'][0]['kind'], 'TaskAnnotated')

    def test_update(t):
        listed = t.source / 'a-list.md'
        repeating = A_LIST.replace('[ID:ta01ab]', '[ID:ta01ab] [REPEAT:7d]')
        described = A_LIST.replace(
            '[ID:ta01ab]\n', '[ID:ta01ab]\n      A description.\n'
        )
        cases = {
            'BATTODO_TITLE does not reach update': (
                A_LIST,
                ['task', 'ta01ab', 'update', '-p', '4'],
                {'BATTODO_TITLE': 'Renamed'},
                '- [ ] A task [P:4] [ID:ta01ab]',
            ),
            'BATTODO_DUE does not reach update': (
                A_LIST,
                ['task', 'ta01ab', 'update', '-p', '5'],
                {'BATTODO_DUE': STRAY_DATE},
                '- [ ] A task [P:5] [ID:ta01ab]',
            ),
            '--repeat sets a repeat on a task with none': (
                A_LIST,
                ['task', 'ta01ab', 'update', '--repeat', '7d'],
                {},
                '- [ ] A task [P:3] [ID:ta01ab] [REPEAT:7d]',
            ),
            '--repeat changes a repeat': (
                repeating,
                ['task', 'ta01ab', 'update', '--repeat', '14d'],
                {},
                '- [ ] A task [P:3] [ID:ta01ab] [REPEAT:14d]',
            ),
            '--repeat None clears it': (
                repeating,
                ['task', 'ta01ab', 'update', '--repeat', 'None'],
                {},
                '- [ ] A task [P:3] [ID:ta01ab]',
            ),
            '--repeat reaches a subtask': (
                A_STEPPED_LIST,
                ['task', 'rs01ab', 'update', '--repeat', '14d'],
                {},
                (
                    '  - [ ] A repeating step [DUE:2026-08-01] [REPEAT:14d] '
                    '[ID:rs01ab]'
                ),
            ),
        }
        for name, (text, argv, env, line) in cases.items():
            with t.subTest(name):
                listed.write_text(text, encoding='utf-8')
                ret = t.run_command(argv, env)
                t.assertEqual(ret, f'{line}\n{listed}\n')

        with t.subTest('an empty repeat is refused, and nothing written'):
            listed.write_text(A_LIST, encoding='utf-8')

            with t.assertRaises(RepeatError) as caught:
                t.run_command(['task', 'ta01ab', 'update', '--repeat', ''], {})

            t.assertEqual(
                str(caught.exception), "unrecognised REPEAT value: ''"
            )
            t.assertEqual(listed.read_text(encoding='utf-8'), A_LIST)

        with t.subTest('--description None clears the description'):
            listed.write_text(described, encoding='utf-8')

            t.run_command(
                ['task', 'ta01ab', 'update', '--description', 'None'], {}
            )

            ret = listed.read_text(encoding='utf-8')
            t.assertEqual(ret, A_LIST)
