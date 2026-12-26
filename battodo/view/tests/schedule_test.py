from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch, sentinel

from ..schedule import (
    RefusalError,
    Schedule,
    Window,
    parse_window,
    parse_windows,
)

SRC = 'battodo.view.schedule'


class ScheduleTests(TestCase):
    """Unit tests for battodo.view.schedule.Schedule."""

    def setUp(t) -> None:
        # A Wednesday, the third day of the week. It is Thursday in UTC.
        zone = timezone(timedelta(hours=-7))
        t.s = Schedule(
            datetime(2026, 8, 5, 20, 30, tzinfo=zone),
            windows='some-windows',
            always_active='',
        )

    @patch.object(Schedule, '_in_window', new_callable=PropertyMock)
    def test_active(t, in_window: PropertyMock) -> None:
        with t.subTest('a category with a window that holds now is active'):
            in_window.return_value = {'a-list'}
            ret = t.s.active
            t.assertEqual(ret, {'a-list'})

        with t.subTest('an always-open name is active beside it'):
            in_window.reset_mock()
            in_window.return_value = {'a-list'}
            t.s._raw_always_active = 'another-list'

            ret = t.s.active

            t.assertEqual(ret, {'a-list', 'another-list'})

    def test__always_open(t) -> None:
        with t.subTest('an empty text names no category'):
            ret = t.s._always_open
            t.assertEqual(ret, set())

        with t.subTest('each name of the list, spaces and empties aside'):
            t.s._raw_always_active = ' a-list,another-list , '
            ret = t.s._always_open
            t.assertEqual(ret, {'a-list', 'another-list'})

    def test__in_window(t) -> None:
        now, later = Window(2, 2, 20, 21), Window(3, 6, 20, 21)
        cases: dict[str, tuple[list[Window], set[str]]] = {
            'a window that holds now opens its category': ([now], {'a-list'}),
            'one of several windows is enough': ([later, now], {'a-list'}),
            'a window of later days does not open it': ([later], set()),
        }

        for name, (windows, expected) in cases.items():
            with t.subTest(name):
                t.s._windows = {'a-list': windows}
                ret = t.s._in_window
                t.assertEqual(ret, expected)

    @patch(f'{SRC}.parse_windows', autospec=True)
    def test__windows(t, parse_windows: MagicMock) -> None:
        # Two reads: the text is decoded once.
        ret = t.s._windows
        t.assertIs(ret, parse_windows.return_value)

        again = t.s._windows
        t.assertIs(again, ret)
        parse_windows.assert_called_once_with('some-windows')

    def test__day(t) -> None:
        ret = t.s._day
        t.assertEqual(ret, 2)

    def test__hour(t) -> None:
        ret = t.s._hour
        t.assertEqual(ret, 20)

    @patch.object(Schedule, 'active', new_callable=PropertyMock)
    def test_shuts(t, active: PropertyMock) -> None:
        active.return_value = {'an-active-list'}
        t.s._windows = {
            'an-active-list': [sentinel.window],
            'a-shut-list': [sentinel.window],
        }
        cases = {
            'a category outside its windows is shut': ('a-shut-list', True),
            'an active category is not shut': ('an-active-list', False),
            'a category with no window is not shut': ('another-list', False),
        }

        for name, (category, expected) in cases.items():
            with t.subTest(name):
                ret = t.s.shuts(category)
                t.assertEqual(ret, expected)


class ParseWindowsTests(TestCase):
    """Unit tests for battodo.view.schedule.parse_windows."""

    def test_schedule(t) -> None:
        cases = {
            'an empty text schedules nothing': ('', {}),
            'and so does one of spaces alone': ('  ', {}),
            'one category, one window': (
                'a-list=mon-fri 9-17',
                {'a-list': [Window(0, 4, 9, 17)]},
            ),
            'spaces around the separators are read past': (
                ' a-list = mon 9-10 , tue 11-12 ; another-list=sat-sun 10-20',
                {
                    'a-list': [Window(0, 0, 9, 10), Window(1, 1, 11, 12)],
                    'another-list': [Window(5, 6, 10, 20)],
                },
            ),
        }

        for name, (text, expected) in cases.items():
            with t.subTest(name):
                ret = parse_windows(text)
                t.assertEqual(ret, expected)

    def test_refused(t) -> None:
        cases = {
            'an entry with no window': (
                'a-list',
                (
                    'a view.windows entry must read <category>=<window>: '
                    "'a-list'"
                ),
            ),
            'an entry with no category': (
                '=mon 9-10',
                (
                    'a view.windows entry must read <category>=<window>: '
                    "'=mon 9-10'"
                ),
            ),
            'an entry with nothing after the mark': (
                'a-list=',
                (
                    'a view.windows entry must read <category>=<window>: '
                    "'a-list='"
                ),
            ),
            'an empty entry after the last separator': (
                'a-list=mon 9-10;',
                "a view.windows entry must read <category>=<window>: ''",
            ),
            'a category named twice': (
                'a-list=mon 9-10; a-list=tue 9-10',
                "view.windows names a category twice: 'a-list'",
            ),
            'a second mark belongs to the windows': (
                'a-list=mon 9-10=x',
                (
                    'a view.windows window must read <days> <start>-<end>: '
                    "'mon 9-10=x'"
                ),
            ),
            'a window that does not read': (
                'a-list=someday 9-10',
                (
                    'a view.windows window must read <days> <start>-<end>: '
                    "'someday 9-10'"
                ),
            ),
        }

        for name, (text, message) in cases.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    parse_windows(text)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'view.windows')


class ParseWindowTests(TestCase):
    """Unit tests for battodo.view.schedule.parse_window."""

    def test_window(t) -> None:
        cases = {
            'one day': ('mon 9-17', Window(0, 0, 9, 17)),
            'a run of days, in any case': (
                'MON-Fri 9-17',
                Window(0, 4, 9, 17),
            ),
            'spaces around the separators': (
                ' sat - sun  10 - 20 ',
                Window(5, 6, 10, 20),
            ),
            'the whole of one day': ('sun 0-24', Window(6, 6, 0, 24)),
        }

        for name, (text, expected) in cases.items():
            with t.subTest(name):
                ret = parse_window(text)
                t.assertEqual(ret, expected)

    def test_refused(t) -> None:
        cases = {
            'a day the week does not have': 'someday 9-10',
            'no hours': 'mon',
            'no end hour': 'mon 9',
            'text after the hours': 'mon 9-10 later',
            'no space between the days and the hours': 'mon9-10',
            'days that run backwards': 'fri-mon 9-17',
            'hours that run past midnight': 'mon 22-2',
            'an empty span of hours': 'mon 9-9',
            'an hour past the end of the day': 'mon 0-25',
        }

        for name, text in cases.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    parse_window(text)

                t.assertEqual(
                    str(caught.exception),
                    'a view.windows window must read <days> <start>-<end>: '
                    f'{text!r}',
                )
                t.assertEqual(caught.exception.field, 'view.windows')


class WindowTests(TestCase):
    """Unit tests for battodo.view.schedule.Window."""

    def setUp(t) -> None:
        t.w = Window(0, 4, 9, 17)

    def test_holds(t) -> None:
        cases = {
            'its first day at its first hour': (0, 9, True),
            'its last day at its last hour': (4, 16, True),
            'the end hour is past the window': (0, 17, False),
            'an hour before it opens': (0, 8, False),
            'a day after its last': (5, 10, False),
        }

        for name, (day, hour, expected) in cases.items():
            with t.subTest(name):
                ret = t.w.holds(day, hour)
                t.assertEqual(ret, expected)
