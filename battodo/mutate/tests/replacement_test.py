from errno import ELOOP
from io import BufferedRandom, TextIOWrapper
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel

from ..replacement import RefusalError, Replacement, _open_private

SRC = 'battodo.mutate.replacement'
PATH = Path('/a-source/a-list.md')
TARGET = Path('/a-target/the-list.md')


class ReplacementTests(TestCase):
    """Unit tests for battodo.mutate.replacement.Replacement."""

    def setUp(t) -> None:
        t.temporary = MagicMock(spec=Path)
        t.handle = MagicMock(spec=TextIOWrapper)
        t.rp = Replacement(PATH, 'the new text')
        t.rp._temporary = t.temporary
        t.rp._target = TARGET

    @patch.object(Replacement, '_complete', autospec=True)
    @patch.object(Replacement, '_create', autospec=True)
    def test_write(t, create: MagicMock, complete: MagicMock) -> None:
        create.return_value = t.handle

        with t.subTest('creates the temporary file, then completes it'):
            t.rp.write()
            complete.assert_called_once_with(t.rp, t.handle)

        with t.subTest('a failed create: there is no file to complete'):
            complete.reset_mock()
            create.reset_mock()
            create.side_effect = FileExistsError(
                17, 'File exists', 'temporary'
            )

            with t.assertRaises(FileExistsError) as taken:
                t.rp.write()

            t.assertEqual(
                str(taken.exception),
                "[Errno 17] File exists: '/a-source/a-list.md'",
            )
            complete.assert_not_called()

        create.side_effect = None
        # Each case: the error, and the message that names the file alone.
        cases = {
            'an error that names no file': (
                OSError(28, 'No space left on device'),
                "[Errno 28] No space left on device: '/a-source/a-list.md'",
            ),
            'an error that names two files': (
                PermissionError(
                    1, 'Operation not permitted', 'temporary', None, 'target'
                ),
                "[Errno 1] Operation not permitted: '/a-source/a-list.md'",
            ),
        }
        for name, (error, message) in cases.items():
            with t.subTest(name):
                complete.reset_mock()
                complete.side_effect = error

                with t.assertRaises(type(error)) as caught:
                    t.rp.write()

                t.assertEqual(str(caught.exception), message)

        with t.subTest('a text that cannot be encoded: no file is created'):
            create.reset_mock()
            t.rp._text = 'caf\udce9'

            with t.assertRaises(RefusalError):
                t.rp.write()

            create.assert_not_called()

    def test_refuse_unencodable(t) -> None:
        with t.subTest('a text that UTF-8 can hold: no refusal'):
            t.rp._text = 'caf\u00e9'
            t.rp.refuse_unencodable()

        with t.subTest('a text that UTF-8 cannot hold'):
            t.rp._text = 'caf\udce9'

            with t.assertRaises(RefusalError) as caught:
                t.rp.refuse_unencodable()

            t.assertEqual(
                str(caught.exception),
                "cannot write '/a-source/a-list.md': 'utf-8' codec can't "
                "encode character '\\udce9' in position 3: surrogates not "
                'allowed',
            )
            t.assertIsNone(caught.exception.field)

        with t.subTest('a byte that is not UTF-8, and its error handler'):
            rp = Replacement(PATH, 'caf\udce9', errors='surrogateescape')
            rp.refuse_unencodable()

    @patch('builtins.open', autospec=True)
    def test__create(t, opened: MagicMock) -> None:
        opened.return_value = t.handle

        with t.subTest('a new file: a plain create'):
            t.rp._old_status = None

            ret = t.rp._create()

            t.assertIs(ret, t.handle)
            opened.assert_called_once_with(
                t.temporary,
                'x',
                encoding='utf-8',
                errors='strict',
                opener=None,
            )

        with t.subTest('a file to replace: its owner alone has access'):
            opened.reset_mock()
            t.rp._old_status = sentinel.status

            ret = t.rp._create()

            t.assertIs(ret, t.handle)
            opened.assert_called_once_with(
                t.temporary,
                'x',
                encoding='utf-8',
                errors='strict',
                opener=_open_private,
            )

        with t.subTest('the error handler of the caller'):
            opened.reset_mock()
            t.rp._errors = 'surrogateescape'
            t.rp._old_status = None

            t.rp._create()

            opened.assert_called_once_with(
                t.temporary,
                'x',
                encoding='utf-8',
                errors='surrogateescape',
                opener=None,
            )

    @patch(f'{SRC}.replace', autospec=True)
    @patch.object(Replacement, '_fill', autospec=True)
    def test__complete(t, fill: MagicMock, replace: MagicMock) -> None:
        mocks = {
            'fill': fill,
            'close': t.handle.__exit__,
            'replace': replace,
            'unlink': t.temporary.unlink,
        }
        filled = call.fill(t.rp, t.handle)
        closed = call.close(None, None, None)
        replaced = call.replace(t.temporary, TARGET)
        removed = call.unlink()

        with t.subTest('fills the temporary file, then renames it'):
            steps = recorded(mocks)
            # The rename leaves no temporary file to remove.
            t.temporary.unlink.side_effect = FileNotFoundError

            t.rp._complete(t.handle)

            t.assertEqual(
                steps.mock_calls, [filled, closed, replaced, removed]
            )

        t.temporary.unlink.side_effect = None
        with t.subTest('a failed rename removes the temporary file'):
            steps = recorded(mocks)
            failure = PermissionError('a failed rename')
            replace.side_effect = failure

            with t.assertRaises(PermissionError) as caught:
                t.rp._complete(t.handle)

            t.assertIs(caught.exception, failure)
            t.assertEqual(
                steps.mock_calls, [filled, closed, replaced, removed]
            )

        # An interrupt is no `Exception`.
        for error in (OSError('a failed fill'), KeyboardInterrupt()):
            with t.subTest('a failed fill: no rename', error=error):
                steps = recorded(mocks)
                fill.side_effect = error

                with t.assertRaises(type(error)) as stopped:
                    t.rp._complete(t.handle)

                t.assertIs(stopped.exception, error)
                names = [name for name, _, _ in steps.mock_calls]
                t.assertEqual(names, ['fill', 'close', 'unlink'])

    @patch(f'{SRC}.fsync', autospec=True)
    @patch(f'{SRC}.fchmod', autospec=True)
    @patch(f'{SRC}.fchown', autospec=True)
    def test__fill(
        t, fchown: MagicMock, fchmod: MagicMock, fsync: MagicMock
    ) -> None:
        t.handle.fileno.return_value = sentinel.fd
        steps = Mock(spec=['fchown', 'fchmod', 'write', 'flush', 'fsync'])
        steps.attach_mock(fchown, 'fchown')
        steps.attach_mock(fchmod, 'fchmod')
        steps.attach_mock(t.handle.write, 'write')
        steps.attach_mock(t.handle.flush, 'flush')
        steps.attach_mock(fsync, 'fsync')
        written = [
            call.write('the new text'),
            call.flush(),
            call.fsync(sentinel.fd),
        ]

        with t.subTest('a new file: the text alone'):
            t.rp._old_status = None
            t.rp._fill(t.handle)
            t.assertEqual(steps.mock_calls, written)

        with t.subTest('a file to replace: its group, then its mode, first'):
            steps.reset_mock()
            # A regular file with each special bit set.
            t.rp._old_status = Mock(
                spec=['st_mode', 'st_gid'],
                st_mode=0o107664,
                st_gid=sentinel.group,
            )

            t.rp._fill(t.handle)

            t.assertEqual(
                steps.mock_calls,
                [
                    call.fchown(sentinel.fd, -1, sentinel.group),
                    call.fchmod(sentinel.fd, 0o664),
                    *written,
                ],
            )

    @patch(f'{SRC}.token_hex', autospec=True)
    def test__temporary(t, token_hex: MagicMock) -> None:
        token_hex.return_value = '0a1b2c3d'

        with t.subTest('one hidden name beside the target, for every read'):
            t.rp.__dict__.pop('_temporary', None)

            ret = t.rp._temporary
            again = t.rp._temporary

            t.assertEqual(ret, Path('/a-target/.the-list.md.0a1b2c3d.tmp'))
            t.assertIs(again, ret)
            token_hex.assert_called_once_with(4)

        with t.subTest('a long name: its first 32 characters'):
            t.rp.__dict__.pop('_temporary', None)
            t.rp._target = Path(f'/a-target/{"a" * 40}.md')

            ret = t.rp._temporary

            t.assertEqual(ret.name, f'.{"a" * 32}.0a1b2c3d.tmp')

    @patch(f'{SRC}.realpath', autospec=True)
    def test__target(t, realpath: MagicMock) -> None:
        del t.rp._target
        realpath.return_value = '/a-target'

        ret = t.rp._target

        # The name stays: a link at the path is not resolved.
        t.assertEqual(ret, Path('/a-target/a-list.md'))
        realpath.assert_called_once_with(Path('/a-source'))

    @patch(f'{SRC}.open_unlinked', autospec=True)
    @patch(f'{SRC}.fstat', autospec=True)
    @patch('builtins.open', autospec=True)
    def test__old_status(
        t, opened: MagicMock, fstat: MagicMock, open_unlinked: MagicMock
    ) -> None:
        handle = MagicMock(spec=BufferedRandom)
        handle.fileno.return_value = sentinel.fd
        opened.return_value.__enter__.return_value = handle
        opened.return_value.__exit__.return_value = None
        fstat.return_value = sentinel.status

        with t.subTest('the status of the file, opened for update'):
            ret = t.rp._old_status

            t.assertIs(ret, sentinel.status)
            opened.assert_called_once_with(TARGET, 'r+b', opener=open_unlinked)
            fstat.assert_called_once_with(sentinel.fd)

        with t.subTest('None when no file stands there'):
            opened.reset_mock()
            t.rp.__dict__.pop('_old_status', None)
            opened.side_effect = FileNotFoundError

            absent = t.rp._old_status

            t.assertIsNone(absent)

        for refusal in (
            PermissionError('a read-only file'),
            OSError(ELOOP, 'a symbolic link'),
        ):
            with t.subTest('raises when the open fails', refusal=refusal):
                opened.reset_mock()
                t.rp.__dict__.pop('_old_status', None)
                opened.side_effect = refusal

                with t.assertRaises(type(refusal)) as caught:
                    _ = t.rp._old_status

                t.assertIs(caught.exception, refusal)


class OpenPrivateTests(TestCase):
    """Unit tests for battodo.mutate.replacement._open_private."""

    @patch(f'{SRC}.os_open', autospec=True)
    def test_mode(t, os_open: MagicMock) -> None:
        ret = _open_private('/a-target/a-temporary-file', 193)

        t.assertIs(ret, os_open.return_value)
        os_open.assert_called_once_with(
            '/a-target/a-temporary-file', 193, 0o600
        )


def recorded(mocks: dict[str, MagicMock]) -> Mock:
    """Reset `mocks`, and record their calls in order, each by its name.

    An autospecced function refuses the reset of a record that holds it.
    """
    steps = Mock(spec=[*mocks])
    for name, mock in mocks.items():
        mock.reset_mock()
        steps.attach_mock(mock, name)
    return steps
