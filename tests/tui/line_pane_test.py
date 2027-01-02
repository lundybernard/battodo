"""Tests of what the keys of a page of lines give, without an application."""

from typing import Any
from unittest import TestCase
from unittest.mock import Mock, call, patch

from battodo.tui.line_pane import HomePane, ListPane, _Reply
from battodo.tui.models import ListLine, TaskKey, TaskLine
from battodo.tui.outcome import Outcome
from battodo.tui.page_message import AddAsked, ManageAsked, Request
from battodo.tui.session import Session
from battodo.tui.tests.pinned_labels import pin_labels
from tests.pinned_keys import pin_keys

SRC = 'battodo.tui.line_pane'
KEY = TaskKey('a-list', 'ab12cd', None, 0)
TASK_LINE = TaskLine(('a cell',), ('',), KEY)
LIST_LINE = ListLine('Another list', 'another-list', True)
NO_LINE = 'No list or task is under the cursor.'
TASK_FIRST = 'Put the cursor on a task first.'


class LinePanesTests(TestCase):
    """Unit tests for battodo.tui.line_pane.HomePane and ListPane."""

    new_Addition: Mock
    new_Banner: Mock
    new_HomePage: Mock
    new_LineList: Mock
    new_ListPage: Mock
    new_Static: Mock
    new_TaskPage: Mock
    new_TaskPane: Mock

    def setUp(t) -> None:
        pin_keys(t)
        pin_labels(t)
        for name in (
            'Addition',
            'Banner',
            'HomePage',
            'LineList',
            'ListPage',
            'Static',
            'TaskPage',
            'TaskPane',
        ):
            mock = t.enterContext(patch(f'{SRC}.{name}', autospec=True))
            setattr(t, f'new_{name}', mock)
        for new_page in (t.new_HomePage, t.new_ListPage):
            page = new_page.return_value
            page.banner, page.note, page.lines = '', '', (TASK_LINE,)
            page.heading = 'a heading'
        t.lines = t.new_LineList.return_value
        t.lines.line = TASK_LINE
        t.managing: Any = Mock(spec=['refusal'], refusal='')
        t.task_page = t.new_TaskPage.return_value
        t.task_page.managing.return_value = t.managing
        t.session = Mock(spec=Session, notices=(), today='2026-01-02')
        t.home = HomePane(t.session)
        t.list = ListPane(t.session, 'the-list')
        t.panes = (t.home, t.list)

    def hint(t) -> str:
        """The last text of the banner, or '' for none."""
        shown = t.new_Banner.return_value.show.call_args
        return shown.args[0] if shown else ''

    def test__manage(t) -> None:
        for pane in t.panes:
            for row, outcome in (
                ('tick', 'done'),
                ('done', 'done'),
                ('scratch', 'scratched'),
            ):
                with t.subTest(pane.kind, row=row):
                    t.task_page.managing.reset_mock()

                    ret = reply(pane, row)

                    t.assertEqual(ret, Request(ManageAsked, t.managing))
                    t.task_page.managing.assert_called_once_with(
                        outcome, '2026-01-02'
                    )
                    t.assertIs(t.new_TaskPage.call_args.args[1], KEY)

            for label, line in (('a list', LIST_LINE), ('no line', None)):
                with t.subTest(pane.kind, under_the_cursor=label):
                    t.new_TaskPage.reset_mock()
                    t.lines.line = line

                    ret = reply(pane, 'done')

                    t.assertEqual(ret, TASK_FIRST)
                    t.new_TaskPage.assert_not_called()

            with t.subTest(pane.kind, label='a refusal'):
                t.new_Banner.reset_mock()
                t.lines.line = TASK_LINE
                t.managing.refusal = 'a refusal'

                ret = reply(pane, 'done')

                t.assertEqual((ret, t.hint()), ('', 'a refusal'))
                t.managing.refusal = ''

        with t.subTest('a task that is gone'):
            t.lines.line = TASK_LINE
            t.task_page.managing.return_value = None

            ret = reply(t.home, 'done')

            t.assertEqual(ret, '')

    def test_add(t) -> None:
        for label, pane, line, expected in (
            ('the list of the cursor', t.home, TASK_LINE, 'a-list'),
            ('a line of a list', t.home, LIST_LINE, 'another-list'),
            ('the list of the page', t.list, TASK_LINE, 'the-list'),
            ('its page without a line', t.list, None, 'the-list'),
        ):
            with t.subTest(label):
                t.new_Addition.reset_mock()
                t.lines.line = line

                ret = reply(pane, 'add')

                addition = t.new_Addition.return_value
                t.assertEqual(ret, Request(AddAsked, addition))
                t.new_Addition.assert_called_once_with(expected)

        with t.subTest('home without a line'):
            t.lines.line = None
            ret = reply(t.home, 'add')
            t.assertEqual(ret, NO_LINE)

    def test_opened(t) -> None:
        for pane in t.panes:
            with t.subTest(pane.kind, opened='a list'):
                t.new_ListPage.reset_mock()

                ret = pane.opened(LIST_LINE)

                assert isinstance(ret, ListPane)
                ret.show()
                t.new_ListPage.assert_called_once_with(
                    t.session.view, 'another-list'
                )

            with t.subTest(pane.kind, opened='a task'):
                t.new_TaskPane.reset_mock()

                ret = pane.opened(TASK_LINE)

                t.assertIs(ret, t.new_TaskPane.return_value)
                t.new_TaskPane.assert_called_once_with(t.session, KEY)

            for label, line, expected in (
                ('no line', None, NO_LINE),
                ('no line, and the page has one by now', TASK_LINE, ''),
            ):
                with t.subTest(pane.kind, opened=label):
                    t.lines.line = line
                    ret = pane.opened(None)
                    t.assertEqual(ret, expected)

    def test_updated(t) -> None:
        for pane in t.panes:
            with t.subTest(pane.kind, updated='a task'):
                t.task_page.managing.reset_mock()
                # The list can show other lines before the message arrives.
                t.lines.line = LIST_LINE

                ret = pane.updated(TASK_LINE)

                t.assertEqual(ret, Request(ManageAsked, t.managing))
                t.task_page.managing.assert_called_once_with(
                    'open', '2026-01-02'
                )
                t.assertIs(t.new_TaskPage.call_args.args[1], KEY)

            with t.subTest(pane.kind, updated='a list'):
                ret = pane.updated(LIST_LINE)
                t.assertIsInstance(ret, ListPane)

            with t.subTest(pane.kind, updated='no line'):
                t.lines.line = None
                ret = pane.updated(None)
                t.assertEqual(ret, NO_LINE)

    def test_every_list(t) -> None:
        for every_list, line in (
            (True, 'Every list shows.'),
            (False, 'The usual lists show again.'),
        ):
            with t.subTest(every_list=every_list):
                t.new_HomePage.reset_mock()
                t.home._every_list = not every_list

                ret = reply(t.home, 'every_list')

                t.assertEqual(ret, line)
                t.new_HomePage.assert_called_once_with(
                    t.session.view, every_list=every_list
                )

        with t.subTest('a refused read'):
            t.new_HomePage.reset_mock()
            t.home._every_list = False
            t.session.view.value = None

            ret = reply(t.home, 'every_list')

            t.assertEqual(ret, '')
            t.new_HomePage.assert_called_once_with(
                t.session.view, every_list=True
            )

    def test_how_to_quit(t) -> None:
        ret = reply(t.home, 'how_to_quit')
        t.assertEqual(ret, 'Press ctrl+q to quit, or type :q.')

    def test_forms(t) -> None:
        for pane in t.panes:
            with t.subTest(pane.kind):
                rows = [
                    row
                    for row, action in pane.actions.items()
                        if not isinstance(action, str)
                ]  # fmt: skip
                replies = {row: reply(pane, row) for row in rows}

                ret = {
                    row
                    for row, each in replies.items()
                        if isinstance(each, Request)
                        and each.asked is ManageAsked
                }  # fmt: skip

                # The list of the page gives the line to the key of an update.
                t.assertEqual({*ret, 'update'}, set(pane.forms))

            for label, line in (('a list', LIST_LINE), ('no line', None)):
                with t.subTest(pane.kind, under_the_cursor=label):
                    t.lines.line = line

                    forms = pane.forms

                    t.assertNotIn('update', forms)
                    t.lines.line = TASK_LINE

    def test_show(t) -> None:
        static = t.new_Static.return_value
        for pane in t.panes:
            for note in ('a note', ''):
                with t.subTest(pane.kind, note=note):
                    static.reset_mock()
                    t.lines.reset_mock()
                    t.session.notices = ('a notice',)
                    for new_page in (t.new_HomePage, t.new_ListPage):
                        new_page.return_value.note = note

                    pane.show()

                    texts = [
                        each.args[0].plain
                        for each in static.update.call_args_list
                    ]
                    t.assertEqual(texts, ['a heading', note])
                    t.assertIs(static.display, bool(note))
                    t.assertEqual(t.hint(), 'a notice')
                    t.lines.show.assert_called_once_with((TASK_LINE,))

    def test_tell(t) -> None:
        for pane in t.panes:
            with t.subTest(pane.kind):
                t.new_Banner.reset_mock()
                pane.tell('a hint')
                t.assertEqual(t.hint(), 'a hint')

    def test_drop_hint(t) -> None:
        for pane in t.panes:
            with t.subTest(pane.kind):
                t.lines.reset_mock()
                pane._table._hints = ('a hint',)

                # Without a hint, the widgets keep what they show.
                pane.drop_hint()
                pane.drop_hint()

                t.assertEqual(t.hint(), '')
                t.lines.show.assert_called_once_with((TASK_LINE,))

    def test_follow(t) -> None:
        for pane in t.panes:
            for written, expected in (
                (True, [call.show((TASK_LINE,)), call.point('cd34ef')]),
                (False, []),
            ):
                with t.subTest(pane.kind, written=written):
                    outcome = Outcome(written, 'a-list', (), task_id='cd34ef')
                    t.lines.reset_mock()

                    pane.follow(outcome)

                    t.assertEqual(t.lines.mock_calls, expected)


def reply(pane: HomePane | ListPane, row: str) -> _Reply:
    """What the key of `row` gives."""
    action = pane.actions[row]
    assert not isinstance(action, str)
    return action()
