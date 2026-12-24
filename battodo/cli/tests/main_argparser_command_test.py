"""Unit tests for the commands on the parser of battodo.cli.main."""

from contextlib import redirect_stderr
from io import StringIO
from unittest import TestCase

from ..main import argparser
from .parsers import documented, subparsers


class ViewTests(TestCase):
    """Unit tests for battodo.cli.program.view, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_view_format(t):
        with t.subTest('None when the flag is not given'):
            # The schema default answers, below the environment and the
            # config file.
            args = t.parser.parse_args(['view'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(['view', '--format', 'json'])
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('text when given text'):
            args = t.parser.parse_args(['view', '--format', 'text'])
            t.assertEqual(getattr(args, 'battodo.format'), 'text')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(t, ['view', '--format', 'xml'])

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )

    def test_top(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['view'])
            t.assertIsNone(getattr(args, 'battodo.view.top'))

        with t.subTest('the string as typed when the flag is given'):
            args = t.parser.parse_args(['view', '--top', '2'])
            t.assertEqual(getattr(args, 'battodo.view.top'), '2')

        count_error = 'the item count must be a whole number of 1 or more'
        for value in ('0', '-1', 'five'):
            with t.subTest(
                f'exit code 2 and the error on stderr when given {value}'
            ):
                stderr = StringIO()

                with (
                    redirect_stderr(stderr),
                    t.assertRaises(SystemExit) as caught,
                ):
                    t.parser.parse_args(['view', '--top', value])

                t.assertEqual(caught.exception.code, 2)
                t.assertIn(
                    f'error: argument --top: {count_error}: {value}',
                    stderr.getvalue(),
                )

    def test_view_all(t):
        with t.subTest('False when the flag is not given'):
            args = t.parser.parse_args(['view'])
            t.assertFalse(args.show_all)

        with t.subTest('True when the flag is given'):
            args = t.parser.parse_args(['view', '--all'])
            t.assertTrue(args.show_all)


def usage_error(t, argv):
    """The exit code and the stderr of a line that `t.parser` refuses."""
    stderr = StringIO()

    with redirect_stderr(stderr), t.assertRaises(SystemExit) as caught:
        t.parser.parse_args(argv)

    return caught.exception.code, stderr.getvalue()


class TaskTests(TestCase):
    """Unit tests for battodo.cli.task.task, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_selector(t):
        commands = ('show', 'update', 'done', 'note', 'history')
        for command in commands:
            with t.subTest(f'the selector as typed when given {command}'):
                args = t.parser.parse_args(['task', 'brush pile', command])
                t.assertEqual(args.selector, 'brush pile')


class ShowTests(TestCase):
    """Unit tests for battodo.cli.task.show, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_show_format(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'show'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'show', '--format', 'json']
            )
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(
                t, ['task', 'brush pile', 'show', '--format', 'xml']
            )

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )


class HistoryTests(TestCase):
    """Unit tests for battodo.cli.task.history, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_history_format(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'history'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'history', '--format', 'json']
            )
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(
                t, ['task', 'brush pile', 'history', '--format', 'xml']
            )

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )


class UpdateTests(TestCase):
    """Unit tests for battodo.cli.task.update, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_description(t):
        argv = ['task', 'brush pile', 'update']

        with t.subTest('update holds None when the flag is not given'):
            args = t.parser.parse_args(argv)
            t.assertIsNone(args.description)

        with t.subTest('update holds the typed text when given one'):
            args = t.parser.parse_args([*argv, '--description', 'A\nB'])
            t.assertEqual(args.description, 'A\nB')

        with t.subTest('update holds an empty text when given one'):
            args = t.parser.parse_args([*argv, '--description', ''])
            t.assertEqual(args.description, '')

    def test_update_list(t):
        with t.subTest('None when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'update'])
            t.assertIsNone(args.list_name)

        with t.subTest('the name as typed when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'update', '--list', 'chores'],
            )
            t.assertEqual(args.list_name, 'chores')

    def test_update_repeat(t):
        with t.subTest('None when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'update'])
            t.assertIsNone(args.repeat)

        with t.subTest('the string None when given None'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'update', '--repeat', 'None'],
            )
            t.assertEqual(args.repeat, 'None')

    def test_update_with_subtasks(t):
        with t.subTest('False when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'update'])
            t.assertFalse(args.with_subtasks)

        with t.subTest('True when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'update', '--with-subtasks'],
            )
            t.assertTrue(args.with_subtasks)

    def test_attributes(t):
        argv = ['task', 'brush pile', 'update']

        with t.subTest('update: None when not given'):
            args = t.parser.parse_args(argv)
            t.assertEqual((args.attrs, args.note), (None, None))

        with t.subTest('update: both texts when both are given'):
            given = [*argv, '--attrs', 'cost=45.00', '--note', 'a note']
            args = t.parser.parse_args(given)
            t.assertEqual((args.attrs, args.note), ('cost=45.00', 'a note'))


class DoneTests(TestCase):
    """Unit tests for battodo.cli.task.done, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_done_date(t):
        with t.subTest('None when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'done'])
            t.assertIsNone(args.date)

        with t.subTest('the date as typed when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'done', '--date', '2026-08-15'],
            )
            t.assertEqual(args.date, '2026-08-15')

    def test_done_scratch(t):
        with t.subTest('False when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'done'])
            t.assertFalse(args.scratch)

        with t.subTest('True when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'done', '--scratch']
            )
            t.assertTrue(args.scratch)

    def test_attributes(t):
        argv = ['task', 'brush pile', 'done']

        with t.subTest('done: None when not given'):
            args = t.parser.parse_args(argv)
            t.assertEqual((args.attrs, args.note), (None, None))

        with t.subTest('done: both texts when both are given'):
            given = [*argv, '--attrs', 'cost=45.00', '--note', 'a note']
            args = t.parser.parse_args(given)
            t.assertEqual((args.attrs, args.note), ('cost=45.00', 'a note'))


class NoteTests(TestCase):
    """Unit tests for battodo.cli.task.note, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_note(t):
        with t.subTest('None when neither is given'):
            args = t.parser.parse_args(['task', 'brush pile', 'note'])
            t.assertEqual((args.text, args.attrs), (None, None))

        with t.subTest('the text and the attributes when both are given'):
            given = [
                'task',
                'brush pile',
                'note',
                'Too wet',
                '--attrs',
                'cost=0',
            ]
            args = t.parser.parse_args(given)
            t.assertEqual((args.text, args.attrs), ('Too wet', 'cost=0'))

        with t.subTest(
            'exit code 2 and the error on stderr when given --note'
        ):
            stderr = StringIO()

            with redirect_stderr(stderr), t.assertRaises(SystemExit) as caught:
                t.parser.parse_args(
                    ['task', 'brush pile', 'note', '--note', 'Wet']
                )

            t.assertEqual(caught.exception.code, 2)
            t.assertIn(
                'error: unrecognized arguments: --note',
                stderr.getvalue(),
            )


class AddTests(TestCase):
    """Unit tests for battodo.cli.todo_list.add, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_add_priority_spellings(t):
        for flag in ('-p', '--priority'):
            with t.subTest(f'4 when given {flag} 4'):
                args = t.parser.parse_args(
                    ['list', 'chores', 'add', 'X', flag, '4']
                )
                t.assertEqual(args.priority, '4')

    def test_add_priority_help(t):
        add_parser = subparsers(t.parser)['btodo list add']

        ret = dict(documented(add_parser))

        t.assertEqual(
            ret['priority'],
            'priority multiplier, 0 and up; absent reads as the neutral 1',
        )

    def test_description(t):
        argv = ['list', 'chores', 'add', 'X']

        with t.subTest('add holds None when the flag is not given'):
            args = t.parser.parse_args(argv)
            t.assertIsNone(args.description)

        with t.subTest('add holds the typed text when given one'):
            args = t.parser.parse_args([*argv, '--description', 'A\nB'])
            t.assertEqual(args.description, 'A\nB')

        with t.subTest('add holds an empty text when given one'):
            args = t.parser.parse_args([*argv, '--description', ''])
            t.assertEqual(args.description, '')

    def test_attributes(t):
        argv = ['list', 'chores', 'add', 'Water it']

        with t.subTest('add: None when not given'):
            args = t.parser.parse_args(argv)
            t.assertEqual((args.attrs, args.note), (None, None))

        with t.subTest('add: both texts when both are given'):
            given = [*argv, '--attrs', 'cost=45.00', '--note', 'a note']
            args = t.parser.parse_args(given)
            t.assertEqual((args.attrs, args.note), ('cost=45.00', 'a note'))


class CompletedTests(TestCase):
    """Unit tests for battodo.cli.program.completed, on the full parser."""

    def setUp(t):
        t.parser = argparser()

    def test_completed_format(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['completed'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(['completed', '--format', 'json'])
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(t, ['completed', '--format', 'xml'])

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )

    def test_completed_period(t):
        with t.subTest('the week when none is named'):
            args = t.parser.parse_args(['completed'])
            t.assertEqual(args.period, 'week')

        for period in ('today', 'week', 'month'):
            with t.subTest(f'{period} when given {period}'):
                args = t.parser.parse_args(['completed', period])
                t.assertEqual(args.period, period)

        with t.subTest(
            'exit code 2 and the error on stderr when given fortnight'
        ):
            stderr = StringIO()

            with redirect_stderr(stderr), t.assertRaises(SystemExit) as caught:
                t.parser.parse_args(['completed', 'fortnight'])

            t.assertEqual(caught.exception.code, 2)
            t.assertIn(
                "error: argument period: invalid choice: 'fortnight'",
                stderr.getvalue(),
            )
