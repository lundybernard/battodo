"""CLI tests for a journal that names a list as no list file can be named."""

from pathlib import Path
from typing import Any
from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.events import journal_events
from tests.sources import empty_dir, held, make_source

from .cli_runner import run_cli

A_LIST = '# A list\n\n## Open\n\n- [ ] A task [ID:ta01ab]\n'
BAD_NAMES = (
    '../outside',
    '/an-absolute-folder/a-list',
    'a-folder/a-list',
    '.hidden',
    ' ',
    # The file of this name is the completed log.
    'completed',
    # Some file systems ignore the case of a name.
    'Completed',
    'a-list\nwarning: a line of the name',
    'caf\udce9',
    'a' * 253,
)


class JournalListNameTests(TestCase):
    """CLI tests for the name of an imported list, before it forms a path."""

    def test_bad_name(t) -> None:
        for name in BAD_NAMES:
            root = empty_dir(t)
            source = a_source_with(root, name)
            env = {SOURCE_VAR: str(source)}
            before = held(root)
            warning = (
                f'warning: the journal holds a list named {name!r}, and no '
                'list file can have that name; btodo skips the list\n'
            )

            with t.subTest(f'{name!r}: a view skips the list, and warns'):
                out, err, code = run_cli(['view', '--all'], env)
                t.assertIn('A task', out)
                t.assertNotIn('A task of the bad list', out)
                t.assertEqual((err, code), (warning, 0))

            writes = (
                ['list', name, 'add', 'A new task'],
                ['task', 'ta01ab', 'update', '--list', name],
            )
            for args in writes:
                with t.subTest(f'{name!r}: {args[0]} is refused'):
                    ret = run_cli(args, env)

                    refusal = (
                        f'no list named {name!r} in {source}; '
                        'available: a-list\n'
                    )
                    t.assertEqual(ret, ('', warning + refusal, 1))
                    t.assertEqual(held(root), before)

    def test_no_good_name(t) -> None:
        """btodo does not read the files, also with no list to show."""
        source = make_source(empty_dir(t) / 'a-source')
        (source / 'a-list.md').write_text(A_LIST, encoding='utf-8')
        journal_events(source, an_import('.hidden', '# A', 'B', 'tb01ab'))
        env = {SOURCE_VAR: str(source)}
        warnings = (
            "warning: the journal holds a list named '.hidden', and no "
            'list file can have that name; btodo skips the list\n'
            'warning: a-list.md is not in the journal; '
            'btodo does not read it\n'
        )
        before = held(source)

        with t.subTest('a view finds no list'):
            ret = run_cli(['view', '--all'], env)

            refusal = (
                'no todo lists (no file with a "## Open" heading) '
                f'in: {source.resolve()}\n'
            )
            t.assertEqual(ret, ('', warnings + refusal, 1))

        with t.subTest('a write finds no list'):
            ret = run_cli(['list', 'a-list', 'add', 'A new task'], env)

            refusal = f"no list named 'a-list' in {source}; available: \n"
            t.assertEqual(ret, ('', warnings + refusal, 1))
            t.assertEqual(held(source), before)

    def test_file_outside(t) -> None:
        """A file outside the source stays, also with the text of the list."""
        root = empty_dir(t)
        outside = root / 'outside.md'
        source = a_source_with(root, str(outside.with_suffix('')))
        outside.write_text(
            '# A bad list\n\n## Open\n\n'
            '- [ ] A task of the bad list [ID:tb01ab]\n',
            encoding='utf-8',
        )
        before = held(root)

        args = ['task', 'tb01ab', 'update', '-p', '4']
        out, _, code = run_cli(args, {SOURCE_VAR: str(source)})

        t.assertEqual((out, code), ('', 1))
        t.assertEqual(held(root), before)


def a_source_with(root: Path, name: str) -> Path:
    """A source below `root` that imports `a-list`, and a list `name`."""
    source = make_source(root / 'a-source')
    (source / 'a-list.md').write_text(A_LIST, encoding='utf-8')
    journal_events(
        source,
        an_import('a-list', '# A list', 'A task', 'ta01ab'),
        an_import(name, '# A bad list', 'A task of the bad list', 'tb01ab'),
    )
    return source


def an_import(
    name: str, heading: str, title: str, task_id: str
) -> tuple[str, str, Any]:
    """The import of the list `name`, which holds one task."""
    task = {'title': title, 'done': False, 'fields': {'ID': task_id}}
    snapshot = {
        'name': name,
        'header': [heading, '', '## Open', ''],
        'children': [task],
        'footer': [''],
    }
    return 'ListImported', f'list/{name}', {'snapshot': snapshot}
