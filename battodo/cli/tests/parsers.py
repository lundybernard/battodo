"""A parser and its subparsers, and the strings that each one must show."""

from argparse import _HelpAction, _SubParsersAction


def subparsers(parser, line='btodo'):
    """Every parser reachable from `parser`, keyed by the words before it."""
    found = {line: parser}
    for action in parser._actions:
        if isinstance(action, _SubParsersAction):
            for word, child in action.choices.items():
                found.update(subparsers(child, f'{line} {word}'))
    return found


def documented(parser):
    """Each string one parser must show, labelled with what shows it.

    `-h` is argparse's own, and a subparsers action carries no help of
    its own -- the text for each subcommand lives on the pseudo-action
    standing in for it.
    """
    yield 'description', parser.description
    for action in parser._actions:
        if isinstance(action, _HelpAction):
            continue
        if isinstance(action, _SubParsersAction):
            for choice in action._choices_actions:
                yield f'{choice.dest} command', choice.help
            continue
        yield action.dest, action.help
        if not action.option_strings:
            # A positional shows its metavar, or its dest -- and the
            # dest is a dotted config path, not something to read.
            yield f'{action.dest} metavar', action.metavar
