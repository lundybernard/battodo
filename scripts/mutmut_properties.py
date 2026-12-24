#!/usr/bin/env python
"""Run mutmut with the bodies of properties under mutation.

Usage: scripts/mutmut_properties.py <mutmut arguments>

mutmut 3.8 makes no mutant for a `@property` or a `@cached_property`. The
script replaces two functions of mutmut in memory, so that it does. The
installed package does not change. The script exits with an error when
mutmut is not a 3.8 release, or when one of the two functions is missing
or has other parameters.
"""

import sys
from collections.abc import Callable
from importlib.metadata import version
from inspect import signature
from operator import attrgetter
from typing import Any, NoReturn


def _stop(reason: str) -> NoReturn:
    """Exit with `reason` and with what to do about it."""
    sys.exit(
        f'scripts/mutmut_properties.py: {reason}.\n'
        'The script replaces two functions of mutmut 3.8. Adapt it to the '
        'installed mutmut.\nSee docs/lessons/mutmut.md and issue #235.'
    )


# Another release can move a module, so a failed import is also a stop.
try:
    import libcst as cst
    from mutmut.__main__ import cli
    from mutmut.mutation import file_mutation
except ImportError as error:
    _stop(f'the import of mutmut failed: {error}')

PROPERTY_DECORATORS = ('property', 'cached_property')
# Each replaced function of `file_mutation`, with its parameters.
REPLACED = {
    'MutationVisitor._skip_node_and_children': ['self', 'node'],
    'function_trampoline_arrangement': ['function', 'mutants', 'class_name'],
}


def main() -> None:
    """Run mutmut on the arguments of the command line."""
    _check_mutmut()
    _mutate_properties()
    cli()


def _check_mutmut() -> None:
    """Stop unless the script fits the installed mutmut."""
    installed = version('mutmut')
    if not installed.startswith('3.8.'):
        _stop(f'mutmut {installed} is not a 3.8 release')
    for name, parameters in REPLACED.items():
        try:
            function = attrgetter(name)(file_mutation)
        except AttributeError:
            _stop(f'mutmut {installed} has no {name}')
        if list(signature(function).parameters) != parameters:
            _stop(f'{name} of mutmut {installed} has other parameters')


def _mutate_properties() -> None:
    """Replace the two functions of mutmut."""
    visitor: Any = file_mutation.MutationVisitor
    visitor._skip_node_and_children = _keep_properties(
        visitor._skip_node_and_children
    )
    file_mutation.function_trampoline_arrangement = _undecorate_copies(
        file_mutation.function_trampoline_arrangement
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


if __name__ == '__main__':
    main()
