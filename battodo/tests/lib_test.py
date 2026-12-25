from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import DEFAULT, Mock, patch, sentinel

from ..lib import (
    RefusalError,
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

    def setUp(t):
        for target in ('Selection', 'View'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.selection = t.Selection.from_config.return_value

        t.now = sentinel.now
        t.conf = Mock(spec=['view', 'format'])
        t.conf.format = 'text'

    def test_selection(t):
        get_view(t.conf, t.now, show_all=True)
        # The configuration is decoded once, by the selection.
        t.Selection.from_config.assert_called_once_with(
            t.conf,
            t.now,
            show_all=True,
        )

    def test_text(t):
        rendered = get_view(t.conf, t.now, show_all=True)
        t.View.assert_called_once_with(t.selection)
        t.assertEqual(rendered, t.View.return_value.text)

    @patch(f'{SRC}.SelectionJsonView', autospec=True)
    def test_json(t, selection_json_view):
        t.conf.format = 'json'

        rendered = get_view(t.conf, t.now, show_all=True)

        selection_json_view.assert_called_once_with(t.selection)
        t.assertEqual(rendered, selection_json_view.return_value.json)
        # The JSON view serializes the selection; the text view is not
        # built.
        t.View.assert_not_called()

    def test_unknown_format(t):
        t.conf.format = 'xml'

        with t.assertRaises(RefusalError) as caught:
            get_view(t.conf, t.now, show_all=True)

        t.assertEqual(
            str(caught.exception),
            "unknown format 'xml'; choose one of text, json",
        )
        t.assertEqual(caught.exception.field, 'format')


class GetCompletedTests(TestCase):
    """Unit tests for battodo.lib.get_completed."""

    def setUp(t):
        for target in ('Digest', 'DigestView'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.digest = t.Digest.from_config.return_value

        t.now = sentinel.now
        t.conf = Mock(spec=['view', 'format'])
        t.conf.format = 'text'

    def test_digest(t):
        get_completed(t.conf, t.now, period='a period')
        # The configuration is decoded once, by the digest.
        t.Digest.from_config.assert_called_once_with(
            t.conf,
            t.now,
            period='a period',
        )

    def test_text(t):
        rendered = get_completed(t.conf, t.now, period='a period')
        t.DigestView.assert_called_once_with(t.digest)
        t.assertEqual(rendered, t.DigestView.return_value.text)

    @patch(f'{SRC}.DigestJsonView', autospec=True)
    def test_json(t, digest_json_view):
        t.conf.format = 'json'

        rendered = get_completed(t.conf, t.now, period='a period')

        digest_json_view.assert_called_once_with(t.digest)
        t.assertEqual(rendered, digest_json_view.return_value.json)
        # The JSON view serializes the digest; the text view is not built.
        t.DigestView.assert_not_called()

    def test_unknown_format(t):
        t.conf.format = 'xml'

        with t.assertRaises(RefusalError) as caught:
            get_completed(t.conf, t.now, period='a period')

        t.assertEqual(
            str(caught.exception),
            "unknown format 'xml'; choose one of text, json",
        )
        t.assertEqual(caught.exception.field, 'format')


class GetItemTests(TestCase):
    """Unit tests for battodo.lib.get_item."""

    def setUp(t):
        patches = ['Item', 'ItemView']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.item = t.Item.from_config.return_value

        t.now = sentinel.now
        t.conf = Mock(spec=['format'])
        t.conf.format = 'text'

    def test_item(t):
        get_item(t.conf, t.now, selector='a selector')
        # The configuration is decoded once, by the item.
        t.Item.from_config.assert_called_once_with(
            t.conf,
            t.now,
            selector='a selector',
        )

    def test_text(t):
        rendered = get_item(t.conf, t.now, selector='a selector')
        t.ItemView.assert_called_once_with(t.item)
        t.assertEqual(rendered, t.ItemView.return_value.text)

    @patch(f'{SRC}.ItemJsonView', autospec=True)
    def test_json(t, item_json_view):
        t.conf.format = 'json'

        rendered = get_item(t.conf, t.now, selector='a selector')

        item_json_view.assert_called_once_with(t.item)
        t.assertEqual(rendered, item_json_view.return_value.json)
        # The JSON view serializes the item; the text view is not built.
        t.ItemView.assert_not_called()

    def test_unknown_format(t):
        t.conf.format = 'xml'

        with t.assertRaises(RefusalError) as caught:
            get_item(t.conf, t.now, selector='a selector')

        t.assertEqual(
            str(caught.exception),
            "unknown format 'xml'; choose one of text, json",
        )
        t.assertEqual(caught.exception.field, 'format')


class GetHistoryTests(TestCase):
    """Unit tests for battodo.lib.get_history."""

    def setUp(t):
        patches = ['TaskHistory', 'HistoryView']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.history = t.TaskHistory.from_config.return_value

        t.now = sentinel.now
        t.conf = Mock(spec=['format'])
        t.conf.format = 'text'

    def test_history(t):
        get_history(t.conf, t.now, selector='a selector')
        # The configuration is decoded once, by the history.
        t.TaskHistory.from_config.assert_called_once_with(
            t.conf,
            t.now,
            selector='a selector',
        )

    def test_text(t):
        rendered = get_history(t.conf, t.now, selector='a selector')
        t.HistoryView.assert_called_once_with(t.history)
        t.assertEqual(rendered, t.HistoryView.return_value.text)

    @patch(f'{SRC}.HistoryJsonView', autospec=True)
    def test_json(t, history_json_view):
        t.conf.format = 'json'

        rendered = get_history(t.conf, t.now, selector='a selector')

        history_json_view.assert_called_once_with(t.history)
        t.assertEqual(rendered, history_json_view.return_value.json)
        # The JSON view serializes the history; the text view is not built.
        t.HistoryView.assert_not_called()

    def test_unknown_format(t):
        t.conf.format = 'xml'

        with t.assertRaises(RefusalError) as caught:
            get_history(t.conf, t.now, selector='a selector')

        t.assertEqual(
            str(caught.exception),
            "unknown format 'xml'; choose one of text, json",
        )
        t.assertEqual(caught.exception.field, 'format')


class AddItemTests(TestCase):
    """Unit tests for battodo.lib.add_item."""

    def setUp(t):
        patches = [
            'Addition',
            'SourceLock',
            'SuppliedAttributes',
            'TodoSource',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.source = sentinel.source
        t.TodoSource.from_config.return_value = t.source
        t.addition = t.Addition.return_value
        t.addition.path = Path('~/a-source-dir/a-list.md')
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
            t.SourceLock, t.TodoSource.from_config, t.addition.write
        )

        add_item(t.conf, t.now, **t.inputs)

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['lock', 'source', 'write', 'free'])

    def test_written(t):
        add_item(t.conf, t.now, **t.inputs)
        t.addition.write.assert_called_once_with()

    def test_result(t):
        written = add_item(t.conf, t.now, **t.inputs)
        # A P-less add ranks near 0 and will not show in a view, so
        # this is the only confirmation of the write.
        t.assertEqual(written, f'{t.addition.entry}\n{t.addition.path}')

    def test_no_fields(t):
        add_item(t.conf, t.now, list_name='a-list', title='A task title')

        args, kwargs = t.Addition.call_args

        t.assertEqual(args[3], {})
        t.assertIsNone(kwargs['description'])


class AddSubtaskTests(TestCase):
    """Unit tests for battodo.lib.add_subtask."""

    def setUp(t):
        for target in ('SourceLock', 'SuppliedAttributes', 'Task'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.parent = Mock(spec=['add_subtask'])
        t.Task.from_config.return_value = t.parent
        # The parent writes the subtask, so a second write here raises.
        t.addition = Mock(
            spec=['path', 'entry'],
            path=Path('~/a-source-dir/a-list.md'),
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

        t.assertEqual(ret, f'{t.addition.entry}\n{t.addition.path}')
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
            t.SourceLock, t.Task.from_config, t.parent.add_subtask
        )

        add_subtask(t.conf, t.now, selector='a-parent', title='A title')

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        # The task reads no list before the lock.
        t.assertEqual(steps, ['source', 'lock', 'write', 'free'])


class UpdateItemTests(TestCase):
    """Unit tests for battodo.lib.update_item."""

    def setUp(t):
        patches = [
            'Task',
            'SourceLock',
            'SuppliedAttributes',
            'SuppliedEdit',
        ]
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.task = t.Task.return_value
        t.Task.from_config.return_value = t.task
        # The task writes the update, so a second write here raises.
        t.update = Mock(spec=['path', 'entry'])
        t.update.path = Path('~/a-source-dir/a-list.md')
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
        steps = locked_steps(t.SourceLock, t.Task.from_config, t.task.update)

        update_item(t.conf, t.now, **t.inputs)

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'free'])

    def test_result(t):
        written = update_item(t.conf, t.now, **t.inputs)
        t.assertEqual(written, f'{t.update.entry}\n{t.update.path}')

    def test_several_open(t):
        t.task.selection.records = [sentinel.record, sentinel.another_record]

        ret = update_item(t.conf, t.now, **t.inputs)

        # Several open tasks answer: the update, whose write refuses them.
        t.assertEqual(ret, f'{t.update.entry}\n{t.update.path}')
        t.task.reopen.assert_not_called()

    def test_closed(t):
        t.task.selection.records = []
        # The task writes the reopen, so a second write here raises.
        reopen = Mock(spec=['path', 'entry'])
        reopen.path = Path('~/a-source-dir/another-list.md')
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
        t.assertEqual(ret, f'{reopen.entry}\n{reopen.path}')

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
        patches = ['Task', 'SourceLock', 'SuppliedAttributes']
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

        logged = complete_item(t.conf, t.now, selector='a selector')

        t.assertEqual(
            logged,
            '2026-08-08 | a-list | DONE | A parent > A child\n'
            '2026-08-08 | a-list | DONE | A parent',
        )

    def test_locked(t):
        steps = locked_steps(t.SourceLock, t.Task.from_config, t.task.complete)

        complete_item(t.conf, t.now, selector='a selector')

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'free'])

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
        patches = ['Task', 'SourceLock', 'SuppliedAttributes']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.Task.from_config.return_value = t.Task.return_value
        # The task writes the note, so a second write here raises.
        t.annotation = Mock(spec=['path', 'entry'])
        t.annotation.path = Path('~/a-source-dir/a-list.md')
        t.annotation.entry = '- [ ] A task title [ID:ab12cd]'
        t.annotate = t.Task.return_value.annotate
        t.annotate.return_value = t.annotation

        t.now = sentinel.now
        t.conf = sentinel.conf

    def test_locked(t):
        steps = locked_steps(t.SourceLock, t.Task.from_config, t.annotate)

        annotate_item(t.conf, t.now, selector='a selector', text='a note')

        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['source', 'lock', 'write', 'free'])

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
        written = annotate_item(
            t.conf,
            t.now,
            selector='a selector',
            text='a note',
        )

        t.assertEqual(written, f'{t.annotation.entry}\n{t.annotation.path}')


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
        t.backfill.lists = []

        t.now = Mock(spec=datetime)
        t.today = t.now.date.return_value
        t.conf = sentinel.conf

    def test_result(t):
        t.backfill.lists = [
            stamped('a-list.md', 2),
            stamped('another-list.md', 1),
        ]

        ret = backfill_items(t.conf, t.now)

        # A count per changed list, in name order.
        t.assertEqual(ret, 'a-list.md: stamped 2\nanother-list.md: stamped 1')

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

    def test_nothing_stamped(t):
        ret = backfill_items(t.conf, t.now)
        t.assertEqual(ret, 'nothing to backfill')


def locked_steps(source_lock: Mock, build: Mock, write: Mock) -> list[str]:
    """The steps of a write command, each added as its mock is called.

    `build` makes the source or the task, which reads the lists later.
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
    return steps


def stamped(name: str, count: int) -> Mock:
    """A list backfill: its file, and the tasks it stamps."""
    backfill = Mock(spec=['path', 'tasks'])
    backfill.path = Path(name)
    backfill.tasks = [sentinel.task] * count
    return backfill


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

        t.assertEqual(ret, 'initialized /a-source')
        t.source.initialize.assert_called_once_with()
        # Not `from_config`, which refuses a directory that is no source.
        t.TodoSource.assert_called_once_with(t.source_path.return_value)
        t.source_path.assert_called_once_with(sentinel.conf)

    def test_initialized_source(t):
        t.source.initialized = True

        ret = init_source(sentinel.conf)

        t.assertEqual(ret, '/a-source is already initialized')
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
