from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch, sentinel

from ..lib import (
    BackfillReceipt,
    SourceReceipt,
    backfill_items,
    get_manual,
    init_source,
)
from .lib_test import locked_steps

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


class BackfillItemsTests(TestCase):
    """Unit tests for battodo.lib.backfill_items."""

    def setUp(t):
        patches = ['Author', 'Backfill', 'SourceLock', 'TodoSource']
        for target in patches:
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.author = t.Author.from_config.return_value = sentinel.author
        t.source = sentinel.source
        t.TodoSource.from_config.return_value = t.source
        t.backfill = t.Backfill.return_value
        t.backfill.stamped = {'a-list.md': 2}
        t.backfill.warnings = ('a warning',)

        t.now = Mock(spec=datetime)
        t.today = t.now.date.return_value
        t.conf = sentinel.conf

    def test_result(t):
        ret = backfill_items(t.conf, t.now, front_end='cli')
        t.assertEqual(ret, BackfillReceipt({'a-list.md': 2}, ('a warning',)))

    def test_forwarded(t):
        backfill_items(t.conf, t.now, front_end='cli')
        t.TodoSource.from_config.assert_called_once_with(t.conf)
        t.Backfill.assert_called_once_with(t.source, t.today)

    def test_locked(t):
        steps = locked_steps(
            t.Author,
            t.SourceLock,
            t.TodoSource.from_config,
            t.backfill.write,
        )

        backfill_items(t.conf, t.now, front_end='cli')

        t.Author.from_config.assert_called_once_with(t.conf, 'cli')
        t.SourceLock.from_config.assert_called_once_with(t.conf)
        t.assertEqual(steps, ['author', 'source', 'lock', 'write', 'free'])

    def test_written(t):
        backfill_items(t.conf, t.now, front_end='cli')
        t.backfill.write.assert_called_once_with(t.author)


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
