from contextlib import redirect_stderr
from io import StringIO
from unittest import TestCase

from ..options import output_form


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
