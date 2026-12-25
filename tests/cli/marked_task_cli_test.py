"""CLI tests for a list with a task that holds the text of the parked marker."""

from unittest import TestCase

from tests.import_script import files, journal_texts, write_files
from tests.journals import a_record, an_import, write_journal
from tests.sources import file_texts, source_dir

from .failed_write_cli_test import run_on
from .journal_read_cli_test import A_LIST, an_imported_source, titles

MARKED = 'A battodo:parked task'
# The marker in each kind of line that a task has.
A_MARKED_LIST = (
    '# A marked list\n'
    '\n'
    '## Open\n'
    '\n'
    f'- [ ] {MARKED} [P:2] [TAGS:battodo:parked] [ID:ta03ab]\n'
    '      A battodo:parked line.\n'
    '  - [ ] A battodo:parked subtask [ID:ta04ab]\n'
    '        A battodo:parked line of the subtask.\n'
)
VIEW = ['view', '--all', '--format', 'json']


class MarkedTaskTests(TestCase):
    """CLI tests for `btodo view` of a list with a marked task."""

    def test_add(t) -> None:
        a_new_task = ['list', 'a-list', 'add', 'A new task']
        all_three = ['A task', 'A new task', 'Another task']
        cases = {
            'the title of a task': (
                ['list', 'a-list', 'add', MARKED],
                ['A task', MARKED, 'Another task'],
            ),
            'the title of a subtask': (
                ['task', 'ta01ab', 'add', MARKED],
                ['A task', 'Another task'],
            ),
            'a tag': ([*a_new_task, '--tags', 'battodo:parked'], all_three),
            'the description': (
                [*a_new_task, '--description', 'See <!-- battodo:parked -->'],
                all_three,
            ),
        }
        for name, (args, expected) in cases.items():
            with t.subTest(name):
                source = an_imported_source(t)
                added = run_on(source, *args)

                out, err, code = run_on(source, *VIEW)

                t.assertEqual(added[1:], ('', 0))
                t.assertEqual(titles(out), expected)
                t.assertEqual((err, code), ('', 0))

    def test_update(t) -> None:
        source = an_imported_source(t)
        updated = run_on(source, 'task', 'ta01ab', 'update', '--title', MARKED)

        out, err, code = run_on(source, *VIEW)

        t.assertEqual(updated[1:], ('', 0))
        t.assertEqual(titles(out), [MARKED, 'Another task'])
        t.assertEqual((err, code), ('', 0))

    def test_move(t) -> None:
        source = an_imported_source(t)
        run_on(source, 'task', 'ta02ab', 'update', '--title', MARKED)
        moved = run_on(source, 'task', 'ta02ab', 'update', '--list', 'a-list')

        out, err, code = run_on(source, *VIEW)

        t.assertEqual(moved[1:], ('', 0))
        t.assertEqual(titles(out), ['A task', MARKED])
        t.assertEqual((err, code), ('', 0))

    def test_import(t) -> None:
        expected = ['A task', 'Another task', MARKED]

        with t.subTest('list files that the journal does not hold'):
            source = source_dir(t)
            write_files(source, **{'a-marked-list': A_MARKED_LIST})

            out, err, code = run_on(source, *VIEW)

            t.assertEqual(titles(out), [MARKED])
            t.assertEqual((err, code), ('', 0))

        with t.subTest('the same lists after the import'):
            source = an_imported_source(t, **{'a-marked-list': A_MARKED_LIST})

            out, err, code = run_on(source, *VIEW)

            t.assertCountEqual(titles(out), expected)
            t.assertEqual((err, code), ('', 0))

    def test_stored_record(t) -> None:
        """A list comes back with no change of a record or of a file."""
        source = source_dir(t)
        task = {'title': MARKED, 'done': False, 'fields': {'ID': 'ta03ab'}}
        added = a_record('TaskAdded', 'ta03ab', snapshot=task | {'list': 'a'})
        write_journal(source, [an_import('a', A_LIST), added])
        write_files(source, a=f'{A_LIST[:-1]}\n- [ ] {MARKED} [ID:ta03ab]\n')
        before = file_texts(source)

        out, err, code = run_on(source, *VIEW)

        t.assertEqual(titles(out), ['A task', MARKED])
        t.assertEqual((err, code), ('', 0))
        t.assertEqual(file_texts(source), before)


class ParkMarkedListTests(TestCase):
    """CLI tests for `list <name> update --parked` with a marked task."""

    def test_round_trip(t) -> None:
        source = an_imported_source(t, **{'a-marked-list': A_MARKED_LIST})
        before = files(source)
        steps = {
            'yes': ['A task', 'Another task'],
            'no': ['A task', MARKED, 'Another task'],
        }
        for value, expected in steps.items():
            with t.subTest(f'--parked {value}'):
                args = ['list', 'a-marked-list', 'update', '--parked', value]

                ret = run_on(source, *args)

                path = f'{source}/a-marked-list.md'
                t.assertEqual(ret, (f'updated {path}\n', '', 0))
                shown = titles(run_on(source, *VIEW)[0])
                t.assertCountEqual(shown, expected)
                t.assertEqual(journal_texts(source), files(source))

        with t.subTest('each file has its first text again'):
            t.assertEqual(files(source), before)
