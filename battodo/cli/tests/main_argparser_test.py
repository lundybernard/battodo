"""Unit tests for the parser of battodo.cli.main and its display strings."""

from unittest import TestCase

from ..main import _REFUSAL_TEXTS, MESSAGES, argparser
from .parsers import documented, subparsers


class MessageCatalogTests(TestCase):
    """Unit tests for battodo.cli.main.MESSAGES.

    Every string the CLI displays is an entry in the catalog.

    Held apart from the parser so the wording can be translated, and so
    a display string is never mistaken for behaviour: the catalog is
    data, and only the lookups that reach into it are logic.
    """

    def setUp(t):
        t.parsers = subparsers(argparser())

    def test_every_screen_is_documented(t):
        for name, parser in t.parsers.items():
            for label, text in documented(parser):
                with t.subTest(f'{name} {label} is a catalog entry'):
                    t.assertIn(text, MESSAGES.values())

    def test_no_entry_goes_unused(t):
        shown = {
            text
            for parser in t.parsers.values()
            for text in displayed(parser)
            if text is not None
        }
        shown |= {MESSAGES[text_id] for text_id in _REFUSAL_TEXTS.values()}

        unused = set(MESSAGES.values()) - shown
        t.assertEqual(unused, set())


def displayed(parser):
    """Every user-facing string one parser holds, `None`s included."""
    yield parser.usage
    group = parser._subparsers
    if group is not None:
        yield group.title
        yield group.description
        yield from (action.metavar for action in group._group_actions)
    for _, text in documented(parser):
        yield text


class ArgparserTests(TestCase):
    """Unit tests for battodo.cli.main.argparser."""

    def setUp(t):
        t.parser = argparser()

    def test_every_subcommand_reaches_its_command(t):
        cases = [
            (['view'], 'view'),
            (['list', 'chores', 'add', 'A new task'], 'list.add'),
            (['task', 'a selector', 'add', 'A new subtask'], 'task.add'),
            (['task', 'a selector', 'show'], 'task.show'),
            (['task', 'a selector', 'update', '-p', '3'], 'task.update'),
            (['task', 'a selector', 'done'], 'task.done'),
            (['task', 'a selector', 'note', 'A note'], 'task.note'),
            (['task', 'a selector', 'history'], 'task.history'),
            (['backfill'], 'backfill'),
            (['completed'], 'completed'),
            (['init'], 'init'),
            (['skill'], 'skill'),
        ]
        for argv, name in cases:
            with t.subTest(f'{name} when given {" ".join(argv)}'):
                args = t.parser.parse_args(argv)
                t.assertEqual(args.command.name, name)

    def test_verbosity(t):
        cases = {
            ('view',): None,
            ('-v', 'view'): 'INFO',
            ('--verbose', 'view'): 'INFO',
            ('--debug', 'view'): 'DEBUG',
        }

        for argv, expected in cases.items():
            with t.subTest(f'{expected} when given {" ".join(argv)}'):
                args = t.parser.parse_args(list(argv))
                t.assertEqual(getattr(args, 'battodo.loglevel'), expected)

    def test_config_selection(t):
        spellings = {
            'config_file': ('-c', '--conf', '--config_file'),
            'config_env': ('-e', '--env', '--config_environment'),
        }
        for dest, flags in spellings.items():
            for flag in flags:
                with t.subTest(f'{dest} holds the value when given {flag}'):
                    args = t.parser.parse_args([flag, 'chosen', 'view'])
                    t.assertEqual(getattr(args, dest), 'chosen')

        with t.subTest('None for both when neither is given'):
            args = t.parser.parse_args(['view'])
            t.assertIsNone(args.config_file)
            t.assertIsNone(args.config_env)
