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

from ..replay import ListReplay, SourceReplay, _quoted, _read

SRC = 'battodo.replay'


class SourceReplayTests(TestCase):
    """Unit tests for battodo.replay.SourceReplay."""

    def setUp(t) -> None:
        t.source = Mock(spec=['states', 'paths'])
        t.source.states = {'a-list': sentinel.a_state}
        t.sr = SourceReplay(t.source)

    @patch.object(SourceReplay, '_unknown', ['an unknown file'])
    @patch.object(SourceReplay, '_differences', ['a difference'])
    def test_warnings(t) -> None:
        with t.subTest('each difference, then each unknown file'):
            ret = t.sr.warnings
            t.assertEqual(ret, ['a difference', 'an unknown file'])

        with t.subTest('none where the journal holds no list'):
            t.source.states = {}
            ret = t.sr.warnings
            t.assertEqual(ret, [])

    @patch.object(SourceReplay, '_replays', new_callable=PropertyMock)
    def test__differences(t, replays: PropertyMock) -> None:
        replays.return_value = [
            Mock(spec=['difference'], difference=difference)
            for difference in ('a-list.md:1: a difference', None)
        ]

        ret = t.sr._differences

        warning = 'warning: a-list.md:1: a difference; btodo reads the journal'
        t.assertEqual(ret, [warning])

    @patch(f'{SRC}.ListReplay', autospec=True)
    def test__replays(t, list_replay: MagicMock) -> None:
        t.source.states = {
            'no-file': sentinel.another_state,
            'a-list': sentinel.a_state,
        }
        t.sr._files = {'a-list': sentinel.a_file}
        list_replay.side_effect = [sentinel.replay, sentinel.another_replay]

        ret = t.sr._replays

        t.assertEqual(ret, [sentinel.replay, sentinel.another_replay])
        t.assertEqual(
            list_replay.mock_calls,
            [
                call(sentinel.a_state, sentinel.a_file),
                call(sentinel.another_state, None),
            ],
        )

    def test__unknown(t) -> None:
        listed, prose = (
            Mock(
                spec=['document'],
                document=Mock(spec=['open_headings'], open_headings=headings),
            )
            for headings in ([2], [])
        )
        t.sr._files = {
            'a-list': listed,
            'by-hand': listed,
            'completed': None,
            'no-heading': prose,
            'no-text': None,
        }

        ret = t.sr._unknown

        reason = 'is not in the journal; btodo does not read it'
        t.assertEqual(
            ret,
            [f'warning: by-hand.md {reason}', f'warning: no-text.md {reason}'],
        )

    @patch(f'{SRC}._read', autospec=True)
    def test__files(t, read: MagicMock) -> None:
        t.source.paths = [Path('/a-source/a-list.md')]

        # Two reads: one snapshot answers both kinds of warning.
        ret = t.sr._files
        again = t.sr._files

        t.assertEqual(ret, {'a-list': read.return_value})
        t.assertIs(again, ret)
        read.assert_called_once_with(Path('/a-source/a-list.md'))


class ListReplayTests(TestCase):
    """Unit tests for battodo.replay.ListReplay."""

    def setUp(t) -> None:
        t.state = Mock(spec=['name'])
        t.state.name = 'a-list'
        t.todo = Mock(spec=['text'], text='a line\nanother line')
        t.lr = ListReplay(t.state, t.todo)

    @patch.object(ListReplay, '_journal_lines', ['a line', 'another line'])
    @patch.object(ListReplay, '_file_lines', new_callable=PropertyMock)
    def test_difference(t, file_lines: PropertyMock) -> None:
        cases = {
            'none for equal lines': (['a line', 'another line'], None),
            'the first line that differs': (
                ['a line', 'an edit', 'a third line'],
                "a-list.md:2: 'an edit', but the journal has 'another line'",
            ),
            'a line that the file lacks': (
                ['a line'],
                "a-list.md:2: no line, but the journal has 'another line'",
            ),
            'a line that the journal lacks': (
                ['a line', 'another line', 'a third line'],
                "a-list.md:3: 'a third line', but the journal has no line",
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                file_lines.return_value = lines
                ret = t.lr.difference
                t.assertEqual(ret, expected)

        with t.subTest('a list with no file'):
            t.lr._todo = None
            ret = t.lr.difference
            t.assertEqual(
                ret,
                'a-list.md: no file that btodo can read, '
                'but the journal has the list',
            )

    def test__file_lines(t) -> None:
        with t.subTest('each line of the file'):
            ret = t.lr._file_lines
            t.assertEqual(ret, ['a line', 'another line'])

        with t.subTest('none without a file'):
            t.lr._todo = None
            ret = t.lr._file_lines
            t.assertEqual(ret, [])

    @patch(f'{SRC}.ListText', autospec=True)
    def test__journal_lines(t, list_text: MagicMock) -> None:
        list_text.return_value.text = 'a line\n'

        ret = t.lr._journal_lines

        t.assertEqual(ret, ['a line', ''])
        list_text.assert_called_once_with(t.state)


class QuotedTests(TestCase):
    """Unit tests for battodo.replay._quoted."""

    def test_line(t) -> None:
        ret = _quoted('a line')
        t.assertEqual(ret, "'a line'")

    def test_no_line(t) -> None:
        ret = _quoted(None)
        t.assertEqual(ret, 'no line')


class ReadTests(TestCase):
    """Unit tests for battodo.replay._read."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)

    @patch(f'{SRC}.TodoList', autospec=True)
    def test_list(t, todo_list: MagicMock) -> None:
        ret = _read(t.path)

        t.assertIs(ret, todo_list.return_value)
        text = t.path.read_text.return_value
        todo_list.assert_called_once_with(t.path, text)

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
                ret = _read(t.path)
                t.assertIsNone(ret)
