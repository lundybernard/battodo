from fcntl import LOCK_EX, LOCK_NB
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel

from ..lock import LockedError, SourceLock, _take

SRC = 'battodo.lock'


class SourceLockTests(TestCase):
    """Unit tests for battodo.lock.SourceLock."""

    def setUp(t) -> None:
        t.directory = MagicMock(spec=Path)
        t.directory.configure_mock(**{'__str__.return_value': '/a-source'})
        t.sl = SourceLock(t.directory)

    @patch(f'{SRC}.TodoSource', autospec=True)
    def test_from_config(t, todo_source: MagicMock) -> None:
        todo_source.from_config.return_value = Mock(
            spec=['path'], path=sentinel.path
        )

        ret = SourceLock.from_config(sentinel.conf)

        todo_source.from_config.assert_called_once_with(sentinel.conf)
        t.assertIs(ret._directory, sentinel.path)

    @patch(f'{SRC}.monotonic', autospec=True, return_value=10.0)
    @patch(f'{SRC}.os_open', autospec=True, return_value=7)
    @patch.object(SourceLock, '_release', autospec=True)
    @patch.object(SourceLock, '_wait_until', autospec=True)
    def test___enter__(
        t,
        wait_until: MagicMock,
        release: MagicMock,
        os_open: MagicMock,
        _monotonic: MagicMock,
    ) -> None:
        with t.subTest('the directory is opened, and the lock taken'):
            t.sl.__enter__()

            os_open.assert_called_once_with(t.directory, 0)
            t.assertEqual(t.sl._descriptor, 7)
            # The wait ends 5 seconds from now.
            wait_until.assert_called_once_with(t.sl, 15.0, 7)
            release.assert_not_called()

        with t.subTest('an error in the wait closes the directory'):
            wait_until.reset_mock()
            release.reset_mock()
            failure = TimeoutError('a refusal')
            wait_until.side_effect = failure

            with t.assertRaises(TimeoutError) as caught:
                t.sl.__enter__()

            t.assertIs(caught.exception, failure)
            release.assert_called_once_with(t.sl)

        with t.subTest('a directory that is not there is not opened'):
            os_open.reset_mock()
            t.sl._descriptor = None
            t.directory.is_dir.return_value = False

            t.sl.__enter__()

            os_open.assert_not_called()
            t.assertIsNone(t.sl._descriptor)

    @patch.object(SourceLock, '_release', autospec=True)
    def test___exit__(t, release: MagicMock) -> None:
        t.sl.__exit__(None, None, None)
        release.assert_called_once_with(t.sl)

    @patch(f'{SRC}.sleep', autospec=True)
    @patch(f'{SRC}.monotonic', autospec=True)
    @patch(f'{SRC}._take', autospec=True)
    def test__wait_until(
        t,
        take: MagicMock,
        monotonic: MagicMock,
        sleep: MagicMock,
    ) -> None:
        with t.subTest('a lock that frees before the deadline'):
            take.side_effect = [False, False, True]
            monotonic.side_effect = [14.0, 14.9]

            t.sl._wait_until(15.0, 7)

            t.assertEqual(take.call_args_list, [call(7)] * 3)
            t.assertEqual(sleep.call_args_list, [call(0.05), call(0.05)])

        with t.subTest('a lock still held at the deadline'):
            sleep.reset_mock()
            take.side_effect = [False, False]
            monotonic.side_effect = [14.9, 15.0]

            with t.assertRaises(LockedError) as caught:
                t.sl._wait_until(15.0, 7)

            t.assertEqual(
                str(caught.exception),
                "'/a-source' is in use by another btodo: run the command "
                'again',
            )
            t.assertIsNone(caught.exception.field)
            sleep.assert_called_once_with(0.05)

    @patch(f'{SRC}.close', autospec=True)
    def test__release(t, close: MagicMock) -> None:
        with t.subTest('no open directory'):
            t.sl._release()
            close.assert_not_called()

        with t.subTest('an open directory is closed once'):
            close.reset_mock()
            t.sl._descriptor = 7

            t.sl._release()
            t.sl._release()

            close.assert_called_once_with(7)


@patch(f'{SRC}.flock', autospec=True)
class TakeTests(TestCase):
    """Unit tests for battodo.lock._take."""

    def test_free(t, flock: MagicMock) -> None:
        ret = _take(7)
        t.assertIs(ret, True)
        flock.assert_called_once_with(7, LOCK_EX | LOCK_NB)

    def test_held(t, flock: MagicMock) -> None:
        flock.side_effect = BlockingIOError(11, 'a reason')
        ret = _take(7)
        t.assertIs(ret, False)

    def test_no_lock_support(t, flock: MagicMock) -> None:
        failure = OSError(95, 'Operation not supported')
        flock.side_effect = failure

        with t.assertRaises(OSError) as caught:
            _take(7)

        t.assertIs(caught.exception, failure)
