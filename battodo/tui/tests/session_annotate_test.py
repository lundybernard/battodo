from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..session import RefusalError, Session

SRC = 'battodo.tui.session'


class SessionAnnotateTests(TestCase):
    """Unit tests for the note of battodo.tui.session.Session."""

    Annotation: MagicMock
    annotate_item: MagicMock
    current_time: MagicMock
    get_item: MagicMock

    def setUp(t) -> None:
        for target in (
            'Annotation',
            'annotate_item',
            'current_time',
            'get_item',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.current_time.return_value = sentinel.now
        t.get_item.return_value = Mock(
            spec=['category', 'node'], category='a-list', node=sentinel.node
        )
        t.annotation = Mock(
            spec=[
                'task_id',
                'text',
                'is_subtask',
                'after_failure',
                'after_refusal',
                'after_write',
            ],
            task_id='ab12cd',
            text='A note',
            is_subtask=sentinel.is_subtask,
        )
        # The note on the task of a new read is the same one.
        t.Annotation.of_task.return_value = t.annotation
        t.session = Session(sentinel.conf)

    def test_annotate(t) -> None:
        with t.subTest('a write that is done'):
            ret = t.session.annotate(t.annotation)

            t.assertIs(ret, t.annotation.after_write.return_value)
            t.annotation.after_write.assert_called_once_with(
                t.annotate_item.return_value
            )
            t.get_item.assert_called_once_with(
                sentinel.conf, sentinel.now, selector='ab12cd', exact_id=True
            )
            t.Annotation.of_task.assert_called_once_with(
                'a-list',
                sentinel.node,
                'A note',
                is_subtask=sentinel.is_subtask,
            )
            t.annotate_item.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                front_end='tui',
                selector='ab12cd',
                text='A note',
                exact_id=True,
            )

        for error, after in (
            (RefusalError('why', field='text'), t.annotation.after_refusal),
            (OSError('why'), t.annotation.after_failure),
        ):
            with t.subTest('a write that fails', error=error):
                t.annotation.reset_mock()
                t.annotate_item.side_effect = error

                ret = t.session.annotate(t.annotation)

                t.assertIs(ret, after.return_value)
                after.assert_called_once_with(error)

        with t.subTest('a task that changed'):
            t.annotate_item.reset_mock()
            found = Mock(spec=['after_change'])
            t.Annotation.of_task.return_value = found

            ret = t.session.annotate(t.annotation)

            t.assertIs(ret, found.after_change.return_value)
            found.after_change.assert_called_once_with()
            t.annotate_item.assert_not_called()

        for error in (RefusalError('why', field='selector'), OSError('why')):
            with t.subTest('a read that fails', error=error):
                t.annotation.reset_mock()
                t.annotate_item.reset_mock()
                t.get_item.side_effect = error

                ret = t.session.annotate(t.annotation)

                t.assertIs(ret, t.annotation.after_refusal.return_value)
                t.annotation.after_refusal.assert_called_once_with(error)
                t.annotate_item.assert_not_called()
