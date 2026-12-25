from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, patch, sentinel

from ...refusal import RefusalError
from ..session import Answer, Note, Session

SRC = 'battodo.tui.session'


class SessionTests(TestCase):
    """Unit tests for battodo.tui.session.Session."""

    def setUp(t) -> None:
        t.session = Session(sentinel.conf)

    @patch(f'{SRC}.source_path', autospec=True)
    def test_source_dir(t, source_path: MagicMock) -> None:
        configured = Mock(spec=Path)
        source_path.return_value = configured

        ret = t.session.source_dir

        source_path.assert_called_once_with(sentinel.conf)
        expanded = configured.expanduser.return_value
        t.assertIs(ret, expanded.resolve.return_value)


class SessionReadTests(TestCase):
    """Unit tests for the reads of battodo.tui.session.Session."""

    current_time: MagicMock
    get_history: MagicMock
    get_journal_warning: MagicMock
    get_list_warnings: MagicMock
    get_view: MagicMock

    def setUp(t) -> None:
        for target in (
            'current_time',
            'get_history',
            'get_journal_warning',
            'get_list_warnings',
            'get_view',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.current_time.return_value = sentinel.now
        t.get_journal_warning.return_value = None
        t.get_list_warnings.return_value = []
        t.session = Session(sentinel.conf)

    def test_view(t) -> None:
        selection = Mock(spec=['every_category'], every_category=[])
        t.get_view.return_value = selection

        with t.subTest('one read serves every reader'):
            ret = (t.session.view, t.session.view)

            t.assertEqual(ret, (Answer(selection), Answer(selection)))
            t.get_view.assert_called_once_with(
                sentinel.conf, sentinel.now, show_all=False
            )
            t.get_list_warnings.assert_called_once_with(
                sentinel.conf, call='get_view'
            )

        with t.subTest('an error in a list that the view leaves out'):
            t.session.__dict__.pop('view', None)
            category = MagicMock(spec=['rows'])
            type(category).rows = PropertyMock(side_effect=ValueError('why'))
            selection.every_category = [category]

            answer = t.session.view

            t.assertEqual(answer, Answer(None, (), 'why'))

    def test_read_again(t) -> None:
        selection = Mock(spec=['every_category'], every_category=[])
        t.get_view.return_value = selection
        for label, state in (
            ('before the first read', {}),
            ('after a read', {'view': sentinel.old_view}),
        ):
            with t.subTest(label):
                t.session.__dict__.pop('view', None)
                t.session.__dict__.update(state)

                t.session.read_again()
                ret = t.session.view

                t.assertEqual(ret, Answer(selection))

    def test_notes(t) -> None:
        history = Mock(spec=['entries'])
        history.entries = [
            entry(9, {'note': 'A later note', 'place': 'Here'}),
            entry(8, {'place': 'Here'}),
            entry(7, {'note': 'A note'}),
        ]
        t.get_history.return_value = history

        with t.subTest('each note of the task'):
            ret = t.session.notes('ab12cd')

            notes = (
                Note(date(2026, 8, 9), 'A later note'),
                Note(date(2026, 8, 7), 'A note'),
            )
            t.assertEqual(ret, Answer(notes))
            t.get_history.assert_called_once_with(
                sentinel.conf,
                sentinel.now,
                selector='ab12cd',
                exact_id=True,
            )
            t.get_journal_warning.assert_called_once_with(
                sentinel.conf, call='get_history'
            )

        with t.subTest('a damaged record holds a number'):
            history.entries = [entry(9, {'note': 5})]
            ret = t.session.notes('ab12cd')
            t.assertEqual(ret, Answer((Note(date(2026, 8, 9), '5'),)))

        for label, field, expected in (
            ('no history of the task', 'selector', Answer(())),
            ('no source', 'source_dir', Answer(None, (), 'why')),
        ):
            with t.subTest(label):
                t.get_history.side_effect = RefusalError('why', field=field)
                ret = t.session.notes('ab12cd')
                t.assertEqual(ret, expected)

        for label, task_id in (('no id', None), ('an empty id', '')):
            with t.subTest(label):
                t.get_history.reset_mock()

                ret = t.session.notes(task_id)

                t.assertEqual(ret, Answer(()))
                t.get_history.assert_not_called()

    def test__answer(t) -> None:
        read = Mock(spec=['__call__'], return_value=sentinel.value)

        with t.subTest('no warning'):
            ret = t.session._answer('get_view', read)

            t.assertEqual(ret, Answer(sentinel.value, (), None))
            read.assert_called_once_with(sentinel.now)
            t.current_time.assert_called_once_with(sentinel.conf)
            t.get_journal_warning.assert_called_once_with(
                sentinel.conf, call='get_view'
            )
            t.get_list_warnings.assert_called_once_with(
                sentinel.conf, call='get_view'
            )

        t.get_journal_warning.return_value = 'of the journal'
        t.get_list_warnings.return_value = ['of a list', 'of another']
        warnings = ('of the journal', 'of a list', 'of another')
        with t.subTest('the warning on the journal comes first'):
            ret = t.session._answer('get_view', read)
            t.assertEqual(ret, Answer(sentinel.value, warnings, None))

        for label, error, refusal in (
            ('an error with a text', OSError('why'), 'why'),
            ('an error without a text', KeyError(), 'KeyError'),
        ):
            with t.subTest(label):
                read.side_effect = error
                ret = t.session._answer('get_view', read)
                t.assertEqual(ret, Answer(None, warnings, refusal))

        with t.subTest('an unknown time zone'):
            t.current_time.side_effect = ValueError('a zone')
            ret = t.session._answer('get_view', read)
            t.assertEqual(ret, Answer(None, warnings, 'a zone'))

        with t.subTest('no source'):
            t.get_list_warnings.side_effect = ValueError('a source')
            ret = t.session._answer('get_view', read)
            t.assertEqual(ret, Answer(None, (), 'a source'))


def entry(day: int, attrs: dict[str, object]) -> Mock:
    """An entry of a history, on a day of August 2026."""
    return Mock(spec=['day', 'attrs'], day=date(2026, 8, day), attrs=attrs)
