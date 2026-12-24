from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch, sentinel

from ..lib import create_list, update_list
from .lib_test import locked_steps

SRC = 'battodo.lib'


class CreateListTests(TestCase):
    """Unit tests for battodo.lib.create_list."""

    ListCreation: MagicMock
    SourceLock: MagicMock
    TodoSource: MagicMock

    def setUp(t) -> None:
        for target in ('ListCreation', 'SourceLock', 'TodoSource'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.creation = t.ListCreation.return_value
        t.creation.path = Path('/a-source/a-list.md')

    def test_result(t) -> None:
        with t.subTest('default parameters'):
            ret = create_list(sentinel.conf, list_name='a-list')

            t.assertEqual(ret, 'created /a-source/a-list.md')
            t.TodoSource.from_config.assert_called_once_with(sentinel.conf)
            t.ListCreation.assert_called_once_with(
                t.TodoSource.from_config.return_value, 'a-list', None
            )

        with t.subTest('a title'):
            create_list(sentinel.conf, list_name='a-list', title='A title')
            t.ListCreation.assert_called_with(
                t.TodoSource.from_config.return_value, 'a-list', 'A title'
            )

    def test_locked(t) -> None:
        steps = locked_steps(
            t.SourceLock, t.TodoSource.from_config, t.creation.write
        )

        create_list(sentinel.conf, list_name='a-list')

        t.SourceLock.from_config.assert_called_once_with(sentinel.conf)
        t.assertEqual(steps, ['lock', 'source', 'write', 'free'])


class UpdateListTests(TestCase):
    """Unit tests for battodo.lib.update_list."""

    ListUpdate: MagicMock
    SourceLock: MagicMock
    TodoSource: MagicMock

    def setUp(t) -> None:
        for target in ('ListUpdate', 'SourceLock', 'TodoSource'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.update = t.ListUpdate.return_value
        t.update.path = Path('/a-source/a-list.md')

    def test_result(t) -> None:
        with t.subTest('default parameters'):
            ret = update_list(sentinel.conf, list_name='a-list')

            t.assertEqual(ret, 'updated /a-source/a-list.md')
            t.TodoSource.from_config.assert_called_once_with(sentinel.conf)
            t.ListUpdate.assert_called_once_with(
                t.TodoSource.from_config.return_value, 'a-list', None, None
            )

        with t.subTest('a title and a mark'):
            update_list(
                sentinel.conf, list_name='a-list', title='A title', parked=True
            )
            t.ListUpdate.assert_called_with(
                t.TodoSource.from_config.return_value,
                'a-list',
                'A title',
                True,
            )

    def test_locked(t) -> None:
        steps = locked_steps(
            t.SourceLock, t.TodoSource.from_config, t.update.write
        )

        update_list(sentinel.conf, list_name='a-list')

        t.SourceLock.from_config.assert_called_once_with(sentinel.conf)
        t.assertEqual(steps, ['lock', 'source', 'write', 'free'])
