import sys
from argparse import ArgumentParser, Namespace
from logging import getLevelNamesMapping, getLogger
from logging.config import dictConfig
from typing import Any, NoReturn

from ..conf import CONFIG_ROOT, get_config
from ..lib import (
    NestedMoveError,
    OpenTaskError,
    RepeatingSubtaskError,
    UninitializedError,
)
from ..logconf import logging_config
from ..messages import MESSAGES
from ..shown_text import one_line, shown_lines
from .command import register
from .program import backfill, completed, init, skill, view
from .task import task
from .todo_list import todo_list

dictConfig(logging_config)
log = getLogger('root')

# The bare names on a parsed line that are not inputs of its command.
_PROGRAM_NAMES = frozenset({'command', 'config_env', 'config_file'})

# The text of each refusal that the CLI words itself, by its type.
_REFUSAL_TEXTS: dict[type[Exception], str] = {
    UninitializedError: 'cli.uninitialized.refusal',
    RepeatingSubtaskError: 'cli.repeating_subtask.refusal',
    NestedMoveError: 'cli.nested_move.refusal',
    OpenTaskError: 'cli.open_task.refusal',
}


def BATCLI(ARGS=None):
    p = argparser()
    args = p.parse_args(ARGS)
    conf = get_config(
        cli_args=args,
        config_file_name=args.config_file,
        config_env=args.config_env,
    )
    try:
        _set_log_level(conf)
        if args.command is None:
            p.print_help()
        else:
            output = args.command.output(conf, _command_inputs(args))
            print(output)
    # `BATCLI` prints a command failure on stderr, never a traceback, so
    # stdout carries only command output.
    except Exception as exp:  # noqa: BLE001
        print(_error_text(exp), file=sys.stderr)
        sys.exit(1)
    sys.exit(0)


def argparser():
    p = _Parser(description=MESSAGES['cli.description'])
    p.set_defaults(command=None)

    p.add_argument(
        '-v',
        '--verbose',
        help=MESSAGES['cli.verbose.help'],
        action='store_const',
        dest=f'{CONFIG_ROOT}.loglevel',
        const='INFO',
    )
    p.add_argument(
        '--debug',
        help=MESSAGES['cli.debug.help'],
        action='store_const',
        dest=f'{CONFIG_ROOT}.loglevel',
        const='DEBUG',
    )
    p.add_argument(
        '-c',
        '--conf',
        '--config_file',
        dest='config_file',
        help=MESSAGES['cli.config_file.help'],
    )
    p.add_argument(
        '-e',
        '--env',
        '--config_environment',
        dest='config_env',
        help=MESSAGES['cli.config_env.help'],
    )

    # The help lists the commands in this order.
    commands = (
        view(),
        task(),
        todo_list(),
        backfill(),
        completed(),
        init(),
        skill(),
    )
    register(p, commands)
    return p


class _Parser(ArgumentParser):
    """The parser of the program. argparse makes each subparser one too."""

    def error(self, message: str) -> NoReturn:
        """Exit with a message that can quote what the user typed."""
        super().error(one_line(message))


def _set_log_level(conf):
    """Set the level the config names on the root logger.

    Raises
    ------
    ValueError
        logging does not know the configured level.
    """
    try:
        log.setLevel(conf.loglevel)
    except ValueError:
        message = (
            f'unknown log level {conf.loglevel!r}; '
            f'choose one of {", ".join(getLevelNamesMapping())}'
        )
        raise ValueError(message) from None


def _command_inputs(args: Namespace) -> dict[str, Any]:
    """The inputs of the command on a parsed line, by `lib` keyword."""
    return {
        name: value
        for name, value in vars(args).items()
            if '.' not in name
            and name not in _PROGRAM_NAMES
    }  # fmt: skip


def _error_text(error: Exception) -> str:
    """The text of an error, each line as a terminal shows it."""
    lines = _worded(error).split('\n')
    return shown_lines(lines)


def _worded(error: Exception) -> str:
    """The text of an error, a remedy in the words of the CLI."""
    if type(error) not in _REFUSAL_TEXTS:
        return str(error)
    text_id = _REFUSAL_TEXTS[type(error)]
    return MESSAGES[text_id].format(**vars(error))
