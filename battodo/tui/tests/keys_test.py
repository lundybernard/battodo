from math import inf
from unittest import TestCase
from unittest.mock import patch

from ..keys import FormKeys, Press, Role, TickKeys

AFTER_BREAK = Role.PASS_AFTER_BREAK
# The key table of these tests. Each `f` key stands in no shipped row, so a
# guard that does not read the table fails on it.
KEYS = {
    'down': ('j', 'down', 'f1'),
    'up': ('k', 'up', 'f2'),
    'first': ('g', 'home', 'f3'),
    'last': ('G', 'end', 'f4'),
    'tick': ('space', 'f5'),
    'save': ('ctrl+s', 'f7'),
    'leave': ('escape', 'f8'),
    'edit_line': ('enter', 'f9'),
    'edit_line_key': ('e', 'f10'),
    'end_line': ('enter', 'f6'),
    'end_edit': ('escape', 'f11'),
    'undo': ('u', 'f12'),
    'redo': ('ctrl+r', 'f13'),
}


def use_keys(t: TestCase) -> None:
    """Take the key of each action from `KEYS`, for a test."""
    t.enterContext(
        patch(
            'battodo.tui.keys.names',
            autospec=True,
            side_effect=lambda *rows: tuple(
                name for row in rows for name in KEYS[row]
            ),
        )
    )


class FormKeysTests(TestCase):
    """Unit tests for battodo.tui.keys.FormKeys."""

    def setUp(t) -> None:
        use_keys(t)
        t.keys = FormKeys()

    def test_wait(t) -> None:
        ret = t.keys.wait
        t.assertEqual(ret, 0.05)

    def test_ends_wait(t) -> None:
        for label, last, time, expected in (
            ('a key in the wait', 0.0, 0.031, False),
            ('a key at its end', 0.0, 0.05, True),
            ('a key after it', 0.0, 0.0625, True),
            ('no key before', -inf, 0.0, True),
        ):
            with t.subTest(label):
                t.keys._last_time = last

                ret = t.keys.ends_wait(time)

                t.assertIs(ret, expected)

    def test_role(t) -> None:
        with t.subTest('the first key'):
            ret = t.keys.role('enter', 5.0)
            t.assertIs(ret, Role.END)

        # The last key was at the time 0.0, and 0.05 is the end of the wait.
        for label, last, name, time, expected in (
            ('a letter', 'b', 'a', 0.0, Role.PASS),
            ('a letter in the wait', 'enter', 'a', 0.04, AFTER_BREAK),
            ('a tab in the wait', 'enter', 'tab', 0.04, AFTER_BREAK),
            ('a letter after the wait', 'enter', 'a', 0.05, Role.PASS),
            ('an Enter right after a letter', 'a', 'enter', 0.04, Role.BREAK),
            ('a held Enter', 'enter', 'enter', 0.9, Role.DROP),
            ('two Enters at once', 'enter', 'enter', 0.0, Role.BREAK),
            ('a line feed', 'a', 'ctrl+j', 9.0, Role.BREAK),
            ('a line feed after an Enter', 'enter', 'ctrl+j', 0.0, Role.BREAK),
            ('a ctrl+s', 'a', 'ctrl+s', 0.05, Role.SEND),
            ('a ctrl+s in a text', 'a', 'ctrl+s', 0.04, Role.BREAK),
            ('a letter after it', 'ctrl+s', 'a', 0.04, AFTER_BREAK),
            ('a held ctrl+s', 'ctrl+s', 'ctrl+s', 0.9, Role.DROP),
            ('a second ctrl+s', 'ctrl+s', 'ctrl+s', 1.0, Role.SEND),
            ('a second Escape', 'escape', 'escape', 1.0, Role.PASS),
            ('a held letter', 'a', 'a', 0.0, Role.PASS),
            ('another key of save', 'a', 'f7', 0.05, Role.SEND),
            ('another key of save, held', 'f7', 'f7', 0.9, Role.DROP),
            ('a letter after it', 'f7', 'a', 0.04, AFTER_BREAK),
            ('a letter that undoes on a line', 'a', 'u', 0.04, Role.PASS),
        ):
            with t.subTest(label):
                t.keys._last_name, t.keys._last_time = last, 0.0
                t.keys._repeats = False
                ret = t.keys.role(name, time)
                t.assertIs(ret, expected)

        for label, last, name, time, expected in (
            ('an Enter in a text', 'a', 'enter', 0.0, Role.LINE),
            ('a held Enter', 'enter', 'enter', 0.9, Role.LINE),
            ('a line feed', 'a', 'ctrl+j', 9.0, Role.LINE),
            ('a letter after an Enter', 'enter', 'a', 1.0, Role.PASS),
            ('a ctrl+s', 'enter', 'ctrl+s', 0.05, Role.SEND),
            ('a ctrl+s in a text', 'enter', 'ctrl+s', 0.04, Role.BREAK),
        ):
            with t.subTest('a field with several lines', key=label):
                t.keys._last_name, t.keys._last_time = last, 0.0
                ret = t.keys.role(name, time, lines=True)
                t.assertIs(ret, expected)

        for label, last, name, time, expected in (
            ('an Enter', 'a', 'enter', 0.05, Role.START),
            ('an Enter right after a letter', 'a', 'enter', 0.04, Role.BREAK),
            ('a held Enter', 'enter', 'enter', 0.9, Role.DROP),
            ('a second Enter', 'enter', 'enter', 1.0, Role.START),
            ('a line feed', 'a', 'ctrl+j', 9.0, Role.BREAK),
            ('a letter after an Enter', 'enter', 'a', 0.04, AFTER_BREAK),
            ('another key of edit_line', 'a', 'f9', 0.05, Role.START),
            ('a letter that starts', 'a', 'e', 0.05, Role.START),
            ('the same in a text', 'a', 'e', 0.04, Role.BREAK),
            ('a letter after it', 'e', 'a', 0.04, AFTER_BREAK),
            ('another key that starts', 'a', 'f10', 0.05, Role.START),
            ('another letter', 'a', 'b', 0.05, Role.PASS),
            ('a ctrl+s', 'a', 'ctrl+s', 0.05, Role.SEND),
            ('a held Escape', 'escape', 'escape', 0.9, Role.DROP),
            ('another key of leave, held', 'f8', 'f8', 0.9, Role.DROP),
            ('a key that undoes', 'u', 'u', 0.05, Role.PASS),
            ('the same in a text', 'a', 'u', 0.04, Role.BREAK),
            ('another key of undo in a text', 'a', 'f12', 0.04, Role.BREAK),
            ('a key that redoes in a text', 'a', 'f13', 0.04, Role.BREAK),
        ):
            for lines in (False, True):
                with t.subTest('on a line', key=label, lines=lines):
                    t.keys._last_name, t.keys._last_time = last, 0.0
                    t.keys._repeats = False

                    ret = t.keys.role(name, time, edits=False, lines=lines)

                    t.assertIs(ret, expected)

        with t.subTest('no repeat of the Enter that starts an edit is a line'):
            start = t.keys.role('enter', 10.0, edits=False)
            roles = [
                t.keys.role('enter', time, lines=True)
                for time in (10.7, 10.73, 11.73, 11.8)
            ]
            t.assertEqual(
                [start, *roles],
                [Role.START, *[Role.DROP] * 2, *[Role.LINE] * 2],
            )

        with t.subTest('a letter that starts an edit is a text after it'):
            start = t.keys.role('e', 15.0, edits=False)
            ret = t.keys.role('e', 15.2)
            t.assertEqual((start, ret), (Role.START, Role.PASS))

        for label, last, time, expected in (
            ('the first press', 'a', 0.0, Role.PASS),
            ('a held key', 'ctrl+q', 0.9, Role.DROP),
            ('a second press', 'ctrl+q', 1.0, Role.PASS),
        ):
            with t.subTest('a key that acts once', key=label):
                t.keys._last_name, t.keys._last_time = last, 0.0
                t.keys._repeats = False
                ret = t.keys.role('ctrl+q', time, once=True)
                t.assertIs(ret, expected)

        with t.subTest('a repeat counts from the key before it'):
            times = (20.0, 20.5, 21.25, 22.25)
            roles = [t.keys.role('enter', time) for time in times]
            t.assertEqual(roles, [Role.END, Role.DROP, Role.DROP, Role.END])

        with t.subTest('no repeat of a held Enter is a line break'):
            roles = [
                t.keys.role('enter', time)
                for time in (25.0, 25.5, 25.53, 25.56, 25.64)
            ]
            t.assertEqual(roles, [Role.END, *[Role.DROP] * 4])

        with t.subTest('an Enter right after a held Escape'):
            keys = (('escape', 28.0), ('escape', 28.5), ('enter', 28.53))
            roles = [t.keys.role(*key, edits=False) for key in keys]
            t.assertEqual(roles, [Role.PASS, Role.DROP, Role.BREAK])

        for label, name in (('an Enter', 'enter'), ('a line feed', 'ctrl+j')):
            with t.subTest('after a line break', name=label):
                t.keys.role('a', 30.0)
                roles = [
                    t.keys.role(*key)
                    for key in (
                        (name, 30.04),
                        ('enter', 30.08),
                        ('a', 30.12),
                        (name, 30.16),
                        ('enter', 30.25),
                        ('enter', 30.5),
                    )
                ]
                t.assertEqual(
                    roles,
                    [
                        Role.BREAK,
                        Role.BREAK,
                        AFTER_BREAK,
                        Role.BREAK,
                        Role.END,
                        Role.DROP,
                    ],
                )

        for name, early, late in (
            ('ctrl+s', Role.DROP, Role.SEND),
            ('enter', Role.END, Role.END),
        ):
            with t.subTest('before the user can read the question', name=name):
                t.keys._last_name, t.keys._send_from = '', 41.0

                roles = [
                    t.keys.role(*key)
                    for key in (
                        ('a', 40.0),
                        (name, 40.5),
                        ('a', 40.75),
                        (name, 41.0),
                    )
                ]

                t.assertEqual(roles, [Role.PASS, early, Role.PASS, late])

        for label, last, name, time, expected in (
            ('an Enter', 'a', 'enter', 0.05, Role.END),
            ('a second Enter', 'enter', 'enter', 1.0, Role.END),
            ('another key of end_line', 'a', 'f6', 0.05, Role.END),
            ('a second Escape at once', 'escape', 'escape', 0.5, Role.PASS),
        ):
            with t.subTest(label):
                t.keys._last_name, t.keys._last_time = last, 0.0
                t.keys._repeats = False

                ret = t.keys.role(name, time)

                t.assertIs(ret, expected)

        for name, end in (('enter', Role.END), ('escape', Role.PASS)):
            with t.subTest('no repeat of the key acts on the line', key=name):
                t.keys = FormKeys()
                first = t.keys.role(name, 50.0)
                roles = [
                    t.keys.role(name, time, edits=False)
                    for time in (50.7, 50.73, 50.8)
                ]

                t.assertEqual([first, *roles], [end, *[Role.DROP] * 3])

        # The stray letter came at the time 60.0.
        again, send = Role.AGAIN, Role.SEND
        for label, text, results in (
            ('a save', 'ctrl+s 60.5', [again]),
            ('the next save', 'ctrl+s 60.5 ctrl+s 60.75', [again, send]),
            (
                'a repeat of the next save',
                'ctrl+s 60.5 ctrl+s 60.75 ctrl+s 61',
                [again, send, Role.DROP],
            ),
            ('a save 2 seconds later', 'ctrl+s 62', [send]),
            ('another key of save', 'f7 61.875', [again]),
            (
                'a save after another key',
                'enter 60.5 b 60.75 ctrl+s 61',
                [Role.START, Role.PASS, again],
            ),
        ):
            with t.subTest('after a stray letter', key=label):
                t.keys = FormKeys()
                t.keys._stray_time = 60.0
                words = text.split()

                roles = [
                    t.keys.role(name, float(time), edits=False)
                    for name, time in zip(words[::2], words[1::2])
                ]

                t.assertEqual(roles, results)

    def test_note_stray(t) -> None:
        t.keys.note_stray(5.0)
        t.assertEqual(t.keys._stray_time, 5.0)

    def test_note_missed(t) -> None:
        for label, last, expected in (
            ('the first key', -inf, 5.0),
            ('a later key', 4.0, 5.0),
            ('a key from before the last one', 6.0, 6.0),
        ):
            with t.subTest(label):
                t.keys._missed_time = last

                t.keys.note_missed(5.0)

                t.assertEqual(t.keys._missed_time, expected)

    def test_follows_missed(t) -> None:
        for label, time, expected, kept in (
            ('a key shortly after', 5.25, True, 5.25),
            ('a key after a pause', 5.5, False, 5.0),
            ('a key from before the last one', 4.5, True, 5.0),
        ):
            with t.subTest(label):
                t.keys._missed_time = 5.0

                ret = t.keys.follows_missed(time)

                t.assertIs(ret, expected)
                t.assertEqual(t.keys._missed_time, kept)

    def test_start_command(t) -> None:
        t.keys._is_typed = t.keys._is_asked = True

        t.keys.start_command(5.0)

        t.assertEqual(t.keys._last_time, 5.0)
        t.assertEqual((t.keys._is_typed, t.keys._is_asked), (False, False))

        for label, stray, expected in (
            ('a letter 2 seconds before', 3.0, False),
            ('a letter soon before', 3.25, True),
        ):
            with t.subTest(label):
                t.keys._stray_time, t.keys._held_back = stray, 4.0

                t.keys.start_command(5.0)

                t.assertIs(t.keys._follows_stray, expected)
                t.assertEqual(t.keys._held_back, -inf)

    def test_note_command(t) -> None:
        # Each word before a time is a key, and `:` starts a command.
        for label, text, expected in (
            ('a typed command', ': 0 q 1 a 2 enter 3', [True]),
            ('one letter apart', ': 0 q .0625 a .07 enter .14', [True]),
            ('the last letter apart', ': 0 q .01 a .0625 enter 1', [True]),
            ('an Enter at once', ': 0 q 1 a 2 enter 2.04', [False]),
            ('no letter apart', ': 0 q .01 a .02 enter 1', [False]),
            (
                'a second Enter',
                ': 0 q .01 a .02 enter 1 enter 1.0625',
                [False, True],
            ),
            (
                'Enters without a pause',
                ': 0 q 1 enter 1.01 enter 1.02 enter 1.03',
                [False, False, False],
            ),
            ('another key of the end', ': 0 q .01 f6 1 f6 2', [False, True]),
            (
                'only a key without a character apart',
                ': 0 q .01 backspace 1 a 1.01 enter 2',
                [False],
            ),
            ('a line feed', ': 0 q .01 ctrl+j 1 enter 2', [False]),
            (
                'a command after another one',
                ': 0 q 1 enter 2 : 3 q 3.01 enter 4',
                [True, False],
            ),
            # A command that changes after a question is a new one. The key
            # that changes it counts as the `:` does.
            (
                'a letter after a question',
                ': 0 q .01 enter 1 a 2 enter 3 enter 4',
                [False, False, True],
            ),
            (
                'a letter erased after a question',
                ': 0 q .01 a .02 enter 1 backspace 2 enter 3 enter 4',
                [False, False, True],
            ),
            (
                'the same text after a question',
                ': 0 q .01 enter 1 a 2 backspace 3 enter 4 enter 5',
                [False, False, True],
            ),
            (
                'letters at once after a question',
                ': 0 q .01 enter 1 a 2 b 2.01 enter 3',
                [False, False],
            ),
            (
                'letters apart after a question',
                ': 0 q .01 enter 1 a 2 b 3 enter 4',
                [False, True],
            ),
            (
                'a letter after a typed command that asked',
                ': 0 q 1 enter 1.01 a 2 enter 3',
                [False, False],
            ),
            (
                'a key that changes nothing after a question',
                ': 0 q .01 enter 1 left 2 enter 3',
                [False, True],
            ),
            (
                'a new line after a question',
                ': 0 q .01 enter 1 : 2 q 3 enter 4',
                [False, True],
            ),
            (
                'a letter after an Enter that counted',
                ': 0 q 1 enter 2 a 3 enter 4',
                [True, False],
            ),
            ('one letter at the limit', ': 0 q .05 a .06 enter 1', [True]),
        ):
            with t.subTest(label):
                keys = FormKeys()
                words = text.split()
                ret = []

                for name, word in zip(words[::2], words[1::2]):
                    if name == ':':
                        keys.start_command(float(word))
                        continue
                    types = len(name) == 1
                    runs = keys.note_command(name, float(word), types=types)
                    if name in KEYS['end_line']:
                        ret.append(runs)

                t.assertEqual(ret, expected)

        # An Enter runs nothing soon after one that asked before a save. An
        # edit takes the question off the line.
        for label, name, time, runs_it, held in (
            ('a held Enter', 'enter', 5.75, False, 5.75),
            ('a second Enter', 'enter', 6.0, True, 5.0),
            ('an edit', 'backspace', 6.0, False, -inf),
        ):
            with t.subTest(label):
                keys = FormKeys()
                keys._is_typed, keys._held_back = True, 5.0

                runs = keys.note_command(name, time, types=False)

                t.assertEqual((runs, keys._held_back), (runs_it, held))

    def test_saves(t) -> None:
        # The last key came at the time 5.0.
        for label, follows, held, send_from, asks, expected in (
            ('a command alone', False, -inf, -inf, False, True),
            ('a letter before it', True, -inf, -inf, False, False),
            ('a form that asks', False, -inf, -inf, True, False),
            ('a letter, and the line asked', True, 3.0, -inf, False, True),
            ('a form that asked', False, 3.0, -inf, True, True),
            ('soon after a question', False, -inf, 5.25, False, False),
            ('the same, and the line asked', False, 3.0, 5.25, True, False),
            ('a time after a question', False, -inf, 5.0, False, True),
        ):
            with t.subTest(label):
                t.keys._last_time, t.keys._stray_time = 5.0, 4.0
                t.keys._follows_stray, t.keys._held_back = follows, held
                t.keys._send_from = send_from

                ret = t.keys.saves(asks=asks)

                t.assertIs(ret, expected)
                # The letters of a command that ran did something.
                times = (t.keys._stray_time, t.keys._held_back)
                t.assertEqual(times, (-inf, held) if expected else (4.0, 5.0))

    def test_end_command(t) -> None:
        # The line feed is what `note_command` keeps for an Enter.
        t.keys._last_name, t.keys._last_time = 'ctrl+j', 1.0

        t.keys.end_command('enter')
        ret = t.keys.role('enter', 1.5, edits=False)

        t.assertIs(ret, Role.DROP)

    def test_note_help(t) -> None:
        for label, name, time, closes, expected, kept in (
            ('a key that closes', 'q', 0.05, True, True, 'q'),
            ('the same in a paste', 'q', 0.04, True, False, ''),
            ('another key', 'j', 0.05, False, False, 'j'),
            ('another key in a paste', 'j', 0.04, False, False, 'j'),
            ('the last key, held', 'a', 0.9, True, False, 'a'),
            ('the last key, held long', 'a', 0.04, True, False, 'a'),
            ('the last key again', 'a', 1.0, True, True, 'a'),
        ):
            with t.subTest(label):
                t.keys._last_name, t.keys._last_time = 'a', 0.0
                t.keys._stray_time = -5.0

                ret = t.keys.note_help(name, time, closes=closes)

                last = (t.keys._last_name, t.keys._last_time)
                t.assertIs(ret, expected)
                t.assertEqual(last, (kept, time))
                t.assertEqual(t.keys._stray_time, -5.0)

        for name in ('question_mark', 'q', 'escape'):
            with t.subTest('no repeat of the key acts on the line', key=name):
                t.keys = FormKeys()
                t.keys.note_help(name, 10.0, closes=True)

                roles = [
                    t.keys.role(name, time, edits=False)
                    for time in (10.7, 10.73, 11.6, 12.6)
                ]

                t.assertEqual(roles, [*[Role.DROP] * 3, Role.PASS])

        for label, name, closes in (
            ('a key that closes nothing', 'q', False),
            ('another key', 'a', True),
        ):
            with t.subTest('the next key acts on the line', after=label):
                t.keys = FormKeys()
                t.keys.note_help(name, 10.0, closes=closes)
                role = t.keys.role('q', 10.5, edits=False)
                t.assertIs(role, Role.PASS)

    def test_last_time(t) -> None:
        t.keys._last_time = 5.0
        ret = t.keys.last_time
        t.assertEqual(ret, 5.0)

    def test_ask(t) -> None:
        t.keys.ask(5.0)
        t.assertEqual(t.keys._send_from, 6.0)


class TickKeysTests(TestCase):
    """Unit tests for battodo.tui.keys.TickKeys."""

    def setUp(t) -> None:
        use_keys(t)

    def test_press(t) -> None:
        # Each case: the keys with their times. The page of the task gets the
        # keys after the `|`, and another screen gets those before it.
        for label, keys, expected in (
            ('an Enter on another page', 'enter 0 | space 9', Press.WAIT),
            ('a cursor key', '| down 0 space 0.05', Press.PASS),
            ('a letter that moves the cursor', '| G 0 space 1', Press.PASS),
            ('a paste of cursor letters', '| j 0 space 0.04', Press.WAIT),
            ('a cursor key of another screen', 'j 0 | space 9', Press.WAIT),
            (
                'soon after the `l` that opens',
                'l 0 | j 1 space 1.9',
                Press.WAIT,
            ),
            ('an Enter on the page', '| enter 0 space 9', Press.WAIT),
            ('another key', '| r 0 space 9', Press.WAIT),
            ('no key before', '| space 9', Press.WAIT),
            ('right after a text', '| a 0 j 1 space 1.9', Press.WAIT),
            ('2 seconds after a text', '| a 0 j 1 space 2', Press.PASS),
            ('a text, then an Enter', 'a 0 enter 1 | space 1', Press.WAIT),
            (
                'soon after an Enter on another page',
                'enter 0 | j 1 space 1.9',
                Press.WAIT,
            ),
            ('an Enter as text', '| enter 0 j 1 space 1', Press.WAIT),
            ('a second space', '| a 0 space 2 space 3', Press.PASS),
            ('a second space too soon', '| a 0 space 0 space 1', Press.WAIT),
            ('a held space', '| j 0 space 0 space 0.9', Press.DROP),
            ('held from another screen', 'space 0 | space 0', Press.DROP),
            ('a click on the footer', '| j 0 click 0', Press.WAIT),
            ('a space after a click', '| j 0 click 0 space 1', Press.PASS),
            ('a key that is no space', '| a 0 d 0', Press.PASS),
            ('another key of down', '| f1 0 f5 1', Press.PASS),
            ('another key of up', '| f2 0 f5 1', Press.PASS),
            ('another key of first', '| f3 0 f5 1', Press.PASS),
            ('another key of last', '| f4 0 f5 1', Press.PASS),
            ('another key of tick, held', '| j 0 f5 0 f5 0.9', Press.DROP),
            ('two keys of tick', '| j 0 space 1 f5 1.9', Press.PASS),
            ('another key of tick, after a text', '| a 0 f5 1', Press.WAIT),
        ):
            with t.subTest(label):
                tick_keys = noted(keys)
                ret = tick_keys.press
                t.assertIs(ret, expected)

    def test_follows_text(t) -> None:
        # The keys are as in `test_press`.
        for label, keys, expected in (
            ('no key before', '| e 0', False),
            ('a cursor key', '| j 0 e 0', False),
            ('an Enter on another page', 'enter 0 | e 1.9', True),
            ('the `l` that opens the page', 'l 0 | e 1.9', True),
            ('an Enter on the page', '| enter 0 e 1.9', True),
            ('right after a text', '| a 0 e 1.9', True),
            ('2 seconds after a text', '| a 0 e 2', False),
            ('a text, then a cursor key', '| a 0 j 1 e 1.9', True),
            ('a text, then a cursor key later', '| a 0 j 1 e 2', False),
            ('the same key', '| e 0 e 1.9', True),
            ('a text on another screen', 'a 0 enter 1 | e 1.9', True),
            ('another key of down', '| f1 0 e 1.9', False),
            ('another key of tick', '| f5 0 e 1.9', False),
        ):
            with t.subTest(label):
                tick_keys = noted(keys)
                ret = tick_keys.follows_text
                t.assertIs(ret, expected)

        for time, expected in ((1.9, True), (2.0, False)):
            with t.subTest('after a paste', time=time):
                tick_keys = noted('| j 0')
                tick_keys.note_text(0.0)
                tick_keys.note('e', time, 'a page', typed=True)

                ret = tick_keys.follows_text

                t.assertIs(ret, expected)

    def test_note_text(t) -> None:
        for label, keys, expected in (
            ('a space at once', 'space 0', Press.WAIT),
            ('a space later', 'space 9', Press.WAIT),
            ('within 2 seconds', 'j 1 space 1.9', Press.WAIT),
            ('after 2 seconds', 'j 1 space 2', Press.PASS),
        ):
            with t.subTest(label):
                tick_keys = TickKeys()
                tick_keys.note('j', -9.0, 'a page', typed=True)

                tick_keys.note_text(0.0)

                names, times = keys.split()[::2], keys.split()[1::2]
                for name, time in zip(names, times):
                    tick_keys.note(name, float(time), 'a page', typed=True)
                ret = tick_keys.press

                t.assertIs(ret, expected)


def noted(keys: str) -> TickKeys:
    """The guard after `keys`, in the form that `test_press` explains."""
    tick_keys = TickKeys()
    for page, part in enumerate(keys.split('|')):
        names, times = part.split()[::2], part.split()[1::2]
        for name, time in zip(names, times):
            typed = name != 'click'
            tick_keys.note(
                name if typed else 'space', float(time), page, typed=typed
            )
    return tick_keys
