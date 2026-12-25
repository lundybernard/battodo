"""CLI tests for the commands that create a list and change its header."""

from unittest import TestCase

from battodo.journal import Journal
from tests.import_script import files, journal_texts, run_script
from tests.sources import empty_dir, file_texts, source_dir

from .failed_write_cli_test import run_on
from .journal_list_name_cli_test import BAD_NAMES
from .journal_read_cli_test import A_LIST, ANOTHER_LIST, an_imported_source
from .move_failure_cli_test import make_read_only

A_NEW_LIST = '# a-new-list\n\n## Open\n'
PARKED = A_LIST.replace('## Open', '<!-- battodo:parked -->\n\n## Open')
CREATE = ['list', 'a-new-list', 'create']
UPDATE = ['list', 'a-list', 'update']


class ListCreateTests(TestCase):
    """CLI tests for `btodo list <name> create`."""

    maxDiff = None

    def test_empty_source(t) -> None:
        source = source_dir(t)

        with t.subTest('the first list'):
            ret = run_on(source, *CREATE)

            t.assertEqual(ret, (f'created {source}/a-new-list.md\n', '', 0))
            t.assertEqual(files(source), {'a-new-list': A_NEW_LIST})
            t.assertEqual(journal_texts(source), files(source))

        with t.subTest('the list takes a task'):
            args = ['list', 'a-new-list', 'add', 'A task']

            _, err, code = run_on(source, *args)

            t.assertEqual((err, code), ('', 0))
            t.assertIn('## Open\n- [ ] A task', files(source)['a-new-list'])
            t.assertEqual(journal_texts(source), files(source))

    def test_imported_source(t) -> None:
        source = an_imported_source(t)

        ret = run_on(source, *CREATE, '--title', ' A new list ')

        t.assertEqual(ret, (f'created {source}/a-new-list.md\n', '', 0))
        t.assertEqual(
            files(source),
            {
                'a-list': A_LIST,
                'another-list': ANOTHER_LIST,
                'a-new-list': '# A new list\n\n## Open\n',
            },
        )
        t.assertEqual(journal_texts(source), files(source))

    def test_refusal(t) -> None:
        source = an_imported_source(t)
        # The journal holds the name, also without the list file.
        (source / 'another-list.md').unlink()
        (source / 'notes.md').write_text('# Notes\n', encoding='utf-8')
        (source / 'a-link.md').symlink_to('a-missing-file')
        before = file_texts(source)
        exists = 'exists: btodo does not overwrite it'
        cases = {
            'a-list': "the list 'a-list' exists already",
            'another-list': "the list 'another-list' exists already",
            'notes': f"'{source}/notes.md' {exists}",
            'a-link': f"'{source}/a-link.md' {exists}",
        }
        for name in BAD_NAMES:
            cases[name] = f'no list file can be named {name!r}'
        for name, refusal in cases.items():
            with t.subTest(repr(name)):
                out, err, code = run_on(source, 'list', name, 'create')

                t.assertEqual((out, code), ('', 1))
                # The lines above it warn about the two missing files.
                t.assertEqual(err.splitlines()[2:], [refusal])
                t.assertEqual(file_texts(source), before)

    def test_title_refusal(t) -> None:
        source = source_dir(t)
        before = file_texts(source)
        marker = "title must hold no parked marker 'battodo:parked', not"
        a_marked_name = ['list', 'a-battodo:parked-list', 'create']
        cases = {
            (*CREATE, '--title', 'A\nB'): (
                "title must hold no line break, not 'A\\nB'"
            ),
            (*CREATE, '--title', 'A battodo:parked title'): (
                f"{marker} 'A battodo:parked title'"
            ),
            (*a_marked_name,): f"{marker} 'a-battodo:parked-list'",
        }
        for args, refusal in cases.items():
            with t.subTest(' '.join(args)):
                ret = run_on(source, *args)
                t.assertEqual(ret, ('', f'{refusal}\n', 1))
                t.assertEqual(file_texts(source), before)

        with t.subTest('a name with the marker, and another title'):
            ret = run_on(source, *a_marked_name, '--title', 'A title')

            path = f'{source}/a-battodo:parked-list.md'
            t.assertEqual(ret, (f'created {path}\n', '', 0))

    def test_failed_file(t) -> None:
        """The journal keeps the first list where its file cannot be made."""
        source = source_dir(t)
        make_read_only(t, source)

        out, err, code = run_on(source, *CREATE)

        t.assertEqual((out, code), (f'created {source}/a-new-list.md\n', 0))
        t.assertRegex(
            err,
            r'^warning: .*Permission denied.*; the journal holds the change: '
            r'do not repeat the change\n$',
        )
        t.assertEqual(files(source), {})
        t.assertEqual(journal_texts(source), {'a-new-list': A_NEW_LIST})


class ListUpdateTests(TestCase):
    """CLI tests for `btodo list <name> update`."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = an_imported_source(t)

    def test_header(t) -> None:
        steps = {
            'a new title': (
                ['--title', 'A new title'],
                A_LIST.replace('A list', 'A new title'),
            ),
            'parked': (
                ['--parked', 'yes'],
                PARKED.replace('A list', 'A new title'),
            ),
            'not parked, and the old title': (
                ['--parked', 'no', '--title', 'A list'],
                A_LIST,
            ),
        }
        for name, (options, expected) in steps.items():
            with t.subTest(name):
                ret = run_on(t.source, *UPDATE, *options)

                t.assertEqual(ret, (f'updated {t.source}/a-list.md\n', '', 0))
                t.assertEqual(
                    files(t.source),
                    {'a-list': expected, 'another-list': ANOTHER_LIST},
                )
                t.assertEqual(journal_texts(t.source), files(t.source))

        with t.subTest('the import script still accepts the source'):
            _, err, code = run_script(str(t.source))
            t.assertEqual((err, code), ('', None))

    def test_view(t) -> None:
        before = run_on(t.source, 'view', '--all')

        with t.subTest('a parked list goes'):
            run_on(t.source, *UPDATE, '--parked', 'yes')

            out, err, code = run_on(t.source, 'view', '--all')

            t.assertIn('Another task', out)
            t.assertNotIn('A task', out)
            t.assertEqual((err, code), ('', 0))

        with t.subTest('a list that is not parked any more comes back'):
            run_on(t.source, *UPDATE, '--parked', 'no')

            ret = run_on(t.source, 'view', '--all')

            t.assertIn('A task', ret[0])
            t.assertEqual(ret, before)

    def test_record(t) -> None:
        run_on(t.source, *CREATE)

        run_on(t.source, 'list', 'a-new-list', 'update', '--title', 'A title')

        created, updated = Journal(t.source).events[-2:]
        t.assertEqual(
            (updated['type'], updated['stream_id'], updated['stream_seq']),
            ('ListUpdated', created['stream_id'], 2),
        )
        t.assertEqual(
            updated['payload'],
            {
                'snapshot': {'name': 'a-new-list'},
                'delta': {'title': ['a-new-list', 'A title']},
            },
        )

    def test_refusal(t) -> None:
        mark = '<!-- battodo:parked -->'
        before = file_texts(t.source)
        cases = {
            (*UPDATE,): 'nothing to update: name a title or a parked mark',
            (*UPDATE, '--title', 'A list', '--parked', 'no'): (
                'nothing to update: the list already holds each given value'
            ),
            (*UPDATE, '--title', f'A {mark}'): (
                "title must hold no parked marker 'battodo:parked', not "
                f"'A {mark}'"
            ),
            ('list', 'no-list', 'update', '--title', 'A title'): (
                f"no list named 'no-list' in {t.source}; "
                'available: a-list, another-list'
            ),
        }
        for args, refusal in cases.items():
            with t.subTest(' '.join(args)):
                ret = run_on(t.source, *args)
                t.assertEqual(ret, ('', f'{refusal}\n', 1))
                t.assertEqual(file_texts(t.source), before)

        with t.subTest('a parked value that is not yes or no'):
            out, err, code = run_on(t.source, *UPDATE, '--parked', 'true')

            t.assertEqual((out, code), ('', 2))
            t.assertIn(
                "argument --parked: unknown value 'true'; choose one of "
                'yes, no\n',
                err,
            )


class ListUnparkTests(TestCase):
    """CLI tests for `btodo list <name> update --parked no`."""

    maxDiff = None

    def test_round_trip(t) -> None:
        """A list that is parked and then not has its first text again."""
        lists = {
            'text-below-the-title': (
                '# A title\nA line\n\n## Open\n\n- [ ] A task [ID:ta03ab]\n'
            ),
            'heading-below-the-title': (
                '# A title\n## Open\n- [ ] A task [ID:ta04ab]\n'
            ),
            'blank-line-below-the-title': (
                '# A title\n\n## Open\n- [ ] A task [ID:ta05ab]\n'
            ),
            'no-title': '## Open\n\n- [ ] A task [ID:ta06ab]\n',
        }
        source = an_imported_source(t, **lists)
        for name, text in lists.items():
            with t.subTest(name):
                run_on(source, 'list', name, 'update', '--parked', 'yes')

                ret = run_on(source, 'list', name, 'update', '--parked', 'no')

                t.assertEqual(ret, (f'updated {source}/{name}.md\n', '', 0))
                t.assertEqual(files(source)[name], text)
                t.assertEqual(journal_texts(source), files(source))

            with t.subTest(f'{name}: the next write'):
                ret = run_on(source, 'list', name, 'add', 'Another task')
                t.assertEqual(ret[1:], ('', 0))

    def test_mark_by_hand(t) -> None:
        """A mark in a last line leaves no empty line."""
        mark = '<!-- battodo:parked -->\n'
        heading, task = '# A title\n\n## Open\n', '- [ ] A task [ID:ta03ab]\n'
        cases = {
            'above-the-first-task': (
                f'{heading}{mark}{task}',
                f'{heading}{task}',
            ),
            'in-the-last-line': (f'{heading}\n{mark}', heading),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                source = an_imported_source(t, **{name: text})

                ret = run_on(source, 'list', name, 'update', '--parked', 'no')

                t.assertEqual(ret, (f'updated {source}/{name}.md\n', '', 0))
                t.assertEqual(files(source)[name], expected)
                t.assertEqual(journal_texts(source), files(source))

    def test_refusal(t) -> None:
        """A marker that btodo did not write stays, below the tasks too."""
        mark = '<!--battodo:parked-->\n'
        task = '- [ ] A battodo:parked task'
        lists = {
            'above-the-tasks': f'{mark}## Open\n{task} [ID:ta03ab]\n',
            'below-done': f'## Open\n{task} [ID:ta04ab]\n\n## Done\n{mark}',
        }
        source = an_imported_source(t, **lists)
        before = file_texts(source)
        for name in lists:
            with t.subTest(name):
                ret = run_on(source, 'list', name, 'update', '--parked', 'no')

                refusal = (
                    f"'{name}' stays parked: btodo takes out only "
                    "'<!-- battodo:parked -->', and the line "
                    "'<!--battodo:parked-->' holds the mark too\n"
                )
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(file_texts(source), before)


class ListSourceTests(TestCase):
    """CLI tests for the two commands on a source with no import."""

    def test_unimported(t) -> None:
        source = source_dir(t)
        (source / 'a-list.md').write_text(A_LIST, encoding='utf-8')
        before = file_texts(source)
        refusal = (
            f'the lists in {source} are not in the journal yet: run '
            'scripts/import_lists.py from the btodo repository, then '
            'try again\n'
        )
        for args in (CREATE, [*UPDATE, '--parked', 'yes']):
            with t.subTest(' '.join(args)):
                ret = run_on(source, *args)
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(file_texts(source), before)

    def test_uninitialized(t) -> None:
        source = empty_dir(t)
        refusal = (
            f"'{source.resolve()}' is not a btodo source: run btodo init, or "
            'correct source_dir\n'
        )
        for args in (CREATE, [*UPDATE, '--parked', 'yes']):
            with t.subTest(' '.join(args)):
                ret = run_on(source, *args)
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(file_texts(source), {})
