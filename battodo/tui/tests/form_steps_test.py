"""Unit tests for battodo.tui.form_steps."""

from unittest import TestCase

from .. import form_steps

FIRST = form_steps.Step('title', 'title before', 'title after')
SECOND = form_steps.Step('due', 'due before', 'due after')


class StepsTests(TestCase):
    """Unit tests for battodo.tui.form_steps.Steps."""

    def setUp(t) -> None:
        t.steps = form_steps.Steps()

    def test_move(t) -> None:
        start = {'title': 'title before', 'due': 'due before'}
        end = {'title': 'title after', 'due': 'due before'}
        for label, open_name, name, opened, done in (
            ('a field after a line', None, 'title', ('title', end), []),
            ('a line after a line', None, None, (None, start), []),
            ('the same field', 'title', 'title', ('title', start), []),
            ('a line after a field', 'title', None, (None, end), [FIRST]),
            ('another field', 'title', 'due', ('due', end), [FIRST]),
        ):
            with t.subTest(label):
                t.steps._name, t.steps._texts = open_name, start
                t.steps._done = []

                t.steps.move(name, end)

                t.assertEqual((t.steps._name, t.steps._texts), opened)
                t.assertEqual(t.steps._done, done)

    def test__keep(t) -> None:
        no_change = form_steps.Step('title', 'same text', 'same text')
        for label, step, done, undone in (
            ('an edit ends each redo', FIRST, [SECOND, FIRST], []),
            ('an edit without a change', no_change, [SECOND], [SECOND]),
        ):
            with t.subTest(label):
                t.steps._done, t.steps._undone = [SECOND], [SECOND]

                t.steps._keep(step)

                t.assertEqual(t.steps._done, done)
                t.assertEqual(t.steps._undone, undone)

    def test_undo(t) -> None:
        for label, done, expected, left, undone in (
            ('the last edit', [FIRST, SECOND], SECOND, [FIRST], [SECOND]),
            ('no edit', [], None, [], []),
        ):
            with t.subTest(label):
                t.steps._done, t.steps._undone = done, []

                ret = t.steps.undo()

                t.assertEqual(ret, expected)
                t.assertEqual(t.steps._done, left)
                t.assertEqual(t.steps._undone, undone)

    def test_redo(t) -> None:
        for label, undone, expected, left, done in (
            ('the last undo', [SECOND, FIRST], FIRST, [SECOND], [FIRST]),
            ('no undo', [], None, [], []),
        ):
            with t.subTest(label):
                t.steps._undone, t.steps._done = undone, []

                ret = t.steps.redo()

                t.assertEqual(ret, expected)
                t.assertEqual(t.steps._undone, left)
                t.assertEqual(t.steps._done, done)
