"""Tests of what the keys of a task give, without a running application."""

from typing import Any
from unittest import TestCase
from unittest.mock import Mock, PropertyMock, call, patch

from battodo.tui.models import TaskKey
from battodo.tui.page_message import (
    AddAsked,
    EditAsked,
    ManageAsked,
    NoteAsked,
    ReopenAsked,
    Request,
    Ticked,
)
from battodo.tui.session import Session
from battodo.tui.task_pane import TaskPane, _Reply
from battodo.tui.task_text import TaskText
from tests.pinned_keys import pin_keys, quick_tick

FORMS = (AddAsked, EditAsked, ManageAsked, NoteAsked)
SRC = 'battodo.tui.task_pane'


class TaskPaneTests(TestCase):
    """Unit tests for battodo.tui.task_pane.TaskPane."""

    page: Any
    line: Any
    text: Any
    new_Banner: Mock
    new_HistoryPane: Mock

    def setUp(t) -> None:
        pin_keys(t)
        # An open task, and an open subtask that the user chose.
        t.page = Mock(
            spec=['addition', 'annotation', 'edit', 'managing', 'outline'],
            addition=change(),
            annotation=change(),
            banner='',
            edit=change(),
            outline=('a line',),
        )
        t.page.managing.return_value = change()
        t.line = Mock(
            spec=['managing'],
            annotation=change(),
            closing=change(),
            edit=change(),
            edit_refusal='',
            is_open=True,
            manage_refusal='',
            note_refusal='',
            refusal='',
            reopening=None,
            task_id='st01ab',
        )
        t.text = Mock(spec=TaskText, is_cursor_seen=True, subtask=t.line)
        t.text.is_chosen.return_value = True
        for name, value in (
            ('TaskPage', t.page),
            ('TaskText', t.text),
            ('HistoryPane', None),
            ('Banner', None),
        ):
            mock = t.enterContext(patch(f'{SRC}.{name}', autospec=True))
            if value:
                mock.return_value = value
            setattr(t, f'new_{name}', mock)
        t.banner = t.new_Banner.return_value
        t.session = Mock(spec=Session, notices=(), today='2026-01-02')
        t.key = Mock(spec=TaskKey, task_id='ab12cd')
        t.pane = TaskPane(t.session, t.key)

    def reply(t, row: str) -> _Reply:
        """What the key of `row` gives."""
        action = t.pane.actions[row]
        assert not isinstance(action, str)
        return action()

    def hint(t) -> str:
        """The last text of the banner, or '' for none."""
        shown = t.banner.show.call_args
        return shown.args[0] if shown else ''

    def test_actions(t) -> None:
        page, line = t.page, t.line
        close = page.managing.return_value
        close_step = line.managing.return_value
        for row, expected in (
            ('add', Request(AddAsked, page.addition)),
            ('edit', Request(EditAsked, page.edit)),
            ('note', Request(NoteAsked, page.annotation)),
            ('done', Request(ManageAsked, close)),
            ('scratch', Request(ManageAsked, close)),
            ('edit_subtask', Request(EditAsked, line.edit)),
            ('note_subtask', Request(NoteAsked, line.annotation)),
            ('manage_subtask', Request(ManageAsked, close_step)),
            ('tick', Request(ManageAsked, close_step)),
            ('update', Request(ManageAsked, close_step)),
        ):
            with t.subTest(row):
                ret = t.reply(row)
                t.assertEqual(ret, expected)

        with t.subTest('the outcome that the form shows first'):
            ret = page.managing.call_args_list
            t.assertEqual(
                ret,
                [call('done', '2026-01-02'), call('scratched', '2026-01-02')],
            )

        with t.subTest('the outcome of a subtask, in the order of the keys'):
            outcomes = [each.args[0] for each in line.managing.call_args_list]
            t.assertEqual(outcomes, ['done', 'done', 'open'])

    def test_forms(t) -> None:
        quick_tick(t)
        rows = [
            row
            for row, action in t.pane.actions.items()
                if not isinstance(action, str)
        ]  # fmt: skip
        replies = {row: t.reply(row) for row in rows}

        ret = {
            row
            for row, reply in replies.items()
                if isinstance(reply, Request) and reply.asked in FORMS
        }  # fmt: skip

        t.assertEqual(ret, set(t.pane.forms))

    def test__request(t) -> None:
        for row, holder, name in (
            ('add', t.page.addition, 'refusal'),
            ('edit', t.page.edit, 'refusal'),
            ('note', t.page.annotation, 'refusal'),
            ('done', t.page.managing.return_value, 'refusal'),
            ('edit_subtask', t.line, 'edit_refusal'),
            ('note_subtask', t.line, 'note_refusal'),
            ('manage_subtask', t.line, 'manage_refusal'),
            ('update', t.line, 'manage_refusal'),
        ):
            with t.subTest(row):
                setattr(holder, name, f'no {row}')

                ret = t.reply(row)

                t.assertEqual((ret, t.hint()), ('', f'no {row}'))

    def test__chosen_subtask(t) -> None:
        t.text.is_chosen.return_value = False
        for row, key in (
            ('edit_subtask', 'E'),
            ('note_subtask', 'N'),
            ('manage_subtask', 'D'),
            ('update', 'enter'),
            ('history_subtask', 'I'),
            ('tick', 'space'),
        ):
            with t.subTest(row):
                t.text.reset_mock()

                ret = t.reply(row)

                t.assertEqual(ret, '')
                t.assertEqual(
                    t.hint(),
                    'the list changed, and the cursor stands on another '
                    f'subtask: look at it, then press {key} again.',
                )
                t.text.choose_cursor.assert_called_once_with()
                t.text.reveal_cursor.assert_called_once_with()

        t.text.subtask, t.page.outline = None, ()
        for row, expected in (
            (
                'edit_subtask',
                (
                    'this task has no subtask to change: press e to change '
                    'the task itself'
                ),
            ),
            (
                'note_subtask',
                (
                    'this task has no subtask: press n to add a note to the '
                    'task itself'
                ),
            ),
            (
                'manage_subtask',
                'this task has no subtask: press d to manage the task itself',
            ),
            (
                'history_subtask',
                (
                    'this task has no subtask: press i to open the history of '
                    'the task itself'
                ),
            ),
        ):
            with t.subTest(row):
                ret = t.reply(row)
                t.assertEqual(ret, expected)

        with t.subTest('the key of a tick'):
            ret = t.reply('tick')
            t.assertEqual(
                ret, Request(ManageAsked, t.page.managing.return_value)
            )

    def test__update(t) -> None:
        t.text.subtask = None
        with t.subTest('a task without a subtask'):
            t.page.outline = ()

            ret = t.reply('update')

            managing = t.page.managing
            t.assertEqual(ret, Request(ManageAsked, managing.return_value))
            managing.assert_called_once_with('open', '2026-01-02')

        with t.subTest('a subtask that the text does not show yet'):
            t.page.outline = ('a line',)
            ret = t.reply('update')
            t.assertEqual(ret, '')

    def test__of_task(t) -> None:
        t.text.subtask = None
        t.page.addition = t.page.edit = t.page.annotation = None
        t.page.managing.return_value = None
        for row in t.pane.forms:
            with t.subTest(row):
                ret = t.reply(row)
                t.assertEqual(ret, '')
        t.banner.show.assert_not_called()

    def test__history(t) -> None:
        new_pane = t.new_HistoryPane
        for row, task_id, is_subtask in (
            ('history', 'ab12cd', False),
            ('history_subtask', 'st01ab', True),
        ):
            with t.subTest(row):
                new_pane.reset_mock()

                ret = t.reply(row)

                t.assertIs(ret, new_pane.return_value)
                new_pane.assert_called_once_with(
                    t.session, task_id, is_subtask=is_subtask
                )

        with t.subTest('a task without an id'):
            t.key.task_id = None

            ret = t.reply('history')

            t.assertEqual(
                ret,
                'This task has no id, so the journal holds no history of it.',
            )

        with t.subTest('a subtask without an id'):
            t.line.task_id = None

            ret = t.reply('history_subtask')

            t.assertEqual(
                ret,
                'This subtask has no id, so the journal holds no history of '
                'it.',
            )

    @patch(f'{SRC}.TaskPane.call_after_refresh', autospec=True)
    def test__tick(t, call_after_refresh: Mock) -> None:
        quick_tick(t)
        with t.subTest('an open subtask'):
            ret = t.reply('tick')
            t.assertEqual(ret, Request(Ticked, t.line.closing))

        with t.subTest('a subtask that takes no tick'):
            t.line.refusal = 'no tick'
            ret = t.reply('tick')
            t.assertEqual((ret, t.hint()), ('', 'no tick'))

        with t.subTest('a ticked subtask'):
            t.line.reopening = change()
            ret = t.reply('tick')
            t.assertEqual(ret, Request(ReopenAsked, t.line.reopening))

        with t.subTest('a cursor that the user cannot see'):
            t.text.is_cursor_seen = False

            ret = t.reply('tick')

            t.assertEqual(ret, '')
            t.text.reveal_cursor.assert_called_once_with()
            call_after_refresh.assert_called_once_with(
                t.pane, t.pane._explain_tall_line
            )

    def test_opens_form(t) -> None:
        for label, line, outline, expected in (
            ('an open subtask', t.line, ('a line',), True),
            ('a task without a subtask', None, (), True),
            (
                'a subtask that the text does not show',
                None,
                ('a line',),
                False,
            ),
        ):
            with t.subTest(label):
                t.text.subtask = line
                t.page.outline = outline

                ret = t.pane.opens_form

                t.assertIs(ret, expected)

    @patch(f'{SRC}.TaskPane.screen', new_callable=PropertyMock)
    @patch(f'{SRC}.TaskPane.is_attached', new_callable=PropertyMock)
    def test__explain_tall_line(t, is_attached: Mock, screen: Mock) -> None:
        tall_line = (
            'the screen has no room for the whole line of this subtask, so '
            'the space key does not tick it: make the window larger.'
        )
        for label, attached, active, tall, expected in (
            ('the highest page', True, True, True, tall_line),
            ('a line that fits', True, True, False, ''),
            ('a page below another one', True, False, True, ''),
            ('a page that is closed', False, False, True, ''),
        ):
            with t.subTest(label):
                t.banner.reset_mock()
                is_attached.return_value = attached
                screen.return_value.is_active = active
                screen.side_effect = None if attached else LookupError
                t.text.is_cursor_tall = tall

                t.pane._explain_tall_line()

                ret = t.hint()
                t.assertEqual(ret, expected)

    def test_tick_refusal(t) -> None:
        with t.subTest('the key opens a form'):
            ret = t.pane.tick_refusal(after_text=True)
            t.assertEqual(ret, '')

        quick_tick(t)
        for after_text, expected in (
            (True, 'Wait 2 seconds without a key, then press space again.'),
            (
                False,
                'Press space a second time, after 1 second without a key.',
            ),
        ):
            with t.subTest(after_text=after_text):
                ret = t.pane.tick_refusal(after_text=after_text)
                t.assertEqual(ret, expected)


def change() -> Mock:
    """A change of a task that has no reason against it."""
    return Mock(spec=['refusal'], refusal='')
