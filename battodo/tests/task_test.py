from datetime import date, datetime
from unittest import TestCase
from unittest.mock import (
    MagicMock,
    Mock,
    PropertyMock,
    call,
    patch,
    sentinel,
)

from ..task import Task

SRC = 'battodo.task'
TODAY = date(2026, 8, 5)


class TaskTests(TestCase):
    """Unit tests for battodo.task.Task."""

    def setUp(t):
        for target in ('TaskSelection', 'TodoSource', 'SuppliedDay'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.SuppliedDay.return_value.checked = None

        t.source = sentinel.source
        t.tk = Task(t.source, 'a selector', TODAY, sentinel.zone)
        t.selection = MagicMock(
            spec=['record', 'require_id', 'has_open_id', 'checked_off']
        )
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

        with t.subTest('the id of a closed task refuses only on request'):
            refusing = Task.from_config(
                t.conf, t.now, selector='a selector', refuse_closed=True
            )

            t.assertIs(task._refuse_closed, False)
            t.assertIs(refusing._refuse_closed, True)

        with t.subTest('a given date is that day instead'):
            t.SuppliedDay.reset_mock()
            t.SuppliedDay.return_value.checked = date(2026, 7, 20)

            task = Task.from_config(
                t.conf,
                t.now,
                selector='a selector',
                date='2026-07-20',
            )

            t.SuppliedDay.assert_called_once_with(
                'completion date', '2026-07-20'
            )
            t.assertEqual(task.today, date(2026, 7, 20))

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

        with t.subTest('default parameters: no day'):
            ret = t.tk.annotate(sentinel.attrs, author=sentinel.author)

            t.assertEqual(
                annotation.mock_calls,
                [
                    call(t.tk, sentinel.attrs, None),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, annotation.return_value)

        with t.subTest('a day given: it reaches the note'):
            annotation.reset_mock()

            t.tk.annotate(sentinel.attrs, sentinel.day, author=sentinel.author)

            annotation.assert_called_once_with(
                t.tk, sentinel.attrs, sentinel.day
            )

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
                [
                    call(t.tk, None, False, 'finish'),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, completion.return_value)

        with t.subTest('each input reaches the close'):
            completion.reset_mock()

            ret = t.tk.complete(
                sentinel.attrs,
                sentinel.scratched,
                sentinel.last_subtask,
                author=sentinel.author,
            )

            t.assertEqual(
                completion.mock_calls,
                [
                    call(
                        t.tk,
                        sentinel.attrs,
                        sentinel.scratched,
                        sentinel.last_subtask,
                    ),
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

        with t.subTest('default parameters: no attributes, subtasks or day'):
            ret = t.tk.update(sentinel.edit, author=sentinel.author)

            t.assertEqual(
                update.mock_calls,
                [
                    call(t.tk, sentinel.edit, None, False, None),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, update.return_value)

        with t.subTest('the attributes, the subtasks, the day: all reach it'):
            update.reset_mock()

            ret = t.tk.update(
                sentinel.edit,
                sentinel.attrs,
                sentinel.with_subtasks,
                sentinel.day,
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
                        sentinel.day,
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
                    call(t.tk, sentinel.edit, None, False, None),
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

        with t.subTest('default parameters: no attributes, subtasks or day'):
            ret = t.tk.reopen(sentinel.edit, author=sentinel.author)

            t.assertEqual(
                reopen.mock_calls,
                [
                    call(t.tk, sentinel.edit, None, False, None),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, reopen.return_value)

        with t.subTest('the attributes, the subtasks, the day: all reach it'):
            reopen.reset_mock()

            ret = t.tk.reopen(
                sentinel.edit,
                sentinel.attrs,
                sentinel.with_subtasks,
                sentinel.day,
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
                        sentinel.day,
                    ),
                    call().write(sentinel.author),
                ],
            )
            t.assertIs(ret, reopen.return_value)

        with t.subTest('an exact id: the check comes before the write'):
            reopen.reset_mock()
            reopen.return_value = Mock(spec=['require_id', 'write'])

            ret = t.tk.reopen(
                sentinel.edit, exact_id=True, author=sentinel.author
            )

            t.assertEqual(
                reopen.return_value.mock_calls,
                [call.require_id(), call.write(sentinel.author)],
            )
            t.assertIs(ret, reopen.return_value)

        with t.subTest('an exact id and a day: the check, then the write'):
            reopen.reset_mock()

            ret = t.tk.reopen(
                sentinel.edit,
                day=sentinel.day,
                exact_id=True,
                author=sentinel.author,
            )

            t.assertEqual(
                reopen.mock_calls,
                [
                    call(t.tk, sentinel.edit, None, False, sentinel.day),
                    call().require_id(),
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

    @patch.object(Task, '_known', new_callable=PropertyMock)
    def test__record(t, known: PropertyMock) -> None:
        t.selection.require_id.side_effect = ValueError(
            'no open task has the id'
        )
        t.tk.selection = t.selection

        with t.subTest('default parameters: no search for a known task'):
            known.side_effect = AssertionError
            t.selection.has_open_id = False

            ret = t.tk._record

            t.assertIs(ret, t.selection.record)

        with t.subTest('an open task has the id: no search either'):
            t.selection.has_open_id = True

            ret = t.refusing()._record

            t.assertIs(ret, t.selection.record)

        with t.subTest('the selector is the id of no task: one search'):
            known.reset_mock(side_effect=True)
            known.return_value = False
            t.selection.has_open_id = False
            task = t.refusing()

            ret = task._record
            again = task._record

            t.assertIs(ret, t.selection.record)
            t.assertIs(again, ret)
            known.assert_called_once_with()

        with t.subTest('a task that is not open has the id'):
            known.reset_mock()
            known.return_value = True
            task = t.refusing()

            with t.assertRaises(ValueError) as caught:
                _ = task._record

            t.assertEqual(str(caught.exception), 'no open task has the id')

    def refusing(t) -> Task:
        """A task that refuses the id of a closed task."""
        task = Task(
            t.source, 'a selector', TODAY, sentinel.zone, refuse_closed=True
        )
        task.selection = t.selection
        return task

    def test__known(t) -> None:
        t.tk.selection = t.selection
        t.tk.source = Mock(spec=['journal'])
        others: dict[str, list[object]] = {
            'task/another id': [],
            'a selector': [],
        }
        cases = {
            'the journal has events of the task': (
                False,
                {**others, 'task/a selector': []},
                True,
            ),
            'a list alone holds it checked off': (True, others, True),
            'no task has the id': (False, others, False),
        }

        for name, (checked_off, streams, expected) in cases.items():
            with t.subTest(name):
                t.selection.checked_off = checked_off
                t.tk.source.journal = Mock(spec=['streams'], streams=streams)

                ret = t.tk._known

                t.assertIs(ret, expected)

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
