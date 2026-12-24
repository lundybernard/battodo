"""CLI tests for the empty inputs of a task command.

Each command reads the empty input as a value, not as an input left out.
Each test compares the whole output, the exit code, and what the command
leaves in the source.
"""

from datetime import UTC, datetime
from itertools import product
from json import dumps
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.journal import Journal
from tests.environment import CLOCK
from tests.integration.lists_test import source_dir, write
from tests.integration.mutate.samples import an_id_choice
from tests.integration.refusal_order_test import held

from .cli_runner import run_cli
from .reopen_line_cli_test import a_closed_source, cli_update
from .reopen_record_cli_test import cli_done


class EmptySelectorTests(TestCase):
    """CLI tests for each command that takes a selector, with an empty one.

    A selector that holds only white space is empty too.
    """

    maxDiff = None

    def test_each_command(t) -> None:
        """The refusal names no task, and no list and no journal changes."""
        sources = {
            'the only task is open': a_source_of_an_open_task,
            'the only task is closed': a_source_of_a_closed_task,
            'no task': a_source_of_no_task,
        }
        refusals = {
            '': "selector '' is empty: name a task by its [ID:] value, "
            'or by a part of its title\n',
            ' ': "selector ' ' is empty: name a task by its [ID:] value, "
            'or by a part of its title\n',
        }
        for (state, a_source), (selector, refusal) in product(
            sources.items(), refusals.items()
        ):
            for name, args in calls(selector).items():
                with t.subTest(name, state=state, selector=selector):
                    source = a_source(t)
                    before = held(source)

                    ret = run_cli(
                        args, {'BATTODO_VIEW_SOURCE_DIR': str(source)}
                    )

                    t.assertEqual(ret, ('', refusal, 1))
                    t.assertEqual(held(source), before)


def a_source_of_an_open_task(t: TestCase) -> Path:
    """A source whose lists and journal hold one task, an open one."""
    source = source_dir(t)
    write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
    run_cli(
        ['note', 'ta01ab', 'a note'], {'BATTODO_VIEW_SOURCE_DIR': str(source)}
    )
    return source


def a_source_of_a_closed_task(t: TestCase) -> Path:
    """A source whose journal holds one task, a closed one."""
    source = source_dir(t)
    write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
    cli_done(source, 'ta01ab', '--date', '2026-08-05')
    return source


def a_source_of_no_task(t: TestCase) -> Path:
    """A source of a list with no task, and no journal."""
    source = source_dir(t)
    write(source, 'a-list')
    return source


def calls(selector: str) -> dict[str, list[str]]:
    """The arguments of a call of each command, by the name of its case."""
    return {
        'show: refused': ['show', selector],
        'history: refused': ['history', selector],
        'add: refused': ['add', 'a-list', 'A step', '--parent', selector],
        'update: refused': ['update', selector, '-p', '2'],
        'update with no option: refused': ['update', selector],
        'done: refused': ['done', selector, '--date', '2026-08-05'],
        'done --scratch: refused': ['done', selector, '--scratch'],
        'note: refused': ['note', selector, 'a note'],
    }


class EmptyValueTests(TestCase):
    """CLI tests for an option of a task command with an empty value."""

    maxDiff = None

    def test_title_of_an_open_task(t) -> None:
        """An empty title takes the place of the title: both spaces stay."""
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')

        ret = cli_update(source, 'ta01ab', '--title', '')

        line = '- [ ]  [P:1] [ID:ta01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{line}\n',
        )
        t.assertEqual(last_delta(source), '{"title": ["A task", ""]}')

    def test_title_of_a_closed_task(t) -> None:
        """A closed task opens with an empty title: both spaces stay."""
        source = a_closed_source(t, 'A closed task', {'ID': 'cl01ab'})
        path = source / 'a-list.md'

        ret = cli_update(source, 'cl01ab', '--title', '')

        line = '- [ ]  [ID:cl01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            f'- [ ] A task that stays [P:1] [ID:ts01ab]\n{line}\n',
        )
        t.assertEqual(
            last_delta(source),
            '{"title": ["A closed task", ""], "done": [true, false]}',
        )

    def test_description_of_a_closed_task(t) -> None:
        """A closed task opens without the description of its record."""
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A task that stays [P:1] [ID:ts01ab]',
            '- [ ] A closed task [ID:cl01ab]',
            '      A line.',
        )
        cli_done(source, 'cl01ab', '--date', '2026-08-05')

        ret = cli_update(source, 'cl01ab', '--description', '')

        line = '- [ ] A closed task [ID:cl01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            f'- [ ] A task that stays [P:1] [ID:ts01ab]\n{line}\n',
        )
        t.assertEqual(
            last_delta(source),
            '{"description": ["A line.", null], "done": [true, false]}',
        )

    def test_attributes(t) -> None:
        """Empty attributes are refused as a segment that does not read."""
        cases = {
            'add: refused': ['add', 'a-list', 'A new task'],
            'update: refused': ['update', 'ta01ab', '-p', '2'],
            'done: refused': ['done', 'ta01ab', '--date', '2026-08-05'],
            'note: refused': ['note', 'ta01ab', 'a note'],
        }
        for name, args in cases.items():
            with t.subTest(name):
                source = source_dir(t)
                write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')
                before = held(source)

                ret = run_cli(
                    [*args, '--attrs', ''],
                    {'BATTODO_VIEW_SOURCE_DIR': str(source)},
                )

                refusal = "attribute must read key=value, not ''\n"
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(held(source), before)

    @patch(CLOCK, autospec=True)
    def test_tags_of_a_new_task(t, clock: MagicMock) -> None:
        """Empty tags are written as a field with no value."""
        clock.now.return_value = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)
        an_id_choice(t).side_effect = 'nt01ab'
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A task [P:1] [ID:ta01ab]')

        ret = run_cli(
            ['add', 'a-list', 'A new task', '--tags', ''],
            {'BATTODO_VIEW_SOURCE_DIR': str(source)},
        )

        line = '- [ ] A new task [TAGS:] [ADDED:2026-08-05] [ID:nt01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n- [ ] A task [P:1] [ID:ta01ab]\n{line}\n',
        )
        t.assertEqual(
            last_delta(source),
            '{"TAGS": [null, ""], "ADDED": [null, "2026-08-05"], '
            '"ID": [null, "nt01ab"]}',
        )


def last_delta(source: Path) -> str:
    """The delta of the last event of the journal of `source`.

    It is JSON text, because two equal dicts can differ in their order.
    """
    return dumps(Journal(source).events[-1]['payload']['delta'])
