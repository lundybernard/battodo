from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import Any
from unittest import TestCase
from unittest.mock import DEFAULT, Mock, PropertyMock, patch, sentinel

from ..lib import (
    add_item,
    add_subtask,
    annotate_item,
    complete_item,
    update_item,
)

SRC = 'battodo.lib'


class AddItemTests(TestCase):
    """Unit tests for battodo.lib.add_item."""

    def setUp(t):
        patches = [
            'Addition',
            'Author',
            'SourceLock',
            'SuppliedAttributes',
            'TaskReceipt',
            'TodoSource',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.author = t.Author.from_config.return_value = sentinel.author
        t.source = sentinel.source
        t.TodoSource.from_config.return_value = t.source
        t.addition = t.Addition.return_value
        t.addition.entry = '- [ ] A task title [P:4] [ID:ab12cd]'

        t.now = Mock(spec=datetime)
        t.today = t.now.date.return_value
        t.conf = sentinel.conf
        t.inputs = {
            'list_name': 'a-list',
            'title': 'A task title',
            'priority': '4',
            'loe': '2',
            'due': '2026-09-01',
            'repeat': '15d',
            'tags': 'yard,summer',
            'description': 'A description',
        }

    def test_forwarded(t):
        add_item(t.conf, t.now, front_end='cli', **t.inputs)

        t.TodoSource.from_config.assert_called_once_with(t.conf)
        t.Addition.assert_called_once_with(
            t.source,
            'a-list',
            'A task title',
            {
                'P': '4',
                'LOE': '2',
                'DUE': '2026-09-01',
                'REPEAT': '15d',
                'TAGS': 'yard,summer',
            },
            t.today,
            description='A description',
            attrs=t.SuppliedAttributes.return_value.checked,
        )

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            add_item(
                t.conf,
                t.now,
                front_end='cli',
                **t.inputs,
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()

            add_item(t.conf, t.now, front_end='cli', **t.inputs)

            t.SuppliedAttributes.assert_called_once_with(None, None)

        with t.subTest('a refusal comes before the add is built'):
            t.Addition.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                add_item(t.conf, t.now, front_end='cli', **t.inputs)

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Addition.assert_not_called()

    def test_locked(t):
        steps = locked_steps(
            t.Author,
            t.SourceLock,
            t.TodoSource.from_config,
            t.addition.write,
            t.TaskReceipt.from_write,
        )

        add_item(t.conf, t.now, front_end='cli', **t.inputs)

        t.Author.from_config.assert_called_once_with(t.conf, 'cli')
        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(
            steps, ['author', 'lock', 'source', 'write', 'receipt', 'free']
        )

    def test_written(t):
        add_item(t.conf, t.now, front_end='cli', **t.inputs)
        t.addition.write.assert_called_once_with(t.author)

    def test_result(t):
        ret = add_item(t.conf, t.now, front_end='cli', **t.inputs)

        # A P-less add ranks near 0 and will not show in a view, so
        # this is the only confirmation of the write.
        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.addition, [t.addition.entry]
        )

    def test_no_fields(t):
        add_item(
            t.conf,
            t.now,
            front_end='cli',
            list_name='a-list',
            title='A task title',
        )

        args, kwargs = t.Addition.call_args

        t.assertEqual(args[3], {})
        t.assertIsNone(kwargs['description'])


class AddSubtaskTests(TestCase):
    """Unit tests for battodo.lib.add_subtask."""

    def setUp(t):
        patches = [
            'Author',
            'SourceLock',
            'SuppliedAttributes',
            'Task',
            'TaskReceipt',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.author = t.Author.from_config.return_value = sentinel.author
        t.parent = Mock(spec=['add_subtask', 'selection'])
        t.parent.selection = Mock(spec=['require_id'])
        t.Task.from_config.return_value = t.parent
        # The parent writes the subtask, so a second write here raises.
        t.addition = Mock(
            spec=['entry'],
            entry='  - [ ] A subtask title [LOE:2] [ID:cd34ef]',
        )
        t.parent.add_subtask.return_value = t.addition
        t.now = sentinel.now
        t.conf = sentinel.conf

    def test_forwarded(t):
        ret = add_subtask(
            t.conf,
            t.now,
            front_end='cli',
            selector='a-parent',
            title='A subtask title',
            loe='2',
            due='2026-09-01',
            repeat='15d',
            tags='yard,summer',
            description='A description',
        )

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.addition, [t.addition.entry]
        )
        t.Task.from_config.assert_called_once_with(
            t.conf, t.now, selector='a-parent', refuse_closed=True
        )
        t.parent.add_subtask.assert_called_once_with(
            'A subtask title',
            {
                'LOE': '2',
                'DUE': '2026-09-01',
                'REPEAT': '15d',
                'TAGS': 'yard,summer',
            },
            description='A description',
            attrs=t.SuppliedAttributes.return_value.checked,
            author=t.author,
        )

    def test_no_fields(t):
        add_subtask(
            t.conf,
            t.now,
            front_end='cli',
            selector='a-parent',
            title='A title',
        )

        t.parent.add_subtask.assert_called_once_with(
            'A title',
            {},
            description=None,
            attrs=t.SuppliedAttributes.return_value.checked,
            author=t.author,
        )
        t.SuppliedAttributes.assert_called_once_with(None, None)

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            add_subtask(
                t.conf,
                t.now,
                front_end='cli',
                selector='a-parent',
                title='A title',
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('a refusal comes before the parent is read'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                add_subtask(
                    t.conf,
                    t.now,
                    front_end='cli',
                    selector='a-parent',
                    title='A',
                )

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_locked(t):
        steps = locked_steps(
            t.Author,
            t.SourceLock,
            t.Task.from_config,
            t.parent.add_subtask,
            t.TaskReceipt.from_write,
        )

        add_subtask(
            t.conf,
            t.now,
            front_end='cli',
            selector='a-parent',
            title='A title',
        )

        t.Author.from_config.assert_called_once_with(t.conf, 'cli')
        t.SourceLock.from_config.assert_called_once_with(t.conf)
        # The task reads no list before the lock.
        t.assertEqual(
            steps, ['author', 'source', 'lock', 'write', 'receipt', 'free']
        )

    def test_exact_id(t):
        write = partial(
            add_subtask,
            t.conf,
            t.now,
            front_end='cli',
            selector='a-parent',
            title='A title',
        )
        assert_id_checked(t, write, t.parent, t.parent.add_subtask)


class UpdateItemTests(TestCase):
    """Unit tests for battodo.lib.update_item."""

    def setUp(t):
        patches = [
            'Author',
            'Task',
            'SourceLock',
            'SuppliedAttributes',
            'SuppliedEdit',
            'TaskReceipt',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.author = t.Author.from_config.return_value = sentinel.author
        t.task = t.Task.return_value
        t.Task.from_config.return_value = t.task
        # The task writes the update, so a second write here raises.
        t.update = Mock(spec=['entry'])
        t.update.entry = '- [ ] A task title [P:4] [ID:ab12cd]'
        t.task.update.return_value = t.update
        # An open task answers the selector.
        t.task.selection = Mock(spec=['records', 'require_id'])
        t.task.selection.records = [sentinel.record]

        t.now = Mock(spec=datetime)
        t.today = t.now.date.return_value
        t.conf = sentinel.conf
        t.inputs = {
            'selector': 'a selector',
            'priority': '4',
            'loe': '2',
            'due': '2026-09-01',
            'repeat': '14d',
            'title': 'A task title',
            'description': 'A description',
            'list_name': 'another-list',
            'with_subtasks': True,
        }

    def test_forwarded(t):
        update_item(t.conf, t.now, front_end='cli', **t.inputs)

        t.Task.from_config.assert_called_once_with(
            t.conf, t.now, selector='a selector'
        )
        t.SuppliedEdit.assert_called_once_with(
            {'P': '4', 'LOE': '2', 'DUE': '2026-09-01', 'REPEAT': '14d'},
            'A task title',
            'A description',
            t.today,
            'another-list',
        )
        t.task.update.assert_called_once_with(
            t.SuppliedEdit.return_value,
            attrs=t.SuppliedAttributes.return_value.checked,
            with_subtasks=True,
            day=None,
            author=t.author,
        )
        t.task.reopen.assert_not_called()

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            update_item(
                t.conf,
                t.now,
                front_end='cli',
                **t.inputs,
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()

            update_item(t.conf, t.now, front_end='cli', **t.inputs)

            t.SuppliedAttributes.assert_called_once_with(None, None)

        with t.subTest('a refusal comes before the task is built'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                update_item(t.conf, t.now, front_end='cli', **t.inputs)

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_locked(t):
        steps = locked_steps(
            t.Author,
            t.SourceLock,
            t.Task.from_config,
            t.task.update,
            t.TaskReceipt.from_write,
        )

        update_item(t.conf, t.now, front_end='cli', **t.inputs)

        t.Author.from_config.assert_called_once_with(t.conf, 'cli')
        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(
            steps, ['author', 'source', 'lock', 'write', 'receipt', 'free']
        )

    def test_result(t):
        ret = update_item(t.conf, t.now, front_end='cli', **t.inputs)

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.update, [t.update.entry], None
        )

    @patch(f'{SRC}.SuppliedDay', autospec=True)
    def test_date(t, supplied_day):
        supplied_day.return_value.checked = sentinel.day

        with t.subTest('the day reaches the update and its receipt'):
            update_item(
                t.conf, t.now, front_end='cli', **t.inputs, date='a date'
            )

            supplied_day.assert_called_once_with('change date', 'a date')
            passed = t.task.update.call_args.kwargs
            t.assertIs(passed['day'], sentinel.day)
            t.TaskReceipt.from_write.assert_called_once_with(
                t.update, [t.update.entry], sentinel.day
            )

        with t.subTest('and the reopen and its receipt'):
            supplied_day.reset_mock()
            t.TaskReceipt.from_write.reset_mock()
            t.task.selection.records = []

            update_item(
                t.conf, t.now, front_end='cli', **t.inputs, date='a date'
            )

            passed = t.task.reopen.call_args.kwargs
            t.assertIs(passed['day'], sentinel.day)
            reopen = t.task.reopen.return_value
            t.TaskReceipt.from_write.assert_called_once_with(
                reopen, [reopen.entry], sentinel.day
            )

    def test_several_open(t):
        t.task.selection.records = [sentinel.record, sentinel.another_record]

        ret = update_item(t.conf, t.now, front_end='cli', **t.inputs)

        # Several open tasks answer: the update, whose write refuses them.
        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.update, [t.update.entry], None
        )
        t.task.reopen.assert_not_called()

    def test_closed(t):
        t.task.selection.records = []
        # The task writes the reopen, so a second write here raises.
        reopen = Mock(spec=['entry'])
        reopen.entry = '- [ ] A reopened title [P:4] [ID:ef56gh]'
        t.task.reopen.return_value = reopen

        ret = update_item(t.conf, t.now, front_end='cli', **t.inputs)

        # No open task answers: the reopen of a closed one.
        t.task.update.assert_not_called()
        t.SuppliedEdit.assert_called_once_with(
            {'P': '4', 'LOE': '2', 'DUE': '2026-09-01', 'REPEAT': '14d'},
            'A task title',
            'A description',
            t.today,
            'another-list',
        )
        t.task.reopen.assert_called_once_with(
            t.SuppliedEdit.return_value,
            attrs=t.SuppliedAttributes.return_value.checked,
            with_subtasks=True,
            day=None,
            exact_id=False,
            author=t.author,
        )
        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            reopen, [reopen.entry], None
        )

    def test_exact_id(t):
        t.task.selection = Mock(
            spec=['records', 'has_open_id'], records=[sentinel.record]
        )
        t.task.reopen.return_value = t.update
        write = partial(
            update_item,
            t.conf,
            t.now,
            front_end='cli',
            selector='st01ab',
            exact_id=True,
        )

        with t.subTest('an open task has the id'):
            t.task.selection.has_open_id = True

            write()

            t.task.update.assert_called_once()
            t.task.reopen.assert_not_called()

        for label, records in (
            ('an open title holds the id', [sentinel.record]),
            ('no open task answers', []),
        ):
            with t.subTest(label):
                t.task.reset_mock()
                t.task.selection.has_open_id = False
                t.task.selection.records = records

                write()

                t.task.reopen.assert_called_once_with(
                    t.SuppliedEdit.return_value,
                    attrs=t.SuppliedAttributes.return_value.checked,
                    with_subtasks=False,
                    day=None,
                    exact_id=True,
                    author=t.author,
                )
                t.task.update.assert_not_called()

    def test_reopen_off(t):
        refuse = t.task.selection.require_id

        with t.subTest('the check comes first under the lock'):
            steps = locked_steps(
                t.Author, t.SourceLock, t.Task.from_config, t.task.update
            )
            refuse.side_effect = lambda: steps.append('check')

            update_item(
                t.conf, t.now, front_end='cli', **t.inputs, reopen=False
            )

            t.assertEqual(
                steps, ['author', 'source', 'lock', 'check', 'write', 'free']
            )

        with t.subTest('a refused selector writes nothing'):
            t.task.update.reset_mock()
            t.task.selection.records = []
            refuse.side_effect = ValueError('a refused selector')

            with t.assertRaises(ValueError) as caught:
                update_item(
                    t.conf, t.now, front_end='cli', **t.inputs, reopen=False
                )

            t.assertEqual(str(caught.exception), 'a refused selector')
            t.task.update.assert_not_called()
            t.task.reopen.assert_not_called()

    def test_option_left_off(t):
        # The check of the reopen raises, so its default leaves it out.
        t.task.selection.require_id.side_effect = AssertionError

        update_item(
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
            tags='a-tag,another-tag',
        )

        # An option left off names no change to that field.
        t.SuppliedEdit.assert_called_once_with(
            {'TAGS': 'a-tag,another-tag'}, None, None, t.today, None
        )
        t.assertIs(t.task.update.call_args.kwargs['with_subtasks'], False)


class CompleteItemTests(TestCase):
    """Unit tests for battodo.lib.complete_item."""

    def setUp(t):
        patches = [
            'Author',
            'Task',
            'SourceLock',
            'SuppliedAttributes',
            'TaskReceipt',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.author = t.Author.from_config.return_value = sentinel.author
        # autospec builds `from_config` from its signature, so its
        # return value carries no spec. The instance mock does, so the
        # classmethod is pointed at that.
        t.task = t.Task.return_value
        t.Task.from_config.return_value = t.task
        t.task.selection = Mock(spec=['require_id'])
        # The task writes the close, so a second write here raises.
        t.completion = Mock(spec=['entries'], entries=[])
        t.task.complete.return_value = t.completion

        t.now = sentinel.now
        # The task decodes the configuration, so this call reads no
        # value off it.
        t.conf = Mock(spec=['view'])

    def test_result(t):
        # Completing the last open child completes its parent too, so
        # one call can log more than one entry.
        t.completion.entries = [
            '2026-08-08 | a-list | DONE | A parent > A child',
            '2026-08-08 | a-list | DONE | A parent',
        ]

        ret = complete_item(
            t.conf, t.now, front_end='cli', selector='a selector'
        )

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.completion, t.completion.entries
        )

    def test_locked(t):
        steps = locked_steps(
            t.Author,
            t.SourceLock,
            t.Task.from_config,
            t.task.complete,
            t.TaskReceipt.from_write,
        )

        complete_item(t.conf, t.now, front_end='cli', selector='a selector')

        t.Author.from_config.assert_called_once_with(t.conf, 'cli')
        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(
            steps, ['author', 'source', 'lock', 'write', 'receipt', 'free']
        )

    def test_task(t):
        complete_item(
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
            date='a date',
        )

        with t.subTest('the task decodes the configuration and the inputs'):
            t.Task.from_config.assert_called_once_with(
                t.conf,
                t.now,
                selector='a selector',
                date='a date',
                refuse_closed=True,
            )

        with t.subTest('and is completed with the attributes'):
            t.task.complete.assert_called_once_with(
                attrs=t.SuppliedAttributes.return_value.checked,
                scratched=False,
                last_subtask='finish',
                author=t.author,
            )

        with t.subTest('a date left off is None'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()

            complete_item(
                t.conf, t.now, front_end='cli', selector='a selector'
            )

            t.Task.from_config.assert_called_once_with(
                t.conf,
                t.now,
                selector='a selector',
                date=None,
                refuse_closed=True,
            )

        with t.subTest('a scratch closes the task without completing it'):
            t.task.complete.reset_mock()
            t.SuppliedAttributes.reset_mock()

            complete_item(
                t.conf,
                t.now,
                front_end='cli',
                selector='a selector',
                scratch=True,
            )

            t.task.complete.assert_called_once_with(
                attrs=t.SuppliedAttributes.return_value.checked,
                scratched=True,
                last_subtask='finish',
                author=t.author,
            )

        with t.subTest('a refused last subtask reaches the close'):
            t.task.complete.reset_mock()
            t.SuppliedAttributes.reset_mock()

            complete_item(
                t.conf,
                t.now,
                front_end='cli',
                selector='a selector',
                last_subtask='refuse',
            )

            t.task.complete.assert_called_once_with(
                attrs=t.SuppliedAttributes.return_value.checked,
                scratched=False,
                last_subtask='refuse',
                author=t.author,
            )

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            complete_item(
                t.conf,
                t.now,
                front_end='cli',
                selector='a selector',
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()

            complete_item(
                t.conf, t.now, front_end='cli', selector='a selector'
            )

            t.SuppliedAttributes.assert_called_once_with(None, None)

        with t.subTest('a refusal comes before the task is built'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                complete_item(
                    t.conf, t.now, front_end='cli', selector='a selector'
                )

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_exact_id(t):
        write = partial(
            complete_item,
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
        )
        assert_id_checked(t, write, t.task, t.task.complete)


class AnnotateItemTests(TestCase):
    """Unit tests for battodo.lib.annotate_item."""

    def setUp(t):
        patches = [
            'Author',
            'Task',
            'SourceLock',
            'SuppliedAttributes',
            'TaskReceipt',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.author = t.Author.from_config.return_value = sentinel.author
        t.Task.from_config.return_value = t.Task.return_value
        t.Task.return_value.selection = Mock(spec=['require_id'])
        # The task writes the note, so a second write here raises.
        t.annotation = Mock(spec=['entry'])
        t.annotation.entry = '- [ ] A task title [ID:ab12cd]'
        t.annotate = t.Task.return_value.annotate
        t.annotate.return_value = t.annotation

        t.now = sentinel.now
        t.conf = sentinel.conf

    def test_locked(t):
        steps = locked_steps(
            t.Author,
            t.SourceLock,
            t.Task.from_config,
            t.annotate,
            t.TaskReceipt.from_write,
        )

        annotate_item(
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
            text='a note',
        )

        t.Author.from_config.assert_called_once_with(t.conf, 'cli')
        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(
            steps, ['author', 'source', 'lock', 'write', 'receipt', 'free']
        )

    def test_forwarded(t):
        annotate_item(
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
            text='a note',
        )

        t.Task.from_config.assert_called_once_with(
            t.conf, t.now, selector='a selector', refuse_closed=True
        )
        t.annotate.assert_called_once_with(
            t.SuppliedAttributes.return_value.checked,
            day=None,
            author=t.author,
        )

    @patch(f'{SRC}.SuppliedDay', autospec=True)
    def test_date(t, supplied_day):
        supplied_day.return_value.checked = sentinel.day

        with t.subTest('a day given'):
            annotate_item(
                t.conf,
                t.now,
                front_end='cli',
                selector='a selector',
                text='a note',
                date='a date',
            )

            supplied_day.assert_called_once_with('note date', 'a date')
            t.assertIs(t.annotate.call_args.kwargs['day'], sentinel.day)
            t.TaskReceipt.from_write.assert_called_once_with(
                t.annotation, [t.annotation.entry], sentinel.day
            )

        with t.subTest('a refused day comes before the check of the id'):
            supplied_day.reset_mock()
            require_id = t.Task.return_value.selection.require_id
            checked = PropertyMock(side_effect=ValueError('a refused day'))
            type(supplied_day.return_value).checked = checked

            with t.assertRaises(ValueError) as caught:
                annotate_item(
                    t.conf,
                    t.now,
                    front_end='cli',
                    selector='a selector',
                    text='a note',
                    date='a date',
                    exact_id=True,
                )

            t.assertEqual(str(caught.exception), 'a refused day')
            require_id.assert_not_called()

    def test_attributes(t):
        with t.subTest('the text enters as the note'):
            annotate_item(
                t.conf,
                t.now,
                front_end='cli',
                selector='a selector',
                text='a note',
                attrs='a_key=a value',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note', 'text'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()
            annotate_item(
                t.conf, t.now, front_end='cli', selector='a selector'
            )
            t.SuppliedAttributes.assert_called_once_with(None, None, 'text')

        with t.subTest('a refusal comes before the task is built'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                annotate_item(
                    t.conf, t.now, front_end='cli', selector='a selector'
                )

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_result(t):
        ret = annotate_item(
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
            text='a note',
        )

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.annotation, [t.annotation.entry], None
        )

    def test_exact_id(t):
        write = partial(
            annotate_item,
            t.conf,
            t.now,
            front_end='cli',
            selector='a selector',
            text='a note',
        )
        assert_id_checked(t, write, t.Task.return_value, t.annotate)


def assert_id_checked(
    t: Any, call: Callable[..., Any], task: Mock, write: Mock
) -> None:
    """`call` checks the id on request alone, under the lock and first."""
    refuse = task.selection.require_id

    with t.subTest('default parameters: no check'):
        call()
        refuse.assert_not_called()

    with t.subTest('the check comes first under the lock'):
        refuse.reset_mock()
        steps = locked_steps(t.Author, t.SourceLock, t.Task.from_config, write)
        refuse.side_effect = lambda: steps.append('check')

        call(exact_id=True)

        t.assertEqual(
            steps, ['author', 'source', 'lock', 'check', 'write', 'free']
        )

    with t.subTest('a refused id writes nothing'):
        write.reset_mock()
        refuse.reset_mock()
        refuse.side_effect = ValueError('a refused id')

        with t.assertRaises(ValueError) as caught:
            call(exact_id=True)

        t.assertEqual(str(caught.exception), 'a refused id')
        write.assert_not_called()


def locked_steps(
    author: Mock,
    source_lock: Mock,
    build: Mock,
    write: Mock,
    receipt: Mock | None = None,
) -> list[str]:
    """The steps of a write command, each added as its mock is called.

    `build` makes the source or the task, which reads the lists later.
    `receipt` reads the task again, so it goes under the lock.
    """
    steps: list[str] = []

    def step(name: str) -> Callable[..., Any]:
        def record(*_args: object, **_kwargs: object) -> Any:
            steps.append(name)
            return DEFAULT

        return record

    lock = source_lock.from_config.return_value = source_lock.return_value
    author.from_config.side_effect = step('author')
    lock.__enter__.side_effect = step('lock')
    build.side_effect = step('source')
    write.side_effect = step('write')
    lock.__exit__.side_effect = step('free')
    if receipt is not None:
        receipt.side_effect = step('receipt')
    return steps
