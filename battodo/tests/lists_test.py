from errno import ELOOP, ENOENT
from os import strerror
from pathlib import Path
from unittest import TestCase
from unittest.mock import (
    MagicMock,
    Mock,
    PropertyMock,
    call,
    create_autospec,
    patch,
    sentinel,
)

from ..lists import (
    ListError,
    RefusalError,
    TodoDocument,
    TodoList,
    TodoSource,
    UninitializedError,
    _in_link_loop,
    category_order,
    full_view,
    item_count,
    read_list,
    source_path,
)

SRC = 'battodo.lists'


def file(name: str, is_link: bool, is_file: bool = True) -> Mock:
    """A stand-in path that is a symbolic link, or none."""
    path = Mock(spec=Path)
    path.name = name
    path.is_symlink.return_value = is_link
    path.is_file.return_value = is_file
    return path


def document(open_headings: list[int]) -> MagicMock:
    """A stand-in parsed file that holds `open_headings`."""
    doc = create_autospec(TodoDocument, instance=True)
    doc.open_headings = open_headings
    return doc


def a_list(name: str) -> Mock:
    """A stand-in list that carries `name`."""
    # `name` as a keyword would name the mock itself.
    todo = Mock(spec=['name'])
    todo.name = name
    return todo


class TodoSourceTests(TestCase):
    """Unit tests for battodo.lists.TodoSource."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)
        t.directory = Mock(spec=Path)
        t.directory.expanduser.return_value = t.path
        t.ts = TodoSource(t.directory)

    @patch.object(TodoSource, 'refuse_links', autospec=True)
    @patch.object(TodoSource, 'initialized', new_callable=PropertyMock)
    @patch(f'{SRC}.source_path', autospec=True)
    def test_from_config(
        t,
        source_path: MagicMock,
        initialized: PropertyMock,
        refuse_links: MagicMock,
    ) -> None:
        source_path.return_value = t.directory

        with t.subTest('an initialized directory'):
            initialized.return_value = True

            ret = TodoSource.from_config(sentinel.conf)

            t.assertIs(ret._directory, t.directory)
            source_path.assert_called_once_with(sentinel.conf)
            refuse_links.assert_called_once_with(ret)

        with t.subTest('a link: refused before the history file is sought'):
            refusal = ValueError('a link')
            initialized.reset_mock()
            refuse_links.side_effect = refusal

            with t.assertRaises(ValueError) as refused:
                TodoSource.from_config(sentinel.conf)

            t.assertIs(refused.exception, refusal)
            initialized.assert_not_called()
            refuse_links.side_effect = None

        with t.subTest('raises UninitializedError where it is not'):
            source_path.reset_mock()
            initialized.reset_mock()
            initialized.return_value = False
            t.path.resolve.return_value = Path('/a-directory')

            with t.assertRaises(UninitializedError) as caught:
                TodoSource.from_config(sentinel.conf)

            t.assertEqual(
                str(caught.exception),
                "'/a-directory' is not a btodo source: initialize it, or "
                'correct source_dir',
            )
            t.assertEqual(caught.exception.field, 'source_dir')

    @patch.object(TodoSource, 'links', new_callable=PropertyMock)
    def test_refuse_links(t, links: PropertyMock) -> None:
        with t.subTest('no link: no refusal'):
            links.return_value = iter([])
            t.ts.refuse_links()
            # A source can step back from a missing directory.
            t.path.resolve.assert_called_once_with()

        with t.subTest('the first link, at the path as it was given'):
            links.return_value = iter(['a-list.md', 'another-list.md'])
            t.path.__truediv__.side_effect = Path('/a-link').joinpath

            with t.assertRaises(RefusalError) as caught:
                t.ts.refuse_links()

            t.assertEqual(
                str(caught.exception),
                "'/a-link/a-list.md' is a symbolic link, and btodo follows "
                'no link inside a source: remove the link, or put a file of '
                'your own in its place',
            )
            t.assertIsNone(caught.exception.field)

    @patch.object(TodoSource, '_linked_lists', new_callable=PropertyMock)
    def test_links(t, linked_lists: PropertyMock) -> None:
        linked_lists.return_value = ['a-list.md']
        own = ['.journal', '.journal/log.jsonl', 'completed.md']
        paths = {name: file(name, True) for name in own}
        t.path.__truediv__.side_effect = paths.get

        with t.subTest('each path that is a link, the journal first'):
            ret = [*t.ts.links]
            t.assertEqual(ret, [*own, 'a-list.md'])

        with t.subTest('a path that is no link'):
            paths['.journal'].is_symlink.return_value = False
            paths['completed.md'].is_symlink.return_value = False

            ret = [*t.ts.links]

            t.assertEqual(ret, ['.journal/log.jsonl', 'a-list.md'])

        with t.subTest('no list is read before the journal is checked'):
            linked_lists.reset_mock()
            paths['.journal'].is_symlink.return_value = True

            first = next(t.ts.links)

            t.assertEqual(first, '.journal')
            linked_lists.assert_not_called()

    @patch.object(TodoSource, '_linked_file_lists', new_callable=PropertyMock)
    @patch.object(TodoSource, '_journal_lists', new_callable=PropertyMock)
    @patch.object(TodoSource, 'imported', new_callable=PropertyMock)
    @patch.object(TodoSource, '_linked_files', new_callable=PropertyMock)
    def test__linked_lists(
        t,
        linked_files: PropertyMock,
        imported: PropertyMock,
        journal_lists: PropertyMock,
        linked_file_lists: PropertyMock,
    ) -> None:
        linked, plain, linked_file = (
            Mock(spec=['path'], path=file(name, is_link))
            for name, is_link in (
                ('a-link.md', True),
                ('a-list.md', False),
                ('a-linked-file.md', True),
            )
        )
        journal_lists.return_value = [linked, plain]
        linked_file_lists.return_value = [linked_file]

        with t.subTest('no linked file: the journal is not read'):
            linked_files.return_value = []

            ret = t.ts._linked_lists

            t.assertEqual(ret, [])
            imported.assert_not_called()

        linked_files.return_value = [sentinel.a_linked_file]
        cases = {
            'an import: the linked file of each list': (True, ['a-link.md']),
            'no import: each linked list': (False, ['a-linked-file.md']),
        }
        for name, (is_imported, expected) in cases.items():
            with t.subTest(name):
                imported.return_value = is_imported
                ret = t.ts._linked_lists
                t.assertEqual(ret, expected)

    @patch.object(TodoSource, 'paths', new_callable=PropertyMock)
    def test__linked_files(t, paths: PropertyMock) -> None:
        link, plain = file('a-link.md', True), file('a-list.md', False)
        paths.return_value = [plain, link]

        ret = t.ts._linked_files

        t.assertEqual(ret, [link])

    @patch(f'{SRC}.read_list', autospec=True)
    @patch.object(TodoSource, '_linked_files', new_callable=PropertyMock)
    def test__linked_file_lists(
        t, linked_files: PropertyMock, read_list: MagicMock
    ) -> None:
        listed, prose = (
            Mock(spec=['document'], document=document(open_headings))
            for open_headings in ([0], [])
        )
        links = [sentinel.no_target, sentinel.prose, sentinel.a_list]
        linked_files.return_value = links
        read_list.side_effect = [None, prose, listed]

        ret = t.ts._linked_file_lists

        t.assertEqual(ret, [listed])
        t.assertEqual(read_list.mock_calls, [call(link) for link in links])

    def test_path(t) -> None:
        ret = t.ts.path
        t.assertIs(ret, t.path)

    def test_initialized(t) -> None:
        path = Mock(spec=Path)
        t.ts.journal = Mock(spec=['path'], path=path)

        ret = t.ts.initialized

        # The resolved path: a source can step back from a missing directory.
        t.assertIs(ret, path.resolve.return_value.exists.return_value)

    def test_initialize(t) -> None:
        path = MagicMock(spec=Path)
        t.ts.journal = Mock(spec=['path'], path=path)

        t.ts.initialize()

        # The touch refuses a link too, also one with no target.
        t.assertEqual(
            path.mock_calls,
            [
                call.parent.mkdir(parents=True, exist_ok=True),
                call.touch(exist_ok=False),
            ],
        )

    @patch.object(TodoSource, 'initialized', new_callable=PropertyMock)
    def test_unused(t, initialized: PropertyMock) -> None:
        cases = {
            'an empty history': (True, '', True),
            'a history that holds text': (True, 'an event', False),
            'no history file': (False, '', False),
        }
        for name, (marked, text, expected) in cases.items():
            with t.subTest(name):
                initialized.reset_mock()
                initialized.return_value = marked
                t.ts.journal = Mock(spec=['text'], text=text)

                ret = t.ts.unused

                t.assertEqual(ret, expected)

    @patch.object(TodoSource, 'file_lists', new_callable=PropertyMock)
    @patch.object(TodoSource, '_journal_lists', new_callable=PropertyMock)
    @patch.object(TodoSource, 'imported', new_callable=PropertyMock)
    def test_lists(
        t,
        imported: PropertyMock,
        journal_lists: PropertyMock,
        file_lists: PropertyMock,
    ) -> None:
        imported.return_value = True
        journal_lists.return_value = [sentinel.journal_list]
        file_lists.return_value = [sentinel.file_list]

        with t.subTest('each list that the journal holds'):
            ret = t.ts.lists
            t.assertEqual(ret, [sentinel.journal_list])

        with t.subTest('a second read answers from the same snapshot'):
            again = t.ts.lists
            t.assertIs(again, ret)
            journal_lists.assert_called_once_with()

        with t.subTest('none, where no name can name a file'):
            del t.ts.lists
            journal_lists.return_value = []

            ret = t.ts.lists

            t.assertEqual(ret, [])

        with t.subTest('each list file, where the journal holds no import'):
            del t.ts.lists
            imported.return_value = False

            ret = t.ts.lists

            t.assertEqual(ret, [sentinel.file_list])

    @patch.object(TodoSource, '_journal_list', autospec=True)
    @patch.object(TodoSource, 'states', new_callable=PropertyMock)
    def test__journal_lists(
        t, states: PropertyMock, journal_list: MagicMock
    ) -> None:
        plain, dashed = (
            Mock(spec=['path'], path=Path('/a-source', file))
            for file in ('a.md', 'a-b.md')
        )
        states.return_value = {
            'a': sentinel.a_state,
            'a-b': sentinel.another_state,
        }
        journal_list.side_effect = [plain, dashed]

        ret = t.ts._journal_lists

        # By path, `a-b.md` leads. By name, `a` would.
        t.assertEqual(ret, [dashed, plain])
        t.assertEqual(
            journal_list.mock_calls,
            [
                call(t.ts, sentinel.a_state),
                call(t.ts, sentinel.another_state),
            ],
        )

    @patch(f'{SRC}.TodoList', autospec=True)
    @patch(f'{SRC}.ListText', autospec=True)
    @patch.object(TodoSource, 'path', Path('/a-source'))
    def test__journal_list(
        t, list_text: MagicMock, todo_list: MagicMock
    ) -> None:
        state = Mock(spec=['name', 'parked'], parked=sentinel.parked)
        state.name = 'a-list'

        ret = t.ts._journal_list(state)

        t.assertIs(ret, todo_list.return_value)
        todo_list.assert_called_once_with(
            Path('/a-source/a-list.md'),
            list_text.return_value.text,
            sentinel.parked,
        )
        list_text.assert_called_once_with(state)

    @patch(f'{SRC}.Projection', autospec=True)
    @patch.object(TodoSource, 'imported', new_callable=PropertyMock)
    def test__replayed(
        t, imported: PropertyMock, projection: MagicMock
    ) -> None:
        t.ts.journal = Mock(spec=['events'], events=sentinel.events)
        projection.return_value = Mock(
            spec=['lists'], lists={'a-list': sentinel.a_state}
        )

        with t.subTest('none without an import'):
            imported.return_value = False
            ret = t.ts._replayed
            t.assertEqual(ret, {})

        with t.subTest('the lists of the one replay, for each read'):
            del t.ts._replayed
            imported.return_value = True

            ret = t.ts._replayed
            again = t.ts._replayed

            t.assertEqual(ret, {'a-list': sentinel.a_state})
            t.assertIs(again, ret)
            # Once: a journal without an import is not replayed.
            projection.assert_called_once_with(sentinel.events)

    def test_states(t) -> None:
        listed = {
            'a-list': sentinel.a_state,
            'a list.old': sentinel.an_old,
            # With `.md`, 255 bytes: the longest name of a file.
            '\u00e9' * 126: sentinel.a_long,
        }
        cases = {
            'the name of the log in another case': ['Completed'],
            'a name that is too long for a file': ['\u00e9' * 126 + 'e'],
            'a name that UTF-8 cannot hold': ['caf\udce9'],
            'a name that leaves the source': ['../outside', '/a-root', '..'],
            'a name that starts with a dot': ['.hidden'],
            'a blank name': [' ', ''],
            'the name of the completed log': ['completed'],
            'a name with a control character': ['a\nlist', 'a\x7flist'],
        }
        for name, skipped in cases.items():
            with t.subTest(f'{name}: skipped'):
                t.ts._replayed = listed | dict.fromkeys(skipped, sentinel.bad)
                ret = t.ts.states
                t.assertEqual(ret, listed)

    def test_skipped_names(t) -> None:
        t.ts._replayed = dict.fromkeys(
            ['a-list', '.hidden', '../outside'], sentinel.a_state
        )
        ret = t.ts.skipped_names
        t.assertEqual(ret, ['../outside', '.hidden'])

    def test_imported(t) -> None:
        cases: dict[str, tuple[list[dict[str, str]], bool]] = {
            'an empty journal': ([], False),
            'the event of a task': ([{'type': 'TaskAdded'}], False),
            'a record with no type': ([{'stream_id': 'task/ta01ab'}], False),
            'an import after another event': (
                [{'type': 'TaskAdded'}, {'type': 'ListImported'}],
                True,
            ),
        }
        for name, (events, expected) in cases.items():
            with t.subTest(name):
                t.ts.journal = Mock(
                    spec=['events', 'unreadable'], events=events, unreadable=''
                )
                ret = t.ts.imported
                t.assertIs(ret, expected)

        an_import = '{"seq": 1, "type": "ListImported", "payl'
        lines = {
            'an unreadable import': (an_import, '1', True),
            'another unreadable line': ('{"type": "TaskAdded"', '1', False),
            'no unreadable line': (an_import, '', False),
        }
        for name, (text, unreadable, expected) in lines.items():
            with t.subTest(name):
                t.ts.journal = Mock(
                    spec=['events', 'unreadable', 'text'],
                    events=[],
                    unreadable=unreadable,
                    text=text,
                )
                ret = t.ts.imported
                t.assertIs(ret, expected)

    @patch.object(TodoSource, 'imported', new_callable=PropertyMock)
    @patch.object(TodoSource, 'path', new_callable=PropertyMock)
    def test_refuse_unimported(
        t, path: PropertyMock, imported: PropertyMock
    ) -> None:
        path.return_value = Path('/a-source')
        cases = {
            'an import, with a list file': (True, [sentinel.a_list]),
            'neither an import nor a list file': (False, []),
        }
        for name, (is_imported, file_lists) in cases.items():
            with t.subTest(f'{name}: no refusal'):
                imported.return_value = is_imported
                t.ts.file_lists = file_lists
                t.ts.refuse_unimported()

        with t.subTest('a list file, and no import'):
            t.ts.file_lists = [sentinel.a_list]

            with t.assertRaises(RefusalError) as caught:
                t.ts.refuse_unimported()

            t.assertEqual(
                str(caught.exception),
                'the lists in /a-source are not in the journal yet: run '
                'scripts/import_lists.py from the btodo repository, then '
                'try again',
            )
            t.assertIsNone(caught.exception.field)

    @patch.object(TodoSource, '_files', new_callable=PropertyMock)
    def test_file_lists(t, files: PropertyMock) -> None:
        listed, prose, another = (
            Mock(spec=['document'], document=document(open_headings))
            for open_headings in ([2], [], [0])
        )
        files.return_value = [listed, prose, another]

        with t.subTest('each file with an open heading, in file order'):
            ret = t.ts.file_lists
            t.assertEqual(ret, [listed, another])

        with t.subTest('a second read answers from the same snapshot'):
            again = t.ts.file_lists
            t.assertIs(again, ret)
            files.assert_called_once_with()

    @patch.object(TodoSource, 'paths', new_callable=PropertyMock)
    def test_unlinked_paths(t, paths: PropertyMock) -> None:
        link, plain = file('a-link.md', True), file('a-list.md', False)
        pipe = file('a-pipe.md', False, is_file=False)
        pipe.is_dir.return_value = False
        folder = file('a-folder.md', False, is_file=False)
        folder.is_dir.return_value = True
        paths.return_value = [link, plain, pipe, folder]

        ret = t.ts.unlinked_paths

        # The read of the folder fails, and the error names it.
        t.assertEqual(ret, [plain, folder])

    @patch(f'{SRC}.read_utf8', autospec=True)
    @patch(f'{SRC}.TodoList', autospec=True)
    @patch.object(TodoSource, 'unlinked_paths', new_callable=PropertyMock)
    def test__files(
        t, paths: PropertyMock, todo_list: MagicMock, read_utf8: MagicMock
    ) -> None:
        paths.return_value = [sentinel.a_path, sentinel.another_path]
        read_utf8.side_effect = ['a-list text', 'another-list text']
        todo_list.side_effect = [sentinel.a_list, sentinel.another_list]

        ret = t.ts._files

        t.assertEqual(ret, [sentinel.a_list, sentinel.another_list])
        t.assertEqual(
            todo_list.mock_calls,
            [
                call(sentinel.a_path, 'a-list text'),
                call(sentinel.another_path, 'another-list text'),
            ],
        )
        t.assertEqual(
            read_utf8.mock_calls,
            [call(sentinel.a_path), call(sentinel.another_path)],
        )

    def test_paths(t) -> None:
        dashed, plain = Path('/a-source/a-b.md'), Path('/a-source/a.md')
        t.path.glob.return_value = [plain, dashed]

        with t.subTest('each markdown file, sorted by its path'):
            t.path.is_dir.return_value = True

            ret = t.ts.paths

            # By path, `a-b.md` leads. By name, `a` would.
            t.assertEqual(ret, [dashed, plain])
            t.path.glob.assert_called_once_with('*.md')

        listed = {
            'a space and a dot inside the name': 'a list.old.md',
            'white space before the name': ' a.md',
            'white space before a dot': ' .a.md',
        }
        for name, file in listed.items():
            with t.subTest(f'{name}: listed'):
                t.path.reset_mock()
                path = Path('/a-source', file)
                t.path.glob.return_value = [path]

                ret = t.ts.paths

                t.assertEqual(ret, [path])

        skipped = {
            'a name that starts with a dot': '.hidden.md',
            'a name of ASCII white space alone': ' \t.md',
            # U+00A0, the no-break space.
            'a name of other white space alone': '\xa0.md',
            'the completed log': 'completed.md',
        }
        for name, file in skipped.items():
            with t.subTest(f'{name}: skipped'):
                t.path.reset_mock()
                t.path.glob.return_value = [plain, Path('/a-source', file)]

                ret = t.ts.paths

                t.assertEqual(ret, [plain])

        with t.subTest('none, where the directory is missing'):
            t.path.reset_mock()
            t.path.is_dir.return_value = False

            ret = t.ts.paths

            t.assertEqual(ret, [])

    @patch(f'{SRC}.Journal', autospec=True)
    def test_journal(t, journal: MagicMock) -> None:
        # Two reads: one journal answers every reader.
        ret = t.ts.journal
        t.assertIs(ret, journal.return_value)

        again = t.ts.journal
        t.assertIs(again, ret)
        # Unexpanded, so an unknown home directory is no refusal here.
        journal.assert_called_once_with(t.directory)

    @patch.object(TodoSource, '_names', new_callable=PropertyMock)
    @patch.object(TodoSource, 'path', new_callable=PropertyMock)
    def test_named(t, path: PropertyMock, names: PropertyMock) -> None:
        path.return_value = Path('/a-source')
        names.return_value = 'a-list, another-list'
        longer, listed = a_list('a-list-of-more'), a_list('a-list')
        t.ts.lists = [longer, listed]

        with t.subTest('the list that carries the whole name'):
            ret = t.ts.named('a-list')
            t.assertIs(ret, listed)

        with t.subTest('no list does: refused, each name listed'):
            with t.assertRaises(ListError) as caught:
                t.ts.named('a-typo')

            t.assertEqual(
                str(caught.exception),
                "no list named 'a-typo' in /a-source; "
                'available: a-list, another-list',
            )
            t.assertEqual(caught.exception.field, 'list_name')

    def test__names(t) -> None:
        t.ts.lists = [a_list('a-list'), a_list('another-list')]
        ret = t.ts._names
        t.assertEqual(ret, 'a-list, another-list')

    @patch(f'{SRC}.new_task_id', autospec=True)
    @patch.object(TodoSource, '_taken_ids', new_callable=PropertyMock)
    def test_draw_task_id(
        t, taken_ids: PropertyMock, new_task_id: MagicMock
    ) -> None:
        taken_ids.return_value = {'ta01ab', 'ta02ab'}

        with t.subTest('a free id is kept for the draws that follow'):
            new_task_id.side_effect = ['fr01ab']

            ret = t.ts.draw_task_id()

            t.assertEqual(ret, 'fr01ab')
            t.assertEqual(t.ts._drawn_ids, {'fr01ab'})

        with t.subTest('a taken id is drawn again, until one is free'):
            new_task_id.reset_mock()
            new_task_id.side_effect = ['ta01ab', 'ta02ab', 'fr02ab']

            ret = t.ts.draw_task_id()

            t.assertEqual(ret, 'fr02ab')

    def test__taken_ids(t) -> None:
        t.ts._drawn_ids = {'dr01ab'}
        t.ts.journal = Mock(spec=['task_ids'], task_ids={'jo01ab', 'li01ab'})
        t.ts.lists = [
            Mock(
                spec=['document'],
                document=Mock(spec=['task_ids'], task_ids=task_ids),
            )
            for task_ids in ({'li01ab'}, {'li02ab', 'li03ab'})
        ]

        ret = t.ts._taken_ids

        # Drawn before, in the journal, and in each list.
        t.assertEqual(ret, {'dr01ab', 'jo01ab', 'li01ab', 'li02ab', 'li03ab'})


class SourcePathTests(TestCase):
    """Unit tests for battodo.lists.source_path."""

    def setUp(t) -> None:
        t.conf = Mock(spec=['source_dir', 'view'], source_dir='~/a-source-dir')

    @patch(f'{SRC}._in_link_loop', autospec=True)
    @patch(f'{SRC}.Path', autospec=True)
    def test_configured_path(
        t, path: MagicMock, in_link_loop: MagicMock
    ) -> None:
        t.conf.view = Mock(spec=[])
        in_link_loop.return_value = False

        ret = source_path(t.conf)

        t.assertIs(ret, path.return_value.expanduser.return_value)
        path.assert_called_once_with('~/a-source-dir')
        in_link_loop.assert_called_once_with(ret)

    def test_null_character(t) -> None:
        t.conf.view = Mock(spec=[])
        t.conf.source_dir = '/a-source\0dir'

        with t.assertRaises(RefusalError) as caught:
            source_path(t.conf)

        t.assertEqual(
            str(caught.exception),
            "source_dir must hold no null character, not '/a-source\\x00dir'",
        )
        t.assertEqual(caught.exception.field, 'source_dir')

    @patch(f'{SRC}._in_link_loop', autospec=True)
    def test_link_loop(t, in_link_loop: MagicMock) -> None:
        t.conf.view = Mock(spec=[])
        in_link_loop.return_value = True
        # A line feed shows as its escape, so the message is one line.
        cases = {
            '/a-source-dir': "'/a-source-dir'",
            '/a-source\ndir': "'/a-source\\ndir'",
        }

        for source_dir, shown in cases.items():
            with t.subTest(source_dir=source_dir):
                t.conf.source_dir = source_dir

                with t.assertRaises(RefusalError) as caught:
                    source_path(t.conf)

                t.assertEqual(
                    str(caught.exception),
                    f'source_dir leads into a loop of symbolic links: {shown}',
                )
                t.assertEqual(caught.exception.field, 'source_dir')

    @patch(f'{SRC}.Path', autospec=True)
    def test_unknown_home(t, path: MagicMock) -> None:
        t.conf.view = Mock(spec=[])
        path.return_value.expanduser.side_effect = RuntimeError('no home')

        with t.assertRaises(RefusalError) as caught:
            source_path(t.conf)

        t.assertEqual(str(caught.exception), 'no home')
        t.assertEqual(caught.exception.field, 'source_dir')

    def test_old_name(t) -> None:
        t.conf.view = Mock(spec=['source_dir'], source_dir='~/a-source-dir')

        with t.assertRaises(RefusalError) as caught:
            source_path(t.conf)

        t.assertEqual(
            str(caught.exception),
            'view.source_dir is now source_dir, and BATTODO_VIEW_SOURCE_DIR '
            'is now BATTODO_SOURCE_DIR: rename it',
        )
        t.assertEqual(caught.exception.field, 'view.source_dir')


@patch(f'{SRC}.stat', autospec=True)
@patch(f'{SRC}.realpath', autospec=True)
class InLinkLoopTests(TestCase):
    """Unit tests for battodo.lists._in_link_loop."""

    def test_loop(t, realpath: MagicMock, stat: MagicMock) -> None:
        stat.side_effect = OSError(ELOOP, strerror(ELOOP))

        ret = _in_link_loop(Path('/a-source-dir'))

        t.assertIs(ret, True)
        realpath.assert_called_once_with(Path('/a-source-dir'))
        stat.assert_called_once_with(realpath.return_value)

    def test_no_loop(t, realpath: MagicMock, stat: MagicMock) -> None:
        with t.subTest('a path that stands'):
            ret = _in_link_loop(Path('/a-source-dir'))
            t.assertIs(ret, False)

        with t.subTest('a path that is missing'):
            realpath.reset_mock()
            stat.reset_mock()
            stat.side_effect = FileNotFoundError(ENOENT, strerror(ENOENT))

            ret = _in_link_loop(Path('/a-source-dir'))

            t.assertIs(ret, False)


class ReadListTests(TestCase):
    """Unit tests for battodo.lists.read_list."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)

    @patch(f'{SRC}.TodoList', autospec=True)
    def test_list(t, todo_list: MagicMock) -> None:
        ret = read_list(t.path)

        t.assertIs(ret, todo_list.return_value)
        text = t.path.read_text.return_value
        todo_list.assert_called_once_with(t.path, text)
        t.path.read_text.assert_called_once_with(encoding='utf-8')

    def test_no_text(t) -> None:
        errors = {
            'a file that does not open': PermissionError(),
            'a file that is not UTF-8': UnicodeDecodeError(
                'utf-8', b'\xff', 0, 1, 'invalid start byte'
            ),
        }
        for name, error in errors.items():
            with t.subTest(name):
                t.path.read_text.side_effect = error
                ret = read_list(t.path)
                t.assertIsNone(ret)

    def test_no_file(t) -> None:
        with t.subTest('a pipe or a device: not read'):
            t.path.is_file.return_value = False

            ret = read_list(t.path)

            t.assertIsNone(ret)
            t.path.read_text.assert_not_called()

        with t.subTest('a path whose kind btodo cannot read'):
            t.path.is_file.side_effect = PermissionError
            unknown = read_list(t.path)
            t.assertIsNone(unknown)


class TodoListTests(TestCase):
    """Unit tests for battodo.lists.TodoList."""

    def setUp(t) -> None:
        t.tl = TodoList(
            Path('/a-source/a-list.md'),
            'a-list text',
            # Default: parked=None,
        )

    def test___init__(t) -> None:
        with t.subTest('default parameters'):
            ret = t.tl._raw_parked
            t.assertIsNone(ret)

        with t.subTest('the parked state that the journal holds'):
            todo = TodoList(t.tl.path, 'a-list text', parked=True)
            t.assertIs(todo._raw_parked, True)

    def test_name(t) -> None:
        ret = t.tl.name
        t.assertEqual(ret, 'a-list')

    @patch(f'{SRC}.TodoDocument', autospec=True)
    def test_document(t, todo_document: MagicMock) -> None:
        # Two reads: the file is parsed once.
        ret = t.tl.document
        t.assertIs(ret, todo_document.return_value)

        again = t.tl.document
        t.assertIs(again, ret)
        todo_document.assert_called_once_with('a-list text')

    @patch(f'{SRC}.ListHeader', autospec=True)
    def test_parked(t, list_header: MagicMock) -> None:
        t.tl.document = Mock(
            spec=['loose_lines'], loose_lines=sentinel.loose_lines
        )
        for marked, parked in ((['a mark'], True), ([], False)):
            with t.subTest('a list from its file', marked=marked):
                list_header.reset_mock()
                list_header.return_value.marked_lines = marked

                ret = t.tl.parked

                t.assertIs(ret, parked)
                list_header.assert_called_once_with(sentinel.loose_lines)

        for marked, parked in ((['a mark'], False), ([], True)):
            with t.subTest('a list from the journal', parked=parked):
                list_header.reset_mock()
                list_header.return_value.marked_lines = marked
                t.tl._raw_parked = parked

                ret = t.tl.parked

                t.assertIs(ret, parked)

    @patch(f'{SRC}.category_order', autospec=True)
    @patch.object(TodoList, 'name', new_callable=PropertyMock)
    def test_order(t, name: PropertyMock, category_order: MagicMock) -> None:
        ret = t.tl.order
        category_order.assert_called_once_with(name.return_value)
        t.assertIs(ret, category_order.return_value)


class CategoryOrderTests(TestCase):
    """Unit tests for battodo.lists.category_order."""

    def test_named(t) -> None:
        ret = sorted(['career', 'work', 'chores'], key=category_order)
        # The named categories lead, in their own order.
        t.assertEqual(ret, ['work', 'chores', 'career'])

    def test_ad_hoc(t) -> None:
        ret = sorted(['van', 'career', 'ad-hoc-list'], key=category_order)
        # An ad-hoc name follows the named ones, alphabetically.
        t.assertEqual(ret, ['career', 'ad-hoc-list', 'van'])


class ItemCountTests(TestCase):
    """Unit tests for battodo.lists.item_count."""

    def test_number(t) -> None:
        # One is the least count, and `int` reads at most 4300 digits.
        cases = {'1': 1, '2': 2, '9' * 4300: 10**4300 - 1}

        for value, expected in cases.items():
            with t.subTest(f'{value!r} is a count'):
                ret = item_count(value)
                t.assertEqual(ret, expected)

    def test_rejected(t) -> None:
        for value in ('0', '-1', 'five', ''):
            with t.subTest(f'{value!r} is not a count'):
                with t.assertRaises(RefusalError) as caught:
                    item_count(value)

                t.assertEqual(
                    str(caught.exception),
                    'the item count must be a whole number of 1 or more: '
                    f'{value}',
                )
                t.assertEqual(caught.exception.field, 'view.top')

    @patch(f'{SRC}.get_int_max_str_digits', autospec=True)
    def test_too_many_digits(t, max_digits: MagicMock) -> None:
        max_digits.return_value = 700

        with t.assertRaises(RefusalError) as caught:
            item_count('9' * 4301)

        t.assertEqual(
            str(caught.exception),
            'the item count must hold at most 700 digits, not 4301',
        )
        t.assertEqual(caught.exception.field, 'view.top')


class FullViewTests(TestCase):
    """Unit tests for battodo.lists.full_view."""

    def test_true(t) -> None:
        ret = full_view('true')
        t.assertIs(ret, True)

    def test_false(t) -> None:
        ret = full_view('false')
        t.assertIs(ret, False)

    def test_unknown(t) -> None:
        with t.assertRaises(RefusalError) as caught:
            full_view('yes')

        t.assertEqual(
            str(caught.exception),
            "unknown view.all value 'yes'; choose one of false, true",
        )
        t.assertEqual(caught.exception.field, 'view.all')
