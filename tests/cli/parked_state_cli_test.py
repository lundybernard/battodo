"""CLI tests for what parks a list, and for what does not."""

from unittest import TestCase

from tests.import_script import files, journal_texts, write_files
from tests.sources import file_texts, source_dir

from .failed_write_cli_test import run_on
from .journal_read_cli_test import an_imported_source, titles

MARKED = 'A battodo:parked task'
# The marker in each text that a task has.
A_MARKED_LIST = (
    '# A marked list\n'
    '\n'
    '## Open\n'
    '\n'
    f'- [ ] {MARKED} [P:2] [TAGS:battodo:parked] [ID:ta03ab]\n'
    '      See <!-- battodo:parked -->\n'
    '  - [ ] A battodo:parked subtask [ID:ta04ab]\n'
    '        See <!-- battodo:parked -->\n'
)
PARK = ['list', 'a-list', 'update', '--parked']
VIEW = ['view', '--all', '--format', 'json']


class MarkedTaskTests(TestCase):
    """CLI tests for a list with a task that holds the parked marker."""

    def test_view(t) -> None:
        unimported = source_dir(t)
        write_files(unimported, **{'a-marked-list': A_MARKED_LIST})
        imported = an_imported_source(t, **{'a-marked-list': A_MARKED_LIST})
        cases = {
            'list files with no import': (unimported, [MARKED]),
            'lists of the journal': (
                imported,
                ['A task', MARKED, 'Another task'],
            ),
        }
        for name, (source, expected) in cases.items():
            with t.subTest(name):
                out, err, code = run_on(source, *VIEW)
                t.assertEqual(titles(out), expected)
                t.assertEqual((err, code), ('', 0))

    def test_update(t) -> None:
        """The commands that give a task the marker leave its list shown."""
        source = an_imported_source(t)
        run_on(source, 'task', 'ta01ab', 'update', '--title', MARKED)
        before = files(source)
        steps = {
            'yes': ['Another task'],
            'no': [MARKED, 'Another task'],
        }

        with t.subTest('the list is in the view'):
            out, err, code = run_on(source, *VIEW)
            t.assertEqual(titles(out), [MARKED, 'Another task'])
            t.assertEqual((err, code), ('', 0))

        for value, expected in steps.items():
            with t.subTest(f'--parked {value}'):
                ret = run_on(source, *PARK, value)

                shown = titles(run_on(source, *VIEW)[0])
                t.assertEqual(ret, (f'updated {source}/a-list.md\n', '', 0))
                t.assertEqual(shown, expected)
                t.assertEqual(journal_texts(source), files(source))

        with t.subTest('each file has its first text again'):
            t.assertEqual(files(source), before)


class ParkedStateTests(TestCase):
    """CLI tests for the parked state that the journal holds."""

    def test_lost_file(t) -> None:
        """A list stays parked without its file."""
        source = an_imported_source(t)
        run_on(source, *PARK, 'yes')
        (source / 'a-list.md').unlink()

        out, _, code = run_on(source, *VIEW)

        t.assertEqual((titles(out), code), (['Another task'], 0))

    def test_longer_mark(t) -> None:
        """A comment with more text parks a list, and btodo keeps it."""
        mark = '<!-- battodo:parked: later -->'
        task = f'- [ ] {MARKED} [ID:ta03ab]\n'
        lists = {
            'above-the-tasks': f'{mark}\n## Open\n{task}',
            'after-the-tasks': (
                f'## Open\n{task.replace("3", "4")}\n## Done\n{mark}\n'
            ),
        }
        source = an_imported_source(t, **lists)
        before = file_texts(source)

        with t.subTest('no view shows the list'):
            out, _, code = run_on(source, *VIEW)
            t.assertEqual((titles(out), code), (['A task', 'Another task'], 0))

        for name in lists:
            with t.subTest(name):
                ret = run_on(source, 'list', name, 'update', '--parked', 'no')

                refusal = (
                    f"'{name}' stays parked: btodo takes out only "
                    f"'<!-- battodo:parked -->', and the line '{mark}' holds "
                    'the mark too\n'
                )
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(file_texts(source), before)
