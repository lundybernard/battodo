from contextlib import redirect_stderr
from io import StringIO
from shlex import split
from unittest import TestCase
from unittest.mock import Mock

from ..options import RefusalError, is_json, new_task, output_form


class OutputFormTests(TestCase):
    """Unit tests for battodo.cli.options.output_form."""

    def test_config_option(t) -> None:
        cases = {
            # No default: the configuration answers.
            'absent': ([], None),
            'text': (['--format', 'text'], 'text'),
            'json': (['--format', 'json'], 'json'),
        }

        for name, (argv, expected) in cases.items():
            with t.subTest(name):
                parser = output_form()
                ret = parser.parse_args(argv)
                t.assertEqual(vars(ret), {'battodo.format': expected})

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = output_form()
        t.assertIs(ret.add_help, False)

    def test_unknown_form(t) -> None:
        parser = output_form()

        with (
            redirect_stderr(StringIO()),
            t.assertRaises(SystemExit) as caught,
        ):
            parser.parse_args(['--format', 'xml'])

        t.assertEqual(caught.exception.code, 2)


class IsJsonTests(TestCase):
    """Unit tests for battodo.cli.options.is_json."""

    def test_form(t) -> None:
        for form, expected in {'json': True, 'text': False}.items():
            with t.subTest(form):
                conf = Mock(spec=['format'], format=form)
                ret = is_json(conf)
                t.assertIs(ret, expected)

    def test_unknown_form(t) -> None:
        conf = Mock(spec=['format'], format='xml')

        with t.assertRaises(RefusalError) as caught:
            is_json(conf)

        t.assertEqual(
            str(caught.exception),
            "unknown format 'xml'; choose one of text, json",
        )
        t.assertEqual(caught.exception.field, 'format')


class NewTaskTests(TestCase):
    """Unit tests for battodo.cli.options.new_task."""

    def test_defaults(t) -> None:
        parser = new_task()

        ret = parser.parse_args(['a-title'])

        t.assertEqual(
            vars(ret),
            {
                'title': 'a-title',
                'loe': None,
                'due': None,
                'repeat': None,
                'tags': None,
                'description': None,
                'attrs': None,
                'note': None,
            },
        )

    def test_every_argument(t) -> None:
        parser = new_task()
        line = (
            'a-title --loe 2 --due a-day --repeat 7d --tags a,b '
            '--description a-text --attrs k=v --note a-note'
        )

        ret = parser.parse_args(split(line))

        t.assertEqual(
            vars(ret),
            {
                'title': 'a-title',
                'loe': '2',
                'due': 'a-day',
                'repeat': '7d',
                'tags': 'a,b',
                'description': 'a-text',
                'attrs': 'k=v',
                'note': 'a-note',
            },
        )

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = new_task()
        t.assertIs(ret.add_help, False)
