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
    COUNT_ERROR,
    TodoDocument,
    TodoList,
    TodoSource,
    category_order,
    discover_lists,
    full_view,
    item_count,
)

SRC = 'battodo.lists'


def md(name: str, text: str) -> MagicMock:
    """A stand-in file: one that can be read, and can be sorted."""
    path = MagicMock(spec=Path)
    path.name = name
    path.read_text.return_value = text
    path.__lt__.side_effect = lambda other: name < other.name
    return path


def document(open_headings: list[int]) -> MagicMock:
    """A stand-in parsed file that holds `open_headings`."""
    doc = create_autospec(TodoDocument, instance=True)
    doc.open_headings = open_headings
    return doc


class DiscoverListsTests(TestCase):
    """Unit tests for battodo.lists.discover_lists."""

    TodoDocument: MagicMock

    def setUp(t) -> None:
        patcher = patch(f'{SRC}.TodoDocument', autospec=True)
        t.TodoDocument = patcher.start()
        t.addCleanup(patcher.stop)

        t.work = md('work.md', 'work-list text')
        t.backlog = md('backlog.md', 'backlog-list text')
        t.prose = md('SCHEMA.md', 'schema text')
        t.documents = {
            'work-list text': document([2]),
            'backlog-list text': document([0]),
            'schema text': document([]),
        }
        t.TodoDocument.side_effect = t.documents.__getitem__
        t.dir = Mock(spec=Path)
        t.dir.is_dir.return_value = True
        t.dir.glob.return_value = [t.work, t.prose, t.backlog]

    def test_open_section(t) -> None:
        ret = discover_lists(t.dir)

        with t.subTest('each file is parsed from its text'):
            t.assertEqual(
                t.TodoDocument.mock_calls,
                [
                    call('work-list text'),
                    call('schema text'),
                    call('backlog-list text'),
                ],
            )

        with t.subTest('a list is a file with an open heading'):
            t.assertEqual(ret, [t.backlog, t.work])

        with t.subTest('which is what an ad-hoc name is admitted on'):
            t.assertIn(t.backlog, ret)

        with t.subTest('prose without one is not a list'):
            t.assertNotIn(t.prose, ret)

    def test_order(t) -> None:
        ret = discover_lists(t.dir)

        t.assertEqual(
            [path.name for path in ret],
            ['backlog.md', 'work.md'],
        )

    def test_markdown(t) -> None:
        discover_lists(t.dir)
        # Only markdown is ever considered.
        t.dir.glob.assert_called_with('*.md')

    def test_absent(t) -> None:
        t.dir.is_dir.return_value = False

        ret = discover_lists(t.dir)

        with t.subTest('a directory that is not there yields nothing'):
            t.assertEqual(ret, [])

        with t.subTest('and is not searched at all'):
            t.dir.glob.assert_not_called()


class TodoSourceTests(TestCase):
    """Unit tests for battodo.lists.TodoSource."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)
        t.directory = Mock(spec=Path)
        t.directory.expanduser.return_value = t.path
        t.ts = TodoSource(t.directory)

    def test_from_config(t) -> None:
        conf = Mock(spec=['view'])
        conf.view = Mock(spec=['source_dir'], source_dir='~/a-source-dir')

        ret = TodoSource.from_config(conf)

        # Unexpanded, so an unknown home directory is no refusal here.
        t.assertEqual(ret._directory, Path('~/a-source-dir'))

    def test_path(t) -> None:
        ret = t.ts.path
        t.assertIs(ret, t.path)

    @patch.object(TodoSource, '_files', new_callable=PropertyMock)
    def test_lists(t, files: PropertyMock) -> None:
        listed, prose, another = (
            Mock(spec=['document'], document=document(open_headings))
            for open_headings in ([2], [], [0])
        )
        files.return_value = [listed, prose, another]

        with t.subTest('each file with an open heading, in file order'):
            ret = t.ts.lists
            t.assertEqual(ret, [listed, another])

        with t.subTest('a second read answers from the same snapshot'):
            again = t.ts.lists
            t.assertIs(again, ret)
            files.assert_called_once_with()

    @patch(f'{SRC}.TodoList', autospec=True)
    @patch.object(TodoSource, '_paths', new_callable=PropertyMock)
    def test__files(t, paths: PropertyMock, todo_list: MagicMock) -> None:
        paths.return_value = [
            md('a-list.md', 'a-list text'),
            md('another-list.md', 'another-list text'),
        ]
        todo_list.side_effect = [sentinel.a_list, sentinel.another_list]

        ret = t.ts._files

        t.assertEqual(ret, [sentinel.a_list, sentinel.another_list])
        t.assertEqual(
            todo_list.mock_calls,
            [
                call(paths.return_value[0], 'a-list text'),
                call(paths.return_value[1], 'another-list text'),
            ],
        )

    def test__paths(t) -> None:
        dashed, plain = Path('/a-source/a-b.md'), Path('/a-source/a.md')
        t.path.glob.return_value = [plain, dashed]

        with t.subTest('each markdown file, sorted by its path'):
            t.path.is_dir.return_value = True

            ret = t.ts._paths

            # By path, `a-b.md` leads. By name, `a` would.
            t.assertEqual(ret, [dashed, plain])
            t.path.glob.assert_called_once_with('*.md')

        with t.subTest('none, where the directory is missing'):
            t.path.reset_mock()
            t.path.is_dir.return_value = False

            ret = t.ts._paths

            t.assertEqual(ret, [])


class TodoListTests(TestCase):
    """Unit tests for battodo.lists.TodoList."""

    def setUp(t) -> None:
        t.tl = TodoList(Path('/a-source/a-list.md'), 'a-list text')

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

    def test_parked(t) -> None:
        with t.subTest('a list that holds the marker'):
            t.tl._text = '# A list\n\n<!-- battodo:parked -->\n'
            ret = t.tl.parked
            t.assertIs(ret, True)

        with t.subTest('a list without it'):
            t.tl._text = '# A list\n'
            ret = t.tl.parked
            t.assertIs(ret, False)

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
        ret = sorted(['van', 'career', 'arts'], key=category_order)
        # An ad-hoc name follows the named ones, alphabetically.
        t.assertEqual(ret, ['career', 'arts', 'van'])


class ItemCountTests(TestCase):
    """Unit tests for battodo.lists.item_count."""

    def test_number(t) -> None:
        # One is the least count.
        cases = {'1': 1, '2': 2}

        for value, expected in cases.items():
            with t.subTest(f'{value!r} is a count'):
                ret = item_count(value)
                t.assertEqual(ret, expected)

    def test_rejected(t) -> None:
        for value in ('0', '-1', 'five', ''):
            with (
                t.subTest(f'{value!r} is not a count'),
                t.assertRaises(ValueError) as caught,
            ):
                item_count(value)

            t.assertIn(COUNT_ERROR, str(caught.exception))


class FullViewTests(TestCase):
    """Unit tests for battodo.lists.full_view."""

    def test_true(t) -> None:
        ret = full_view('true')
        t.assertIs(ret, True)

    def test_false(t) -> None:
        ret = full_view('false')
        t.assertIs(ret, False)

    def test_unknown(t) -> None:
        with t.assertRaises(ValueError) as caught:
            full_view('yes')

        t.assertEqual(
            str(caught.exception),
            "unknown view.all value 'yes'; choose one of false, true",
        )
