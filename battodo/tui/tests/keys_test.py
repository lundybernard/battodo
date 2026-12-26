from unittest import TestCase

from ..keys import FormKeys, Role

AFTER_BREAK = Role.PASS_AFTER_BREAK


class FormKeysTests(TestCase):
    """Unit tests for battodo.tui.keys.FormKeys."""

    def setUp(t) -> None:
        t.keys = FormKeys()

    def test_wait(t) -> None:
        ret = t.keys.wait
        t.assertEqual(ret, 0.05)

    def test_role(t) -> None:
        with t.subTest('the first key'):
            ret = t.keys.role('enter', 5.0)
            t.assertIs(ret, Role.SEND)

        # The last key was at the time 0.0, and 0.05 is the end of the wait.
        for label, last, name, time, expected in (
            ('a letter', 'b', 'a', 0.0, Role.PASS),
            ('a letter in the wait', 'enter', 'a', 0.04, AFTER_BREAK),
            ('a tab in the wait', 'enter', 'tab', 0.04, AFTER_BREAK),
            ('a letter after the wait', 'enter', 'a', 0.05, Role.PASS),
            ('an Enter', 'a', 'enter', 0.05, Role.SEND),
            ('an Enter right after a letter', 'a', 'enter', 0.04, Role.BREAK),
            ('a held Enter', 'enter', 'enter', 0.9, Role.DROP),
            ('two Enters at once', 'enter', 'enter', 0.0, Role.BREAK),
            ('a second Enter', 'enter', 'enter', 1.0, Role.SEND),
            ('a line feed', 'a', 'ctrl+j', 9.0, Role.BREAK),
            ('a line feed after an Enter', 'enter', 'ctrl+j', 0.0, Role.BREAK),
            ('a held Escape', 'escape', 'escape', 0.9, Role.DROP),
            ('a second Escape', 'escape', 'escape', 1.0, Role.PASS),
            ('a held letter', 'a', 'a', 0.0, Role.PASS),
        ):
            with t.subTest(label):
                t.keys._last_name, t.keys._last_time = last, 0.0
                t.keys._repeats = False
                ret = t.keys.role(name, time)
                t.assertIs(ret, expected)

        with t.subTest('a repeat counts from the key before it'):
            times = (20.0, 20.5, 21.25, 22.25)
            roles = [t.keys.role('enter', time) for time in times]
            t.assertEqual(roles, [Role.SEND, Role.DROP, Role.DROP, Role.SEND])

        with t.subTest('no repeat of a held Enter is a line break'):
            roles = [
                t.keys.role('enter', time)
                for time in (25.0, 25.5, 25.53, 25.56, 25.64)
            ]
            t.assertEqual(roles, [Role.SEND, *[Role.DROP] * 4])

        with t.subTest('an Enter right after a held Escape'):
            keys = (('escape', 28.0), ('escape', 28.5), ('enter', 28.53))
            roles = [t.keys.role(*key) for key in keys]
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
                        Role.SEND,
                        Role.DROP,
                    ],
                )
