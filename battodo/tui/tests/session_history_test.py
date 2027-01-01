from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel

from ..session import Answer, History, RefusalError, Session

SRC = 'battodo.tui.session'


class SessionHistoryTests(TestCase):
    """Unit tests for battodo.tui.session.Session.history."""

    HistoryEvent: MagicMock
    get_history: MagicMock
    get_journal_warning: MagicMock
    get_list_warnings: MagicMock

    def setUp(t) -> None:
        for target in (
            'HistoryEvent',
            'get_history',
            'get_journal_warning',
            'get_list_warnings',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        current_time = t.enterContext(
            patch(f'{SRC}.current_time', autospec=True)
        )
        current_time.return_value = sentinel.now
        t.get_journal_warning.return_value = 'of the journal'
        t.get_list_warnings.return_value = []
        t.session = Session(sentinel.conf)

    def test_history(t) -> None:
        of_entry = t.HistoryEvent.of_entry
        warnings = ('of the journal',)

        with t.subTest('each event of the task'):
            t.get_history.return_value = a_history('A task')
            of_entry.side_effect = [sentinel.late, sentinel.early]

            ret = t.session.history('ab12cd')

            history = History('A task', (sentinel.late, sentinel.early))
            t.assertEqual(ret, Answer(history, warnings))
            t.assertEqual(
                of_entry.mock_calls,
                [call(sentinel.last_entry), call(sentinel.first_entry)],
            )
            t.get_history.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                selector='ab12cd',
                exact_id=True,
            )
            t.get_journal_warning.assert_called_once_with(
                sentinel.conf, call='get_history'
            )

        # A page reads the history later, where no error may rise.
        no_text = MagicMock(
            spec=['__str__'], **{'__str__.side_effect': ValueError('why')}
        )
        refused = Answer[History](None, warnings, 'why')
        for label, title, error in (
            ('a damaged event', 'A task', ValueError('why')),
            ('a title that has no text', no_text, None),
        ):
            with t.subTest(label):
                t.get_history.reset_mock()
                t.get_history.return_value = a_history(title)
                of_entry.side_effect = error
                ret = t.session.history('ab12cd')
                t.assertEqual(ret, refused)

        with t.subTest('a history with no title'):
            t.get_history.reset_mock()
            t.get_history.return_value = a_history(None)
            of_entry.side_effect = [sentinel.late, sentinel.early]

            ret = t.session.history('ab12cd')

            history = History('', (sentinel.late, sentinel.early))
            t.assertEqual(ret, Answer(history, warnings))

        no_history = Answer(History('', ()), warnings)
        for label, field, expected in (
            ('no history of the task', 'selector', no_history),
            ('no source', 'source_dir', refused),
        ):
            with t.subTest(label):
                t.get_history.reset_mock()
                t.get_history.side_effect = RefusalError('why', field=field)
                ret = t.session.history('ab12cd')
                t.assertEqual(ret, expected)


def a_history(title: Any) -> Mock:
    """A stand-in for a history that holds two entries, the last one first."""
    history = Mock(spec=['title', 'every_entry'], title=title)
    history.every_entry = [sentinel.last_entry, sentinel.first_entry]
    return history
