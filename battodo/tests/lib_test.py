from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import DEFAULT, Mock, PropertyMock, call, patch, sentinel

from ..lib import (
    BackfillReceipt,
    SourceReceipt,
    add_item,
    add_subtask,
    annotate_item,
    backfill_items,
    complete_item,
    get_completed,
    get_history,
    get_item,
    get_journal_warning,
    get_list_warnings,
    get_manual,
    get_view,
    init_source,
    update_item,
)

SRC = 'battodo.lib'
# A manual file: its frontmatter, a blank line, then a body that holds a
# rule line of the same form as the frontmatter fence.
MANUAL_FILE = (
    '---\n'
    'name: a-manual\n'
    'description: what the manual covers\n'
    '---\n'
    '\n'
    '# A manual\n'
    '\n'
    '---\n'
    '\n'
    'The last line.\n'
)


class GetJournalWarningTests(TestCase):
    """Unit tests for battodo.lib.get_journal_warning."""

    def setUp(t):
        patcher = patch(f'{SRC}.TodoSource', autospec=True)
        t.TodoSource = patcher.start()
        t.addCleanup(patcher.stop)
        t.journal = Mock(spec=['path', 'unreadable'], path=Path('a-journal'))
        t.TodoSource.from_config.return_value = Mock(
            spec=['journal'], journal=t.journal
        )

    def test_unreadable_lines(t):
        t.journal.unreadable = '2, 5'

        ret = get_journal_warning(sentinel.conf, call='get_history')

        t.assertEqual(
            ret, 'warning: a-journal: skipped each unreadable line: 2, 5'
        )
        t.TodoSource.from_config.assert_called_once_with(sentinel.conf)

    def test_whole_journal(t):
        t.journal.unreadable = ''
        ret = get_journal_warning(sentinel.conf, call='get_history')
        t.assertIsNone(ret)

    def test_other_call(t):
        ret = get_journal_warning(sentinel.conf, call='get_view')

        t.assertIsNone(ret)
        t.TodoSource.from_config.assert_not_called()


class GetListWarningsTests(TestCase):
    """Unit tests for battodo.lib.get_list_warnings."""

    def setUp(t):
        for target in ('SourceReplay', 'TodoSource', '_journal_warning'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.source = Mock(
            spec=['journal', 'imported'],
            journal=sentinel.journal,
            imported=True,
        )
        t.TodoSource.from_config.return_value = t.source
        t.SourceReplay.return_value.warnings = ['a list warning']
        t._journal_warning.return_value = 'a journal warning'

    def test_write(t):
        """`get_journal_warning` gives a write its journal warning."""
        ret = get_list_warnings(sentinel.conf, call='add_item')

        t.assertEqual(ret, ['a list warning'])
        t.TodoSource.from_config.assert_called_once_with(sentinel.conf)
        t.SourceReplay.assert_called_once_with(t.source)

    def test_unreadable_lines(t):
        ret = get_list_warnings(sentinel.conf, call='get_view')

        t.assertEqual(ret, ['a journal warning', 'a list warning'])
        # One source: both kinds of warning come from the same read.
        t.TodoSource.from_config.assert_called_once_with(sentinel.conf)
        t._journal_warning.assert_called_once_with(sentinel.journal)

    def test_whole_journal(t):
        t._journal_warning.return_value = None
        ret = get_list_warnings(sentinel.conf, call='get_view')
        t.assertEqual(ret, ['a list warning'])

    def test_no_import(t):
        t.source.imported = False
        t.SourceReplay.return_value.warnings = []

        ret = get_list_warnings(sentinel.conf, call='get_view')

        t.assertEqual(ret, [])

    def test_other_call(t):
        ret = get_list_warnings(sentinel.conf, call='get_history')

        t.assertEqual(ret, [])
        t.TodoSource.from_config.assert_not_called()


class GetViewTests(TestCase):
    """Unit tests for battodo.lib.get_view."""

    @patch(f'{SRC}.Selection', autospec=True)
    def test_selection(t, selection_class):
        selection, reads = lazy_object('active', 'categories')
        selection_class.from_config.return_value = selection

        ret = get_view(sentinel.conf, sentinel.now, show_all=True)

        t.assertIs(ret, selection)
        selection_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, show_all=True
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.active(), call.categories()])


class GetCompletedTests(TestCase):
    """Unit tests for battodo.lib.get_completed."""

    @patch(f'{SRC}.Digest', autospec=True)
    def test_digest(t, digest_class):
        digest, reads = lazy_object('start', 'groups')
        digest_class.from_config.return_value = digest

        ret = get_completed(sentinel.conf, sentinel.now, period='a period')

        t.assertIs(ret, digest)
        digest_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, period='a period'
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.start(), call.groups()])


class GetItemTests(TestCase):
    """Unit tests for battodo.lib.get_item."""

    @patch(f'{SRC}.Item', autospec=True)
    def test_item(t, item_class):
        item, reads = lazy_object('node', 'rank')
        item_class.from_config.return_value = item

        ret = get_item(sentinel.conf, sentinel.now, selector='a selector')

        t.assertIs(ret, item)
        item_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, selector='a selector'
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.node(), call.rank()])


class GetHistoryTests(TestCase):
    """Unit tests for battodo.lib.get_history."""

    @patch(f'{SRC}.TaskHistory', autospec=True)
    def test_history(t, history_class):
        history, reads = lazy_object('title', 'entries')
        history_class.from_config.return_value = history

        ret = get_history(sentinel.conf, sentinel.now, selector='a selector')

        t.assertIs(ret, history)
        history_class.from_config.assert_called_once_with(
            sentinel.conf, sentinel.now, selector='a selector'
        )
        # The call reads each value that can refuse, in this order.
        t.assertEqual(reads.mock_calls, [call.title(), call.entries()])


class AddItemTests(TestCase):
    """Unit tests for battodo.lib.add_item."""

    def setUp(t):
        patches = [
            'Addition',
            'SourceLock',
            'SuppliedAttributes',
            'TaskReceipt',
            'TodoSource',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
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
        add_item(t.conf, t.now, **t.inputs)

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
                **t.inputs,
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()

            add_item(t.conf, t.now, **t.inputs)

            t.SuppliedAttributes.assert_called_once_with(None, None)

        with t.subTest('a refusal comes before the add is built'):
            t.Addition.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                add_item(t.conf, t.now, **t.inputs)

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Addition.assert_not_called()

    def test_locked(t):
        steps = locked_steps(
            t.SourceLock,
            t.TodoSource.from_config,
            t.addition.write,
            t.TaskReceipt.from_write,
        )

        add_item(t.conf, t.now, **t.inputs)

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['lock', 'source', 'write', 'receipt', 'free'])

    def test_written(t):
        add_item(t.conf, t.now, **t.inputs)
        t.addition.write.assert_called_once_with()

    def test_result(t):
        ret = add_item(t.conf, t.now, **t.inputs)

        # A P-less add ranks near 0 and will not show in a view, so
        # this is the only confirmation of the write.
        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.addition, [t.addition.entry]
        )

    def test_no_fields(t):
        add_item(t.conf, t.now, list_name='a-list', title='A task title')

        args, kwargs = t.Addition.call_args

        t.assertEqual(args[3], {})
        t.assertIsNone(kwargs['description'])


class AddSubtaskTests(TestCase):
    """Unit tests for battodo.lib.add_subtask."""

    def setUp(t):
        patches = [
            'SourceLock',
            'SuppliedAttributes',
            'Task',
            'TaskReceipt',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.parent = Mock(spec=['add_subtask'])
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
            t.conf, t.now, selector='a-parent'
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
        )

    def test_no_fields(t):
        add_subtask(t.conf, t.now, selector='a-parent', title='A title')

        t.parent.add_subtask.assert_called_once_with(
            'A title',
            {},
            description=None,
            attrs=t.SuppliedAttributes.return_value.checked,
        )
        t.SuppliedAttributes.assert_called_once_with(None, None)

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            add_subtask(
                t.conf,
                t.now,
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
                add_subtask(t.conf, t.now, selector='a-parent', title='A')

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_locked(t):
        steps = locked_steps(
            t.SourceLock,
            t.Task.from_config,
            t.parent.add_subtask,
            t.TaskReceipt.from_write,
        )

        add_subtask(t.conf, t.now, selector='a-parent', title='A title')

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        # The task reads no list before the lock.
        t.assertEqual(steps, ['source', 'lock', 'write', 'receipt', 'free'])


class UpdateItemTests(TestCase):
    """Unit tests for battodo.lib.update_item."""

    def setUp(t):
        patches = [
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
        t.task = t.Task.return_value
        t.Task.from_config.return_value = t.task
        # The task writes the update, so a second write here raises.
        t.update = Mock(spec=['entry'])
        t.update.entry = '- [ ] A task title [P:4] [ID:ab12cd]'
        t.task.update.return_value = t.update
        # An open task answers the selector.
        t.task.selection = Mock(spec=['records'])
        t.task.selection.records = [sentinel.record]

        t.now = Mock(spec=datetime)
        t.today = t.now.date.return_value
        t.conf = sentinel.conf
        t.inputs = {
            'selector': 'a selector',
            'priority': '4',
            'due': '2026-09-01',
            'repeat': '14d',
            'title': 'A task title',
            'description': 'A description',
            'list_name': 'another-list',
            'with_subtasks': True,
        }

    def test_forwarded(t):
        update_item(t.conf, t.now, **t.inputs)

        t.Task.from_config.assert_called_once_with(
            t.conf, t.now, selector='a selector'
        )
        t.SuppliedEdit.assert_called_once_with(
            {'P': '4', 'DUE': '2026-09-01', 'REPEAT': '14d'},
            'A task title',
            'A description',
            t.today,
            'another-list',
        )
        t.task.update.assert_called_once_with(
            t.SuppliedEdit.return_value,
            attrs=t.SuppliedAttributes.return_value.checked,
            with_subtasks=True,
        )
        t.task.reopen.assert_not_called()

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            update_item(
                t.conf,
                t.now,
                **t.inputs,
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()

            update_item(t.conf, t.now, **t.inputs)

            t.SuppliedAttributes.assert_called_once_with(None, None)

        with t.subTest('a refusal comes before the task is built'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                update_item(t.conf, t.now, **t.inputs)

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_locked(t):
        steps = locked_steps(
            t.SourceLock,
            t.Task.from_config,
            t.task.update,
            t.TaskReceipt.from_write,
        )

        update_item(t.conf, t.now, **t.inputs)

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'receipt', 'free'])

    def test_result(t):
        ret = update_item(t.conf, t.now, **t.inputs)

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.update, [t.update.entry]
        )

    def test_several_open(t):
        t.task.selection.records = [sentinel.record, sentinel.another_record]

        ret = update_item(t.conf, t.now, **t.inputs)

        # Several open tasks answer: the update, whose write refuses them.
        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.update, [t.update.entry]
        )
        t.task.reopen.assert_not_called()

    def test_closed(t):
        t.task.selection.records = []
        # The task writes the reopen, so a second write here raises.
        reopen = Mock(spec=['entry'])
        reopen.entry = '- [ ] A reopened title [P:4] [ID:ef56gh]'
        t.task.reopen.return_value = reopen

        ret = update_item(t.conf, t.now, **t.inputs)

        # No open task answers: the reopen of a closed one.
        t.task.update.assert_not_called()
        t.SuppliedEdit.assert_called_once_with(
            {'P': '4', 'DUE': '2026-09-01', 'REPEAT': '14d'},
            'A task title',
            'A description',
            t.today,
            'another-list',
        )
        t.task.reopen.assert_called_once_with(
            t.SuppliedEdit.return_value,
            attrs=t.SuppliedAttributes.return_value.checked,
            with_subtasks=True,
        )
        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            reopen, [reopen.entry]
        )

    def test_option_left_off(t):
        update_item(
            t.conf,
            t.now,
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
        patches = ['Task', 'SourceLock', 'SuppliedAttributes', 'TaskReceipt']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        # autospec builds `from_config` from its signature, so its
        # return value carries no spec. The instance mock does, so the
        # classmethod is pointed at that.
        t.task = t.Task.return_value
        t.Task.from_config.return_value = t.task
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

        ret = complete_item(t.conf, t.now, selector='a selector')

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.completion, t.completion.entries
        )

    def test_locked(t):
        steps = locked_steps(
            t.SourceLock,
            t.Task.from_config,
            t.task.complete,
            t.TaskReceipt.from_write,
        )

        complete_item(t.conf, t.now, selector='a selector')

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'receipt', 'free'])

    def test_task(t):
        complete_item(t.conf, t.now, selector='a selector', date='a date')

        with t.subTest('the task decodes the configuration and the inputs'):
            t.Task.from_config.assert_called_once_with(
                t.conf,
                t.now,
                selector='a selector',
                date='a date',
            )

        with t.subTest('and is completed with the attributes'):
            t.task.complete.assert_called_once_with(
                attrs=t.SuppliedAttributes.return_value.checked,
                scratched=False,
            )

        with t.subTest('a date left off is None'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()

            complete_item(t.conf, t.now, selector='a selector')

            t.Task.from_config.assert_called_once_with(
                t.conf,
                t.now,
                selector='a selector',
                date=None,
            )

        with t.subTest('a scratch closes the task without completing it'):
            t.task.complete.reset_mock()
            t.SuppliedAttributes.reset_mock()

            complete_item(t.conf, t.now, selector='a selector', scratch=True)

            t.task.complete.assert_called_once_with(
                attrs=t.SuppliedAttributes.return_value.checked,
                scratched=True,
            )

    def test_attributes(t):
        with t.subTest('the attribute inputs are read'):
            complete_item(
                t.conf,
                t.now,
                selector='a selector',
                attrs='a_key=a value',
                note='a note',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()

            complete_item(t.conf, t.now, selector='a selector')

            t.SuppliedAttributes.assert_called_once_with(None, None)

        with t.subTest('a refusal comes before the task is built'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                complete_item(t.conf, t.now, selector='a selector')

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()


class AnnotateItemTests(TestCase):
    """Unit tests for battodo.lib.annotate_item."""

    def setUp(t):
        patches = ['Task', 'SourceLock', 'SuppliedAttributes', 'TaskReceipt']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.Task.from_config.return_value = t.Task.return_value
        # The task writes the note, so a second write here raises.
        t.annotation = Mock(spec=['entry'])
        t.annotation.entry = '- [ ] A task title [ID:ab12cd]'
        t.annotate = t.Task.return_value.annotate
        t.annotate.return_value = t.annotation

        t.now = sentinel.now
        t.conf = sentinel.conf

    def test_locked(t):
        steps = locked_steps(
            t.SourceLock,
            t.Task.from_config,
            t.annotate,
            t.TaskReceipt.from_write,
        )

        annotate_item(t.conf, t.now, selector='a selector', text='a note')

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'receipt', 'free'])

    def test_forwarded(t):
        annotate_item(t.conf, t.now, selector='a selector', text='a note')

        t.Task.from_config.assert_called_once_with(
            t.conf, t.now, selector='a selector'
        )
        t.annotate.assert_called_once_with(
            t.SuppliedAttributes.return_value.checked
        )

    def test_attributes(t):
        with t.subTest('the text enters as the note'):
            annotate_item(
                t.conf,
                t.now,
                selector='a selector',
                text='a note',
                attrs='a_key=a value',
            )
            t.SuppliedAttributes.assert_called_once_with(
                'a_key=a value', 'a note', 'text'
            )

        with t.subTest('left off, both are None'):
            t.SuppliedAttributes.reset_mock()
            annotate_item(t.conf, t.now, selector='a selector')
            t.SuppliedAttributes.assert_called_once_with(None, None, 'text')

        with t.subTest('a refusal comes before the task is built'):
            t.Task.from_config.reset_mock()
            t.SuppliedAttributes.reset_mock()
            t.SuppliedAttributes.side_effect = ValueError(
                'a refused attribute'
            )

            with t.assertRaises(ValueError) as caught:
                annotate_item(t.conf, t.now, selector='a selector')

            t.assertEqual(str(caught.exception), 'a refused attribute')
            t.Task.from_config.assert_not_called()

    def test_result(t):
        ret = annotate_item(
            t.conf,
            t.now,
            selector='a selector',
            text='a note',
        )

        t.assertIs(ret, t.TaskReceipt.from_write.return_value)
        t.TaskReceipt.from_write.assert_called_once_with(
            t.annotation, [t.annotation.entry]
        )


class BackfillItemsTests(TestCase):
    """Unit tests for battodo.lib.backfill_items."""

    def setUp(t):
        patches = ['Backfill', 'SourceLock', 'TodoSource']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.source = sentinel.source
        t.TodoSource.from_config.return_value = t.source
        t.backfill = t.Backfill.return_value
        t.backfill.stamped = {'a-list.md': 2}
        t.backfill.warnings = ('a warning',)

        t.now = Mock(spec=datetime)
        t.today = t.now.date.return_value
        t.conf = sentinel.conf

    def test_result(t):
        ret = backfill_items(t.conf, t.now)
        t.assertEqual(ret, BackfillReceipt({'a-list.md': 2}, ('a warning',)))

    def test_forwarded(t):
        backfill_items(t.conf, t.now)
        t.TodoSource.from_config.assert_called_once_with(t.conf)
        t.Backfill.assert_called_once_with(t.source, t.today)

    def test_locked(t):
        steps = locked_steps(
            t.SourceLock, t.TodoSource.from_config, t.backfill.write
        )

        backfill_items(t.conf, t.now)

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'free'])

    def test_written(t):
        backfill_items(t.conf, t.now)
        t.backfill.write.assert_called_once_with()


def locked_steps(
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
    lock.__enter__.side_effect = step('lock')
    build.side_effect = step('source')
    write.side_effect = step('write')
    lock.__exit__.side_effect = step('free')
    if receipt is not None:
        receipt.side_effect = step('receipt')
    return steps


class InitSourceTests(TestCase):
    """Unit tests for battodo.lib.init_source."""

    def setUp(t):
        for target in ('TodoSource', 'source_path'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.source = Mock(
            spec=['path', 'refuse_links', 'initialized', 'initialize'],
            path=Mock(spec=Path),
        )
        t.source.path.resolve.return_value = Path('/a-source')
        t.TodoSource.return_value = t.source

    def test_link(t):
        refusal = ValueError('a link in the source')
        t.source.refuse_links.side_effect = refusal
        t.source.initialized = False

        with t.assertRaises(ValueError) as caught:
            init_source(sentinel.conf)

        t.assertIs(caught.exception, refusal)
        t.source.initialize.assert_not_called()

    def test_new_source(t):
        t.source.initialized = False

        ret = init_source(sentinel.conf)

        t.assertEqual(ret, SourceReceipt(Path('/a-source'), created=True))
        t.source.initialize.assert_called_once_with()
        # Not `from_config`, which refuses a directory that is no source.
        t.TodoSource.assert_called_once_with(t.source_path.return_value)
        t.source_path.assert_called_once_with(sentinel.conf)

    def test_initialized_source(t):
        t.source.initialized = True

        ret = init_source(sentinel.conf)

        t.assertEqual(ret, SourceReceipt(Path('/a-source'), created=False))
        t.source.initialize.assert_not_called()


class GetManualTests(TestCase):
    """Unit tests for battodo.lib.get_manual."""

    def setUp(t):
        patcher = patch(f'{SRC}.files', autospec=True)
        t.files = patcher.start()
        t.addCleanup(patcher.stop)
        t.package = Mock(spec=['joinpath'])
        t.resource = Mock(spec=['read_text'])
        t.files.return_value = t.package
        t.package.joinpath.return_value = t.resource
        t.resource.read_text.return_value = MANUAL_FILE

    def test_result(t):
        ret = get_manual()
        # The body keeps its own rule line.
        t.assertEqual(ret, '# A manual\n\n---\n\nThe last line.')

    def test_read(t):
        get_manual()

        t.files.assert_called_once_with('battodo')
        t.package.joinpath.assert_called_once_with('SKILL.md')
        t.resource.read_text.assert_called_once_with(encoding='utf-8')


def lazy_object(*names: str) -> tuple[Any, Mock]:
    """An object with a property per name, and a mock that logs each read."""
    reads = Mock(spec=[*names])
    members = {name: PropertyMock() for name in names}
    for name, member in members.items():
        reads.attach_mock(member, name)
    return type('LazyObject', (), members)(), reads
