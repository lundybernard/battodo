import sys
from argparse import ArgumentParser, ArgumentTypeError, Namespace
from datetime import datetime
from logging import getLevelNamesMapping, getLogger
from logging.config import dictConfig
from typing import Any

from battodo.conf import CONFIG_ROOT, get_config, time_zone
from battodo.lib import (
    DEFAULT_PERIOD,
    FORMATS,
    PERIODS,
    add_item,
    annotate_item,
    backfill_items,
    complete_item,
    get_completed,
    get_history,
    get_item,
    get_manual,
    get_view,
    item_count,
    update_item,
)
from battodo.logconf import logging_config
from battodo.messages import MESSAGES

dictConfig(logging_config)
log = getLogger('root')

# The bare names on a parsed line that are not inputs of its command.
_PROGRAM_NAMES = frozenset({'command', 'config_env', 'config_file'})


def BATCLI(ARGS=None):
    p = argparser()
    args = p.parse_args(ARGS)
    conf = get_config(
        cli_args=args,
        config_file_name=args.config_file,
        config_env=args.config_env,
    )
    try:
        Commands.set_log_level(conf)
        args.func(conf, args)
    # `BATCLI` prints a command failure on stderr, never a traceback, so
    # stdout carries only command output.
    except Exception as exp:  # noqa: BLE001
        print(exp, file=sys.stderr)
        sys.exit(1)
    sys.exit(0)


def argparser():
    p = ArgumentParser(
        description=MESSAGES['cli.description'],
        usage=MESSAGES['cli.usage'],
    )
    p.set_defaults(func=get_help(p))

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

    commands = p.add_subparsers(
        title=MESSAGES['cli.commands.title'],
        description=MESSAGES['cli.commands.description'],
    )
    view = commands.add_parser(
        'view',
        description=MESSAGES['view.description'],
        help=MESSAGES['view.help'],
    )
    view.set_defaults(func=Commands.view)
    # A config option takes its dotted config path as `dest` and no default:
    # batconf takes the first truthy source, so a default shadows the
    # environment and the file. A command input takes a bare `dest`.
    view.add_argument(
        '--all',
        dest='show_all',
        action='store_true',
        help=MESSAGES['view.all.help'],
    )
    view.add_argument(
        '--top',
        dest=f'{CONFIG_ROOT}.view.top',
        type=checked_count,
        help=MESSAGES['view.top.help'],
    )
    view.add_argument(
        '--format',
        dest=f'{CONFIG_ROOT}.format',
        choices=FORMATS,
        help=MESSAGES['view.format.help'],
    )

    add = commands.add_parser(
        'add',
        description=MESSAGES['add.description'],
        help=MESSAGES['add.help'],
    )
    add.set_defaults(func=Commands.add)
    add.add_argument(
        'list_name',
        metavar=MESSAGES['add.list.metavar'],
        help=MESSAGES['add.list.help'],
    )
    add.add_argument(
        'title',
        metavar=MESSAGES['add.title.metavar'],
        help=MESSAGES['add.title.help'],
    )
    add.add_argument(
        '-p',
        '--priority',
        help=MESSAGES['add.priority.help'],
    )
    add.add_argument(
        '--loe',
        help=MESSAGES['add.loe.help'],
    )
    add.add_argument(
        '--due',
        help=MESSAGES['add.due.help'],
    )
    add.add_argument(
        '--repeat',
        help=MESSAGES['add.repeat.help'],
    )
    add.add_argument(
        '--tags',
        help=MESSAGES['add.tags.help'],
    )
    add.add_argument(
        '--parent',
        help=MESSAGES['add.parent.help'],
    )
    add.add_argument(
        '--description',
        help=MESSAGES['add.description.help'],
    )
    add.add_argument(
        '--attrs',
        help=MESSAGES['add.attrs.help'],
    )
    add.add_argument(
        '--note',
        help=MESSAGES['add.note.help'],
    )

    show = commands.add_parser(
        'show',
        description=MESSAGES['show.description'],
        help=MESSAGES['show.help'],
    )
    show.set_defaults(func=Commands.show)
    show.add_argument(
        'selector',
        metavar=MESSAGES['show.selector.metavar'],
        help=MESSAGES['show.selector.help'],
    )
    show.add_argument(
        '--format',
        dest=f'{CONFIG_ROOT}.format',
        choices=FORMATS,
        help=MESSAGES['show.format.help'],
    )

    history = commands.add_parser(
        'history',
        description=MESSAGES['history.description'],
        help=MESSAGES['history.help'],
    )
    history.set_defaults(func=Commands.history)
    history.add_argument(
        'selector',
        metavar=MESSAGES['history.selector.metavar'],
        help=MESSAGES['history.selector.help'],
    )
    history.add_argument(
        '--format',
        dest=f'{CONFIG_ROOT}.format',
        choices=FORMATS,
        help=MESSAGES['history.format.help'],
    )

    update = commands.add_parser(
        'update',
        description=MESSAGES['update.description'],
        help=MESSAGES['update.help'],
    )
    update.set_defaults(func=Commands.update)
    update.add_argument(
        'selector',
        metavar=MESSAGES['update.selector.metavar'],
        help=MESSAGES['update.selector.help'],
    )
    update.add_argument(
        '-p',
        '--priority',
        help=MESSAGES['update.priority.help'],
    )
    update.add_argument(
        '--due',
        help=MESSAGES['update.due.help'],
    )
    update.add_argument(
        '--repeat',
        help=MESSAGES['update.repeat.help'],
    )
    update.add_argument(
        '--tags',
        help=MESSAGES['update.tags.help'],
    )
    update.add_argument(
        '--title',
        help=MESSAGES['update.title.help'],
    )
    update.add_argument(
        '--description',
        help=MESSAGES['update.description.help'],
    )
    update.add_argument(
        '--attrs',
        help=MESSAGES['update.attrs.help'],
    )
    update.add_argument(
        '--note',
        help=MESSAGES['update.note.help'],
    )
    update.add_argument(
        '--list',
        dest='list_name',
        help=MESSAGES['update.list.help'],
    )
    update.add_argument(
        '--with-subtasks',
        action='store_true',
        help=MESSAGES['update.with_subtasks.help'],
    )

    done = commands.add_parser(
        'done',
        description=MESSAGES['done.description'],
        help=MESSAGES['done.help'],
    )
    done.set_defaults(func=Commands.done)
    done.add_argument(
        'selector',
        metavar=MESSAGES['done.selector.metavar'],
        help=MESSAGES['done.selector.help'],
    )
    done.add_argument(
        '--date',
        help=MESSAGES['done.date.help'],
    )
    done.add_argument(
        '--scratch',
        action='store_true',
        help=MESSAGES['done.scratch.help'],
    )
    done.add_argument(
        '--attrs',
        help=MESSAGES['done.attrs.help'],
    )
    done.add_argument(
        '--note',
        help=MESSAGES['done.note.help'],
    )

    note = commands.add_parser(
        'note',
        description=MESSAGES['note.description'],
        help=MESSAGES['note.help'],
    )
    note.set_defaults(func=Commands.note)
    note.add_argument(
        'selector',
        metavar=MESSAGES['note.selector.metavar'],
        help=MESSAGES['note.selector.help'],
    )
    note.add_argument(
        'text',
        nargs='?',
        metavar=MESSAGES['note.text.metavar'],
        help=MESSAGES['note.text.help'],
    )
    note.add_argument(
        '--attrs',
        help=MESSAGES['note.attrs.help'],
    )

    backfill = commands.add_parser(
        'backfill',
        description=MESSAGES['backfill.description'],
        help=MESSAGES['backfill.help'],
    )
    backfill.set_defaults(func=Commands.backfill)

    completed = commands.add_parser(
        'completed',
        description=MESSAGES['completed.description'],
        help=MESSAGES['completed.help'],
    )
    completed.set_defaults(func=Commands.completed)
    completed.add_argument(
        'period',
        nargs='?',
        choices=PERIODS,
        default=DEFAULT_PERIOD,
        metavar=MESSAGES['completed.period.metavar'],
        help=MESSAGES['completed.period.help'],
    )
    completed.add_argument(
        '--format',
        dest=f'{CONFIG_ROOT}.format',
        choices=FORMATS,
        help=MESSAGES['completed.format.help'],
    )

    skill = commands.add_parser(
        'skill',
        description=MESSAGES['skill.description'],
        help=MESSAGES['skill.help'],
    )
    skill.set_defaults(func=Commands.skill)

    return p


def checked_count(value: str) -> str:
    """Check a count given on the command line; it stays a string.

    Every configuration value is a string, whichever source carries it.

    Raises
    ------
    ArgumentTypeError
        The value is not a whole number of one or more.
    """
    try:
        item_count(value)
    except ValueError as exp:
        raise ArgumentTypeError(str(exp)) from exp
    return value


def get_help(parser):
    def help(conf, args):
        parser.print_help()

    return help


class Commands:
    @staticmethod
    def add(conf, args):
        now = datetime.now(time_zone(conf))
        print(
            add_item(
                conf,
                now,
                list_name=args.list_name,
                title=args.title,
                parent=args.parent,
                priority=args.priority,
                loe=args.loe,
                due=args.due,
                repeat=args.repeat,
                tags=args.tags,
                description=args.description,
                attrs=args.attrs,
                note=args.note,
            )
        )

    @staticmethod
    def show(conf, args):
        now = datetime.now(time_zone(conf))
        print(get_item(conf, now, selector=args.selector))

    @staticmethod
    def history(conf, args):
        now = datetime.now(time_zone(conf))
        print(get_history(conf, now, selector=args.selector))

    @staticmethod
    def update(conf, args):
        now = datetime.now(time_zone(conf))
        print(
            update_item(
                conf,
                now,
                selector=args.selector,
                title=args.title,
                priority=args.priority,
                due=args.due,
                repeat=args.repeat,
                tags=args.tags,
                description=args.description,
                attrs=args.attrs,
                note=args.note,
                list_name=args.list_name,
                with_subtasks=args.with_subtasks,
            )
        )

    @staticmethod
    def done(conf, args):
        now = datetime.now(time_zone(conf))
        print(
            complete_item(
                conf,
                now,
                selector=args.selector,
                date=args.date,
                scratch=args.scratch,
                attrs=args.attrs,
                note=args.note,
            )
        )

    @staticmethod
    def note(conf, args):
        now = datetime.now(time_zone(conf))
        print(
            annotate_item(
                conf,
                now,
                selector=args.selector,
                text=args.text,
                attrs=args.attrs,
            )
        )

    @staticmethod
    def backfill(conf, args):
        now = datetime.now(time_zone(conf))
        print(backfill_items(conf, now))

    @staticmethod
    def view(conf, args):
        now = datetime.now(time_zone(conf))
        print(get_view(conf, now, show_all=args.show_all))

    @staticmethod
    def completed(conf, args):
        now = datetime.now(time_zone(conf))
        print(get_completed(conf, now, period=args.period))

    @staticmethod
    def skill(conf, args):
        print(get_manual())

    @staticmethod
    def set_log_level(conf):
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
    raise NotImplementedError
