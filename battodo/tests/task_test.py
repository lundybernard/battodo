from datetime import date, datetime
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel

from ..task import RefusalError, Task

SRC = 'battodo.task'
TODAY = date(2026, 8, 5)


class TaskTests(TestCase):
    """Unit tests for battodo.task.Task."""

    def setUp(t):
        for target in ('TaskSelection', 'TodoSource', 'parse_date'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)

        t.source = sentinel.source
        t.tk = Task(t.source, 'a selector', TODAY, sentinel.zone)
        t.selection = MagicMock(spec=['record'])
        t.selection.record = MagicMock(spec=['path', 'doc', 'ancestry'])

        t.now = Mock(spec=datetime)
        t.conf = sentinel.conf

    def test_from_config(t):
        t.TodoSource.from_config.return_value = sentinel.configured

        task = Task.from_config(t.conf, t.now, selector='a selector')

        with t.subTest('the source is the one the configuration names'):
            t.TodoSource.from_config.assert_called_once_with(t.conf)
            t.assertIs(task.source, sentinel.configured)

        with t.subTest('the selector names the task'):
            t.assertEqual(task.selector, 'a selector')

        with t.subTest('and the clock gives the day it is logged under'):
            t.assertEqual(task.today, t.now.date.return_value)

        with t.subTest('and the zone'):
            t.assertIs(task.zone, t.now.tzinfo)

        with t.subTest('a given date is that day instead'):
            task = Task.from_config(
                t.conf,
                t.now,
                selector='a selector',
                date='2026-07-20',
            )

            t.parse_date.assert_called_once_with('2026-07-20')
            t.assertEqual(task.today, t.parse_date.return_value)

        with t.subTest('a date btodo cannot read is refused'):
            t.parse_date.reset_mock()
            t.parse_date.return_value = None

            with t.assertRaises(RefusalError) as caught:
                Task.from_config(
                    t.conf,
                    t.now,
                    selector='a selector',
                    date='yesterday',
                )

            t.assertEqual(
                str(caught.exception),
                "completion date must be an ISO date, not 'yesterday'",
            )
            t.assertEqual(caught.exception.field, 'date')

    @patch(f'{SRC}.SubtaskAddition', autospec=True)
    def test_add_subtask(t, addition: MagicMock) -> None:
        # The write is the one member, so a read of the entry raises.
        addition.return_value = Mock(spec=['write'])

        with t.subTest('default parameters: no description, no attributes'):
            ret = t.tk.add_subtask(
                'A title', sentinel.fields, author=sentinel.author
            )

            t.assertEqual(
                addition.mock_calls,
                [
                    call(t.tk, 'A title', sentinel.fields, None, None),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, addition.return_value)

        with t.subTest('a description and attributes: both reach the add'):
            addition.reset_mock()

            ret = t.tk.add_subtask(
                'A title',
                sentinel.fields,
                sentinel.description,
                sentinel.attrs,
                author=sentinel.author,
            )

            t.assertEqual(
                addition.mock_calls,
                [
                    call(
                        t.tk,
                        'A title',
                        sentinel.fields,
                        sentinel.description,
                        sentinel.attrs,
                    ),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, addition.return_value)

        with t.subTest('a refused write: the refusal goes on'):
            addition.reset_mock()
            addition.return_value.write.side_effect = ValueError(
                'a refused addition'
            )

            with t.assertRaises(ValueError) as caught:
                t.tk.add_subtask(
                    'A title', sentinel.fields, author=sentinel.author
                )

            t.assertEqual(str(caught.exception), 'a refused addition')

    @patch(f'{SRC}.Annotation', autospec=True)
    def test_annotate(t, annotation: MagicMock) -> None:
        # The write is the one member, so a read of the entry raises.
        annotation.return_value = Mock(spec=['write'])

        with t.subTest('a note: it is built on the task, then written'):
            ret = t.tk.annotate(sentinel.attrs, author=sentinel.author)

            t.assertEqual(
                annotation.mock_calls,
                [call(t.tk, sentinel.attrs), call().write(sentinel.author)],
            )
            t.assertIs(ret, annotation.return_value)

        with t.subTest('a refused write: the refusal goes on'):
            annotation.reset_mock()
            annotation.return_value.write.side_effect = ValueError(
                'a refused annotation'
            )

            with t.assertRaises(ValueError) as caught:
                t.tk.annotate(sentinel.attrs, author=sentinel.author)

            t.assertEqual(str(caught.exception), 'a refused annotation')

    @patch(f'{SRC}.Completion', autospec=True)
    def test_complete(t, completion: MagicMock) -> None:
        # The write is the one member, so a read of an entry raises.
        completion.return_value = Mock(spec=['write'])

        with t.subTest('default parameters: a completion, no attributes'):
            ret = t.tk.complete(author=sentinel.author)

            t.assertEqual(
                completion.mock_calls,
                [call(t.tk, None, False), call().write(sentinel.author)],
            )
            t.assertIs(ret, completion.return_value)

        with t.subTest('a scratch with attributes: both reach the close'):
            completion.reset_mock()

            ret = t.tk.complete(
                sentinel.attrs, sentinel.scratched, author=sentinel.author
            )

            t.assertEqual(
                completion.mock_calls,
                [
                    call(t.tk, sentinel.attrs, sentinel.scratched),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, completion.return_value)

        with t.subTest('a refused write: the refusal goes on'):
            completion.reset_mock()
            completion.return_value.write.side_effect = ValueError(
                'a refused completion'
            )

            with t.assertRaises(ValueError) as caught:
                t.tk.complete(author=sentinel.author)

            t.assertEqual(str(caught.exception), 'a refused completion')

    @patch(f'{SRC}.Update', autospec=True)
    def test_update(t, update: MagicMock) -> None:
        # The write is the one member, so a read of the entry raises.
        update.return_value = Mock(spec=['write'])

        with t.subTest('default parameters: no attributes, no subtasks'):
            ret = t.tk.update(sentinel.edit, author=sentinel.author)

            t.assertEqual(
                update.mock_calls,
                [
                    call(t.tk, sentinel.edit, None, False),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, update.return_value)

        with t.subTest('attributes and the subtasks: both reach the update'):
            update.reset_mock()

            ret = t.tk.update(
                sentinel.edit,
                sentinel.attrs,
                sentinel.with_subtasks,
                author=sentinel.author,
            )

            t.assertEqual(
                update.mock_calls,
                [
                    call(
                        t.tk,
                        sentinel.edit,
                        sentinel.attrs,
                        sentinel.with_subtasks,
                    ),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, update.return_value)

        with t.subTest('a closed task: an update still, and no reopen'):
            update.reset_mock()
            # The caller picks the verb, so `update` never reopens.
            t.tk.selection = Mock(spec=['records'], records=[])

            ret = t.tk.update(sentinel.edit, author=sentinel.author)

            t.assertEqual(
                update.mock_calls,
                [
                    call(t.tk, sentinel.edit, None, False),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, update.return_value)

        with t.subTest('a refused write: the refusal goes on'):
            update.reset_mock()
            update.return_value.write.side_effect = ValueError(
                'a refused update'
            )

            with t.assertRaises(ValueError) as caught:
                t.tk.update(sentinel.edit, author=sentinel.author)

            t.assertEqual(str(caught.exception), 'a refused update')

    @patch(f'{SRC}.Reopen', autospec=True)
    def test_reopen(t, reopen: MagicMock) -> None:
        # The write is the one member, so a read of the entry raises.
        reopen.return_value = Mock(spec=['write'])

        with t.subTest('default parameters: no attributes, no subtasks'):
            ret = t.tk.reopen(sentinel.edit, author=sentinel.author)

            t.assertEqual(
                reopen.mock_calls,
                [
                    call(t.tk, sentinel.edit, None, False),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, reopen.return_value)

        with t.subTest('attributes and the subtasks: both reach the reopen'):
            reopen.reset_mock()

            ret = t.tk.reopen(
                sentinel.edit,
                sentinel.attrs,
                sentinel.with_subtasks,
                author=sentinel.author,
            )

            t.assertEqual(
                reopen.mock_calls,
                [
                    call(
                        t.tk,
                        sentinel.edit,
                        sentinel.attrs,
                        sentinel.with_subtasks,
                    ),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, reopen.return_value)

        with t.subTest('a refused write: the refusal goes on'):
            reopen.reset_mock()
            reopen.return_value.write.side_effect = ValueError(
                'a refused reopen'
            )

            with t.assertRaises(ValueError) as caught:
                t.tk.reopen(sentinel.edit, author=sentinel.author)

            t.assertEqual(str(caught.exception), 'a refused reopen')

    def test_path(t):
        t.tk.selection = t.selection
        ret = t.tk.path
        t.assertIs(ret, t.selection.record.path)

    def test_doc(t):
        t.tk.selection = t.selection
        ret = t.tk.doc
        t.assertIs(ret, t.selection.record.doc)

    def test_ancestry(t):
        t.tk.selection = t.selection
        ret = t.tk.ancestry
        t.assertIs(ret, t.selection.record.ancestry)

    def test_node(t):
        t.tk.selection = t.selection
        t.selection.record.ancestry = ['a parent', 'the task']

        ret = t.tk.node

        t.assertEqual(ret, 'the task')

    def test_selection(t):
        with t.subTest('the selector is looked up in the source'):
            ret = t.tk.selection

            t.assertIs(ret, t.TaskSelection.return_value)
            t.TaskSelection.assert_called_once_with(t.source, 'a selector')

        with t.subTest('and a second read costs no second lookup'):
            ret = t.tk.selection

            t.assertIs(ret, t.TaskSelection.return_value)
            t.TaskSelection.assert_called_once_with(t.source, 'a selector')
