from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import (
    MagicMock,
    Mock,
    PropertyMock,
    call,
    patch,
    sentinel,
)

from ..list_files import ListFiles

SRC = 'battodo.mutate.list_files'


class ListFilesTests(TestCase):
    """Unit tests for battodo.mutate.list_files.ListFiles."""

    def setUp(t) -> None:
        patcher = patch(f'{SRC}.SourceReplay', autospec=True)
        t.source_replay = patcher.start()
        t.addCleanup(patcher.stop)
        t.replay = Mock(spec=['edits', 'outdated'])
        t.source_replay.return_value = t.replay

        t.source = Mock(spec=['lists'])
        t.lf = ListFiles(t.source)

    @patch.object(ListFiles, '_outdated', new_callable=PropertyMock)
    def test_refuse_edits(t, outdated: PropertyMock) -> None:
        file, link, another_link = (
            Mock(spec=['path'], path=Mock(spec=Path)) for _ in range(3)
        )
        file.path.is_symlink.return_value = False
        link.path.name = 'a-link.md'

        with t.subTest('no edit, and no link: no refusal'):
            t.replay.edits = []
            outdated.return_value = [file]
            t.lf.refuse_edits()
            t.source_replay.assert_called_once_with(t.source)

        with t.subTest('the first link without a file that btodo can read'):
            outdated.return_value = [file, link, another_link]

            with t.assertRaises(ValueError) as caught:
                t.lf.refuse_edits()

            t.assertEqual(
                str(caught.exception),
                "'a-link.md' is a symbolic link to no file that btodo can "
                'read, and btodo does not write through it: correct or '
                'remove the link',
            )

        with t.subTest('the first edit, and what works'):
            t.replay.edits = ['an edit of a file', 'an edit of another file']

            with t.assertRaises(ValueError) as caught:
                t.lf.refuse_edits()

            t.assertEqual(
                str(caught.exception),
                'an edit of a file: undo the edit, or remove the file, '
                'then look at the task: repeat the command only if the '
                'journal lacks the change',
            )

    @patch(f'{SRC}.Replacement', autospec=True)
    @patch.object(ListFiles, '_outdated', new_callable=PropertyMock)
    def test_generate(
        t, outdated: PropertyMock, replacement: MagicMock
    ) -> None:
        outdated.return_value = [
            Mock(spec=['path', 'text'], path=path, text=text)
            for path, text in (
                (sentinel.a_path, 'the text of a list'),
                (sentinel.another_path, 'the text of another list'),
            )
        ]
        writes = [
            call(sentinel.a_path, 'the text of a list'),
            call().write(),
            call(sentinel.another_path, 'the text of another list'),
            call().write(),
        ]

        with t.subTest('each outdated file takes the text of its list'):
            with redirect_stderr(StringIO()) as err:
                t.lf.generate()

            t.assertEqual(replacement.mock_calls, writes)
            t.assertEqual(err.getvalue(), '')

        with t.subTest('a file that fails is a warning, and the next follows'):
            replacement.reset_mock()
            replacement.return_value.write.side_effect = [
                OSError(13, 'Permission denied', 'a-list.md'),
                ValueError('a text that no file can hold'),
            ]

            with redirect_stderr(StringIO()) as err:
                t.lf.generate()

            t.assertEqual(replacement.mock_calls, writes)
            reason = 'the journal holds the change: do not repeat the command'
            t.assertEqual(
                err.getvalue(),
                "warning: [Errno 13] Permission denied: 'a-list.md'; "
                f'{reason}\n'
                f'warning: a text that no file can hold; {reason}\n',
            )

    def test__outdated(t) -> None:
        a_list, another_list = (
            Mock(spec=['name']) for _ in ('a list', 'another list')
        )
        a_list.name, another_list.name = 'a-list', 'another-list'
        t.source.lists = [a_list, another_list]
        t.replay.outdated = ['another-list']

        ret = t.lf._outdated

        t.assertEqual(ret, [another_list])
        t.source_replay.assert_called_once_with(t.source)
