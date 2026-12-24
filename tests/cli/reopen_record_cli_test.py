"""CLI tests for the reopen of a task that only its record holds.

Each test closes tasks with `done`, opens one with `update`, and compares
the whole text of the list.
"""

from json import loads
from pathlib import Path
from typing import Any
from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.integration.lists_test import write
from tests.integration.mutate.events import journal_events
from tests.integration.mutate.samples import an_id_choice
from tests.sources import source_dir

from .cli_runner import run_cli
from .reopen_line_cli_test import cli_update


class ReopenRecordTests(TestCase):
    """CLI tests for `update` on a task whose line left its list."""

    maxDiff = None

    def test_later_step(t) -> None:
        """A step that is not the first opens, and its parent with it."""
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A task that stays [P:1] [ID:ts01ab]',
            '- [ ] A chore [P:2] [ID:ch02cd]',
            '  - [ ] A first step [ID:fs03ef]',
            '  - [ ] A second step [ID:ss04gh]',
        )
        cli_done(source, 'fs03ef')
        cli_done(source, 'ss04gh')

        ret = cli_update(source, 'ss04gh')

        written = path.read_text(encoding='utf-8')
        line = '  - [ ] A second step [ID:ss04gh]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            written,
            '# a-list\n\n## Open\n\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n'
            '- [ ] A chore [P:2] [ID:ch02cd]\n'
            '  - [x] A first step [ID:fs03ef]\n'
            '  - [ ] A second step [ID:ss04gh]\n',
        )

    def test_empty_value(t) -> None:
        """A field with an empty value stays on the line."""
        source = source_dir(t)
        path = write(
            source,
            'a-list',
            '- [ ] A task that stays [P:1] [ID:ts01ab]',
            '- [ ] A chore [P:] [ID:ch02cd]',
        )
        cli_done(source, 'ch02cd')

        ret = cli_update(source, 'ch02cd')

        written = path.read_text(encoding='utf-8')
        line = '- [ ] A chore [P:] [ID:ch02cd]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            written,
            '# a-list\n\n## Open\n\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n'
            '- [ ] A chore [P:] [ID:ch02cd]\n',
        )

    def test_step_with_a_new_id(t) -> None:
        """A step whose close finishes its chore keeps the id of that close.

        The line has no id before the close. The step opens by its title,
        and one stream holds its close and its reopen.
        """
        an_id_choice(t).side_effect = 'st01abch02cd'
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A chore', '  - [ ] A step')
        cli_done(source, 'A step')

        ret = cli_update(source, 'A step')

        written = path.read_text(encoding='utf-8')
        history = cli_history(source, 'A step')
        line = '  - [ ] A step [ID:st01ab]'
        t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))
        t.assertEqual(
            written,
            f'# a-list\n\n## Open\n- [ ] A chore [ID:ch02cd]\n{line}\n',
        )
        t.assertEqual(history, ('st01ab', ['TaskUpdated', 'TaskCompleted']))

    def test_nested_steps_with_new_ids(t) -> None:
        """The close of an inner step gives an id to each task above it.

        Each step then opens by its title, and what stays closed keeps
        its id too.
        """
        cases = {
            'An inner step': ('in01ab', '[ ]'),
            'An outer step': ('ou02cd', '[x]'),
        }
        id_choice = an_id_choice(t)
        for title, (step_id, inner_box) in cases.items():
            with t.subTest(title):
                id_choice.reset_mock()
                id_choice.side_effect = 'in01abou02cdch03ef'
                source = source_dir(t)
                path = write(
                    source,
                    'a-list',
                    '- [ ] A chore',
                    '  - [ ] An outer step',
                    '    - [ ] An inner step',
                )
                cli_done(source, 'An inner step')

                _, err, code = cli_update(source, title)

                written = path.read_text(encoding='utf-8')
                history = cli_history(source, title)
                t.assertEqual((err, code), ('', 0))
                t.assertEqual(
                    written,
                    '# a-list\n\n## Open\n'
                    '- [ ] A chore [ID:ch03ef]\n'
                    '  - [ ] An outer step [ID:ou02cd]\n'
                    f'    - {inner_box} An inner step [ID:in01ab]\n',
                )
                t.assertEqual(
                    history, (step_id, ['TaskUpdated', 'TaskCompleted'])
                )

    def test_chore_with_its_new_step(t) -> None:
        """The chore brings a step back under the id of its close."""
        an_id_choice(t).side_effect = 'st01abch02cdse03ef'
        source = source_dir(t)
        path = write(source, 'a-list', '- [ ] A chore', '  - [ ] A step')
        cli_done(source, 'A step')

        _, err, code = cli_update(source, 'A chore', '--with-subtasks')

        written = path.read_text(encoding='utf-8')
        history = cli_history(source, 'A step')
        t.assertEqual((err, code), ('', 0))
        t.assertEqual(
            written,
            '# a-list\n\n## Open\n'
            '- [ ] A chore [ID:ch02cd]\n'
            '  - [ ] A step [ID:st01ab]\n',
        )
        t.assertEqual(history, ('st01ab', ['TaskUpdated', 'TaskCompleted']))

    def test_steps_with_one_title(t) -> None:
        """The new id goes to the step that closed, not to its twin."""
        id_choice = an_id_choice(t)

        with t.subTest('a twin that a person checked off takes no id'):
            id_choice.side_effect = 'st01abch02cd'
            source = source_dir(t)
            path = write(
                source,
                'a-list',
                '- [ ] A chore',
                '  - [x] A step',
                '  - [ ] A step',
            )
            cli_done(source, 'A step')

            _, err, code = cli_update(source, 'A step')

            written = path.read_text(encoding='utf-8')
            t.assertEqual((err, code), ('', 0))
            t.assertEqual(
                written,
                '# a-list\n\n## Open\n'
                '- [ ] A chore [ID:ch02cd]\n'
                '  - [x] A step\n'
                '  - [ ] A step [ID:st01ab]\n',
            )

        with t.subTest('two closed steps: the title is refused, an id opens'):
            id_choice.reset_mock()
            id_choice.side_effect = 'st01abch02cd'
            source = source_dir(t)
            path = write(
                source,
                'a-list',
                '- [ ] A chore',
                '  - [ ] A step [ID:tw00ab]',
                '  - [ ] A step',
            )
            cli_done(source, 'tw00ab', '--date', '2026-08-01')
            cli_done(source, 'A step', '--date', '2026-08-05')

            by_title = cli_update(source, 'A step')
            _, err, code = cli_update(source, 'st01ab')

            written = path.read_text(encoding='utf-8')
            refusal = (
                "'A step' matches 2 tasks in the journal:\n"
                'st01ab  2026-08-05  A step\n'
                'tw00ab  2026-08-01  A step\n'
            )
            t.assertEqual(by_title, ('', refusal, 1))
            t.assertEqual((err, code), ('', 0))
            t.assertEqual(
                written,
                '# a-list\n\n## Open\n'
                '- [ ] A chore [ID:ch02cd]\n'
                '  - [x] A step [ID:tw00ab]\n'
                '  - [ ] A step [ID:st01ab]\n',
            )

    def test_old_record(t) -> None:
        """An old close of a chore can hold a step without its id.

        The step is then refused by its title, and the chore brings it
        back under a second id.
        """
        an_id_choice(t).side_effect = 'se03ef'
        source = source_dir(t)
        path = write(source, 'a-list')
        step = {'title': 'A step', 'done': False, 'fields': {}}
        journal_events(
            source,
            a_close('st01ab', 'A chore > A step', step),
            a_close(
                'ch02cd',
                'A chore',
                {
                    'title': 'A chore',
                    'done': False,
                    'fields': {},
                    'children': [step],
                },
            ),
        )

        by_title = cli_update(source, 'A step')
        _, err, code = cli_update(source, 'A chore', '--with-subtasks')

        written = path.read_text(encoding='utf-8')
        refusal = (
            "'A step' is a subtask of 'A chore', and no list and no record "
            'of a closed task holds its line\n'
        )
        t.assertEqual(by_title, ('', refusal, 1))
        t.assertEqual((err, code), ('', 0))
        t.assertEqual(
            written,
            '# a-list\n\n## Open\n'
            '- [ ] A chore [ID:ch02cd]\n'
            '  - [ ] A step [ID:se03ef]\n\n\n',
        )


def cli_done(source: Path, selector: str, *args: str) -> tuple[str, str, Any]:
    """The stdout, the stderr and the exit code of the close of one task."""
    line = ['task', selector, 'done', *args]
    return run_cli(line, {SOURCE_VAR: str(source)})


def cli_history(source: Path, selector: str) -> tuple[str, list[str]]:
    """The id that the history prints, and the kind of each entry.

    A refusal stands in for the id, with no entry.
    """
    out, err, code = run_cli(
        ['task', selector, 'history', '--format', 'json'],
        {SOURCE_VAR: str(source)},
    )
    if code:
        return err, []
    history = loads(out)
    return history['id'], [entry['kind'] for entry in history['entries']]


def a_close(
    task_id: str, path: str, snapshot: dict[str, Any]
) -> tuple[str, str, Any]:
    """The completion of the task at `path`, a task of `a-list`."""
    payload = {
        'delta': {'done': [False, True]},
        'snapshot': {**snapshot, 'list': 'a-list'},
        'ancestry': path,
        'completed_on': '2026-08-05',
    }
    return 'TaskCompleted', f'task/{task_id}', payload
