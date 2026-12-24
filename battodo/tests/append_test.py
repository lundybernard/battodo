from io import FileIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, call, patch

from ..append import LOCK_EX, append_to, write_all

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
        t.path = MagicMock(spec=Path)
        t.handle = MagicMock(spec=FileIO)
        opened = t.path.open.return_value
        opened.__enter__.return_value = t.handle
        opened.__exit__.return_value = None

    def test_append(t) -> None:
        with append_to(t.path) as ret:
            t.assertIs(ret, t.handle)

        t.path.open.assert_called_once_with('ab', buffering=0)
        t.flock.assert_called_once_with(t.handle.fileno(), LOCK_EX)
        t.handle.truncate.assert_not_called()

    def test_failure(t) -> None:
        # Each case: whether the file was there, and the calls that remove it.
        cases = {
            'a file that was there is cut back': (True, []),
            'a new file goes': (False, [call()]),
        }
        # Ctrl-C is no `Exception`.
        errors = (OSError('a failed append'), KeyboardInterrupt())
        for name, (existed, removals) in cases.items():
            for error in errors:
                with t.subTest(f'{name}: {error!r}'):
                    t.path.unlink.reset_mock()
                    t.handle.truncate.reset_mock()
                    t.path.exists.return_value = existed

                    with (
                        t.assertRaises(type(error)) as caught,
                        append_to(t.path),
                    ):
                        raise error

                    t.assertIs(caught.exception, error)
                    t.handle.truncate.assert_called_once_with(5)
                    t.assertEqual(t.path.unlink.mock_calls, removals)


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
