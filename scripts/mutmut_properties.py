#!/usr/bin/env python
"""Run mutmut with the bodies of properties under mutation.

Usage: [MUTATION_SHARE=<number>/<count>] scripts/mutmut_properties.py
       <mutmut arguments>

A report ends the run. It names each uncaught mutant with its status: a test
reaches it, but no test fails. After an interrupted run, it also names each
mutant that is `not checked`. It counts, for each module, the untested
mutants, which no test reaches.

MUTATION_SHARE=1/4 runs the first of four equal shares of the mutants, and
the report covers that share. The four shares together hold every mutant.
Without the variable, or with an empty one, the script runs every mutant,
and the report names the share 1/1.

Without saved stats, mutmut runs the selected tests two times before the
first mutant: a stats run, then a clean run. A run with MUTATION_SHARE skips
the clean run after a full stats run that passed. A run without the variable
keeps it, because a clean run after a stats run reports a test that fails on
its second run in one process.

mutmut 3.8 makes no mutant for a `@property` or a `@cached_property`. The
script replaces functions of mutmut in memory, so that it does. The
installed package does not change. The script exits with an error when
mutmut is not a 3.8 release, or when one of the functions is missing or has
other parameters.
"""

import sys
from collections import Counter
from collections.abc import Callable
from importlib.metadata import version
from inspect import signature
from operator import attrgetter, itemgetter
from os import environ
from re import fullmatch
from typing import Any, NoReturn


def _stop(reason: str) -> NoReturn:
    """Exit with `reason` and with what to do about it."""
    sys.exit(
        f'scripts/mutmut_properties.py: {reason}.\n'
        'The script replaces functions of mutmut 3.8. Adapt it to the '
        'installed mutmut.\nSee docs/lessons/mutmut.md and issue #235.'
    )


# Another release can move a module, so a failed import is also a stop.
try:
    import libcst as cst
    from mutmut import __main__ as mutmut_main
    from mutmut.__main__ import status_by_exit_code
    from mutmut.mutation import file_mutation
except ImportError as error:
    _stop(f'the import of mutmut failed: {error}')

PROPERTY_DECORATORS = ('property', 'cached_property')
# Each replaced function, with its module and its parameters.
REPLACED: tuple[tuple[Any, str, list[str]], ...] = (
    (
        file_mutation,
        'MutationVisitor._skip_node_and_children',
        ['self', 'node'],
    ),
    (
        file_mutation,
        'function_trampoline_arrangement',
        ['function', 'mutants', 'class_name'],
    ),
    (mutmut_main, 'collect_source_file_mutation_data', ['mutant_names']),
    (mutmut_main, '_run', ['mutant_names', 'max_children']),
    (mutmut_main, 'run_stats_collection', ['runner', 'tests']),
    (mutmut_main, 'MutantRunner.run_clean_tests', ['self', 'tests']),
)


def main() -> None:
    """Run mutmut on the arguments of the command line."""
    named = environ.get('MUTATION_SHARE', '')
    share = _share(named or '1/1')
    _check_mutmut()
    _mutate_properties()
    _run_share(share)
    if named:
        _run_suite_once()
    mutmut_main.cli()


def _share(text: str) -> 'Share':
    """The share that `text` names."""
    found = fullmatch('([0-9]+)/([0-9]+)', text)
    number, count = map(int, found.groups()) if found else (0, 0)
    if not 1 <= number <= count:
        sys.exit(
            f'scripts/mutmut_properties.py: MUTATION_SHARE {text!r} is not a '
            'share; write <number>/<count>, such as 1/4'
        )
    return Share(number, count)


def _check_mutmut() -> None:
    """Stop unless the script fits the installed mutmut."""
    installed = version('mutmut')
    if not installed.startswith('3.8.'):
        _stop(f'mutmut {installed} is not a 3.8 release')
    for module, name, parameters in REPLACED:
        try:
            function = attrgetter(name)(module)
        except AttributeError:
            _stop(f'mutmut {installed} has no {name}')
        if list(signature(function).parameters) != parameters:
            _stop(f'{name} of mutmut {installed} has other parameters')


def _mutate_properties() -> None:
    """Replace the functions of mutmut that skip and arrange a property."""
    visitor: Any = file_mutation.MutationVisitor
    visitor._skip_node_and_children = _keep_properties(
        visitor._skip_node_and_children
    )
    file_mutation.function_trampoline_arrangement = _undecorate_copies(
        file_mutation.function_trampoline_arrangement
    )


def _run_share(share: 'Share') -> None:
    """Replace the functions of mutmut that select and run the mutants."""
    mutmut_main.collect_source_file_mutation_data = share.select(
        mutmut_main.collect_source_file_mutation_data
    )
    mutmut_main._run = share.report(mutmut_main._run)


def _run_suite_once() -> None:
    """Replace the stats run of mutmut with one that skips the clean run."""
    mutmut_main.run_stats_collection = _skip_clean_run(
        mutmut_main.run_stats_collection
    )


def _keep_properties(skips: Callable[..., bool]) -> Callable[..., bool]:
    """Wrap the skip rule of mutmut, so that it keeps a property."""

    def skips_node(visitor: Any, node: cst.CSTNode) -> bool:
        return not _is_property(node) and skips(visitor, node)

    return skips_node


def _undecorate_copies(arrange: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap the arrangement of mutmut, so that a property works in it.

    mutmut generates an outer function, which picks a copy and calls it.
    The outer function keeps the decorator. A copy loses it, because a
    property object is not callable.
    """

    def arrangement(
        function: cst.FunctionDef, mutants: Any, class_name: str | None
    ) -> Any:
        declared, (outer, *copies), assigned, names = arrange(
            function, mutants, class_name
        )
        if _is_property(function):
            copies = [copy.with_changes(decorators=()) for copy in copies]
        return declared, [outer, *copies], assigned, names

    return arrangement


def _is_property(node: cst.CSTNode) -> bool:
    """Whether `node` is a function with one decorator, a property."""
    if not isinstance(node, cst.FunctionDef) or len(node.decorators) != 1:
        return False
    decorator = node.decorators[0].decorator
    return (
        isinstance(decorator, cst.Name)
        and decorator.value in PROPERTY_DECORATORS
    )


class Share:
    """One of `count` equal parts of the mutants, by its `number` from 1.

    A share takes each `count`-th mutant in the order of the names. That
    order keeps the mutants of a function together, so a slow function
    spreads over every share. The order does not use the run times, because
    each run cuts its share alone, and the times differ between the runs.
    """

    def __init__(self, number: int, count: int) -> None:
        self._number = number
        self._count = count
        # Each mutant as mutmut lists it: its file data, its name, its result.
        self._all: list[tuple[Any, str, Any]] = []

    def select(self, collect: Callable[..., Any]) -> Callable[..., Any]:
        """Wrap the list of the mutants, so that it holds the share only."""

        def collection(*, mutant_names: Any) -> Any:
            self._all, data_by_path = collect(mutant_names=mutant_names)
            return self._mutants, data_by_path

        return collection

    @property
    def _mutants(self) -> list[tuple[Any, str, Any]]:
        """The mutants of the share."""
        return self._by_name[self._number - 1 :: self._count]

    @property
    def _by_name(self) -> list[tuple[Any, str, Any]]:
        """Every mutant in the order of the names."""
        return sorted(self._all, key=itemgetter(1))

    def report(self, run: Callable[..., None]) -> Callable[..., None]:
        """Wrap the run of mutmut, so that a report on the share ends it."""

        def reported(mutant_names: Any, max_children: Any) -> None:
            run(mutant_names, max_children)
            print(self._summary, *self._uncaught, *self._untested, sep='\n')

        return reported

    @property
    def _summary(self) -> str:
        """The counts of the share."""
        return (
            f'Share {self._number}/{self._count}: {len(self._mutants)} of '
            f'{len(self._all)} mutants, {len(self._uncaught)} uncaught, '
            f'{self._untested_counts.total()} untested'
        )

    @property
    def _uncaught(self) -> list[str]:
        """A line for each mutant that is neither caught nor untested."""
        return [
            f'    {name}: {status}'
            for name, status in self._statuses
                if status not in ('killed', 'no tests')
        ]  # fmt: skip

    @property
    def _untested(self) -> list[str]:
        """A line for each module with mutants that no test reaches."""
        return [
            f'    {module}: {count} untested'
            for module, count in self._untested_counts.items()
        ]

    @property
    def _untested_counts(self) -> Counter[str]:
        """The number of mutants in each module that no test reaches."""
        return Counter(
            name.rpartition('.')[0]
            for name, status in self._statuses
                if status == 'no tests'
        )  # fmt: skip

    @property
    def _statuses(self) -> list[tuple[str, str]]:
        """The name and the status of each mutant of the share."""
        return [
            (name, status_by_exit_code[data.exit_code_by_key[name]])
            for data, name, _ in self._mutants
        ]


def _skip_clean_run(collect: Callable[..., None]) -> Callable[..., None]:
    """Wrap the stats run of mutmut, so that it replaces the clean run.

    mutmut exits when a test of the stats run fails. It gives no `tests` to
    a full stats run, and the new tests to a run that adds to saved stats.
    """

    def collection(runner: Any, tests: Any = None) -> None:
        collect(runner, tests)
        if tests is None:
            print('Skipping the clean run: the stats run passed every test')
            runner.run_clean_tests = _pass_clean_run

    return collection


def _pass_clean_run(tests: Any) -> int:
    """Report a clean run that passed, without a run."""
    return 0


if __name__ == '__main__':
    main()
