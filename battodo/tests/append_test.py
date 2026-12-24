from io import FileIO
from os import O_APPEND, O_NOFOLLOW
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, call, patch

from ..append import LOCK_EX, append_to, open_unlinked, write_all

SRC = 'battodo.append'


class AppendToTests(TestCase):
    """Unit tests for battodo.append.append_to."""

    fstat: MagicMock
    flock: MagicMock

    def setUp(t) -> None:
        for target in ('fstat', 'flock'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.fstat.return_value.st_size = 5
        t.path = Path('/a-source/a-file')
        t.handle = MagicMock(spec=FileIO)
        t.handle.name = t.path
        patcher = patch('builtins.open', autospec=True)
        t.open = patcher.start()
        t.addCleanup(patcher.stop)
        t.open.return_value.__enter__.return_value = t.handle
        t.open.return_value.__exit__.return_value = None

    def test_append(t) -> None:
        with append_to(t.path) as ret:
            t.assertIs(ret, t.handle)

        t.open.assert_called_once_with(
            t.path, 'ab', buffering=0, opener=open_unlinked
        )
        t.flock.assert_called_once_with(t.handle.fileno(), LOCK_EX)
        t.handle.truncate.assert_not_called()

    @patch(f'{SRC}.fsync', autospec=True)
    def test_failure(t, fsync: MagicMock) -> None:
        # Ctrl-C is no `Exception`.
        for error in (OSError('a failed append'), KeyboardInterrupt()):
            with t.subTest(f'{error!r}: the file is cut back'):
                t.handle.truncate.reset_mock()
                fsync.reset_mock()

                with (
                    t.assertRaises(type(error)) as caught,
                    append_to(t.path),
                ):
                    raise error

                t.assertIs(caught.exception, error)
                t.handle.truncate.assert_called_once_with(5)
                fsync.assert_called_once_with(t.handle.fileno())

    @patch(f'{SRC}.fsync', autospec=True)
    def test_failed_cut(t, fsync: MagicMock) -> None:
        steps = {
            'the cut': t.handle.truncate,
            'the sync of the cut': fsync,
        }
        for name, step in steps.items():
            with t.subTest(f'{name} fails: the error names the file'):
                step.side_effect = OSError(5, 'Input/output error')

                with t.assertRaises(OSError) as caught, append_to(t.path):
                    raise OSError('a failed append')

                t.assertEqual(
                    str(caught.exception),
                    '[Errno 5] Input/output error; the file can keep the '
                    "failed write: '/a-source/a-file'",
                )
                step.side_effect = None


class OpenUnlinkedTests(TestCase):
    """Unit tests for battodo.append.open_unlinked."""

    @patch(f'{SRC}.os_open', autospec=True)
    def test_flags(t, os_open: MagicMock) -> None:
        ret = open_unlinked('/a-source/a-file', O_APPEND)

        t.assertIs(ret, os_open.return_value)
        # The mode of a plain create.
        os_open.assert_called_once_with(
            '/a-source/a-file', O_APPEND | O_NOFOLLOW, 0o666
        )


class WriteAllTests(TestCase):
    """Unit tests for battodo.append.write_all."""

    def setUp(t) -> None:
        t.handle = MagicMock(spec=FileIO)
        t.handle.name = Path('/a-source/a-file')

    def test_short_write(t) -> None:
        t.handle.write.side_effect = [4, 3]

        write_all(t.handle, 'a l\u00edne')

        t.assertEqual(
            t.handle.write.mock_calls,
            [call(b'a l\xc3\xadne'), call(b'\xadne')],
        )

    def test_failure(t) -> None:
        t.handle.write.side_effect = [2, OSError(28, 'No space left')]

        with t.assertRaises(OSError) as caught:
            write_all(t.handle, 'a line')

        t.assertEqual(
            str(caught.exception),
            "[Errno 28] No space left: '/a-source/a-file'",
        )
