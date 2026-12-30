"""Tests for `scripts/mutmut_properties.py`.

Each test runs the script on a stand-in for mutmut, because only the
mutation environment holds mutmut.
"""

import sys
from contextlib import redirect_stdout
from fnmatch import fnmatch
from io import StringIO
from itertools import chain
from os import environ
from pathlib import Path
from runpy import run_path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import TestCase
from unittest.mock import patch

SCRIPT = Path(__file__).parents[2] / 'scripts' / 'mutmut_properties.py'
ADVICE = (
    'The script replaces functions of mutmut 3.8. Adapt it to the '
    'installed mutmut.\nSee docs/lessons/mutmut.md and issue #235.'
)


class ShareTests(TestCase):
    """CLI tests for the share of scripts/mutmut_properties.py."""

    def setUp(t) -> None:
        t.names = [
            f'{function}__mutmut_{number}'
            for function in ('slow', 'fast')
            for number in range(1, 11)
        ]
        t.codes: dict[str, int | None] = dict.fromkeys(t.names, 1)

    def test_selection(t) -> None:
        for share in (None, ''):
            with t.subTest('every mutant without a share', share=share):
                ret = selection(t.codes, share)
                t.assertEqual(sorted(ret), sorted(t.names))

        with t.subTest('each mutant in one of the shares'):
            shares = four_shares(t.codes)
            t.assertEqual(sorted(chain(*shares)), sorted(t.names))

        with t.subTest('the mutants of a slow function in every share'):
            shares = four_shares(t.codes)

            slow = [
                sum(name.startswith('slow') for name in share)
                for share in shares
            ]
            t.assertEqual(sorted(slow), [2, 2, 3, 3])

        with t.subTest('the same shares for another order of the mutants'):
            shares = four_shares(t.codes)
            reordered = four_shares(dict(reversed(t.codes.items())))
            t.assertEqual(reordered, shares)

        with t.subTest('fewer mutants than shares'):
            shares = four_shares({'one': 1, 'two': 1})
            t.assertEqual(shares, [['one'], ['two'], [], []])

        with t.subTest('a share of the mutants that a glob names'):
            mutmut = MutmutMain(codes=t.codes, mutant_names=('slow*',))

            out, code = run_script(mutmut, '1/4')

            t.assertEqual(
                mutmut.tested,
                ['slow__mutmut_1', 'slow__mutmut_4', 'slow__mutmut_8'],
            )
            t.assertEqual(
                out.splitlines()[-1:],
                ['Share 1/4: 3 of 10 mutants, 0 uncaught, 0 untested'],
            )
            t.assertEqual(code, 0)

    def test_report(t) -> None:
        t.codes = {
            '1_caught': 1,
            '2_survived': 0,
            '3_timeout': 36,
            '4_caught': 1,
            '5_survived': 0,
            '6_caught': 1,
        }

        with t.subTest('names each uncaught mutant of the share'):
            out, code = run_script(MutmutMain(codes=t.codes), '1/2')

            t.assertEqual(
                out.splitlines()[-3:],
                [
                    'Share 1/2: 3 of 6 mutants, 2 uncaught, 0 untested',
                    '    3_timeout: timeout',
                    '    5_survived: survived',
                ],
            )
            t.assertEqual(code, 0)

        with t.subTest('names no mutant of another share'):
            out, code = run_script(MutmutMain(codes=t.codes), '4/6')

            t.assertEqual(
                out.splitlines()[-1:],
                ['Share 4/6: 1 of 6 mutants, 0 uncaught, 0 untested'],
            )
            t.assertEqual(code, 0)

        with t.subTest('covers every mutant without a share'):
            out, code = run_script(MutmutMain(codes=t.codes))

            t.assertEqual(
                out.splitlines(),
                [
                    'Share 1/1: 6 of 6 mutants, 3 uncaught, 0 untested',
                    '    2_survived: survived',
                    '    3_timeout: timeout',
                    '    5_survived: survived',
                ],
            )
            t.assertEqual(code, 0)

        with t.subTest('counts the untested mutants of each module'):
            t.codes = {
                'pkg.two_untested.x_f__1': 33,
                'pkg.two_untested.x_g__1': 33,
                'pkg.survived.x_h__1': 0,
                'pkg.one_untested.x_i__1': 33,
            }

            out, code = run_script(MutmutMain(codes=t.codes))

            t.assertEqual(
                out.splitlines(),
                [
                    'Share 1/1: 4 of 4 mutants, 1 uncaught, 3 untested',
                    '    pkg.survived.x_h__1: survived',
                    '    pkg.one_untested: 1 untested',
                    '    pkg.two_untested: 2 untested',
                ],
            )
            t.assertEqual(code, 0)

    def test_refused_share(t) -> None:
        for share in ('0/4', '5/4', '1/0', 'x', '1', '-1/4', '1/4/2'):
            with t.subTest(share):
                mutmut = MutmutMain(codes=t.codes)

                out, code = run_script(mutmut, share)

                t.assertEqual(
                    code,
                    f'scripts/mutmut_properties.py: MUTATION_SHARE {share!r} '
                    'is not a share; write <number>/<count>, such as 1/4',
                )
                t.assertEqual((out, mutmut.tested), ('', []))


class CleanRunTests(TestCase):
    """CLI tests for the clean run of scripts/mutmut_properties.py."""

    def setUp(t) -> None:
        t.codes: dict[str, int | None] = {'caught': 1}

    def test_clean_run(t) -> None:
        with t.subTest('skipped in a share after a full stats run'):
            mutmut = MutmutMain(codes=t.codes)

            out, code = run_script(mutmut, '1/1')

            t.assertEqual(mutmut.runner.runs, ['stats'])
            t.assertEqual(
                out.splitlines(),
                [
                    'Skipping the clean run: the stats run passed every test',
                    'Share 1/1: 1 of 1 mutants, 0 uncaught, 0 untested',
                ],
            )
            t.assertEqual((mutmut.tested, code), (['caught'], 0))

        with t.subTest('kept without a share'):
            mutmut = MutmutMain(codes=t.codes)

            _, code = run_script(mutmut)

            t.assertEqual(mutmut.runner.runs, ['stats', 'clean'])
            t.assertEqual(code, 0)

        with t.subTest('kept in a share that reuses saved stats'):
            mutmut = MutmutMain(codes=t.codes, saved_stats=True)

            _, code = run_script(mutmut, '1/1')

            t.assertEqual(mutmut.runner.runs, ['clean'])
            t.assertEqual(code, 0)

        with t.subTest('kept in a share that adds new tests to saved stats'):
            mutmut = MutmutMain(
                codes=t.codes, saved_stats=True, new_tests={'new'}
            )

            _, code = run_script(mutmut, '1/1')

            t.assertEqual(mutmut.runner.runs, ['stats', 'clean'])
            t.assertEqual(code, 0)

        with t.subTest('not reached in a share when the stats run fails'):
            mutmut = MutmutMain(codes=t.codes, stats_code=1)

            out, code = run_script(mutmut, '1/1')

            t.assertEqual(mutmut.runner.runs, ['stats'])
            t.assertEqual((out, mutmut.tested, code), ('', [], 1))


class CheckMutmutTests(TestCase):
    """CLI tests for the check of mutmut in scripts/mutmut_properties.py."""

    def setUp(t) -> None:
        t.mutmut = MutmutMain(codes={'caught': 1})

    def test_missing_function(t) -> None:
        for owner, name, path in (
            (
                MutmutMain,
                'collect_source_file_mutation_data',
                'collect_source_file_mutation_data',
            ),
            (MutmutMain, '_run', '_run'),
            (MutmutMain, 'run_stats_collection', 'run_stats_collection'),
            (Runner, 'run_clean_tests', 'MutantRunner.run_clean_tests'),
        ):
            with t.subTest(path), patch.object(owner, name, autospec=True):
                delattr(owner, name)

                _, code = run_script(t.mutmut)

                t.assertEqual(
                    code,
                    'scripts/mutmut_properties.py: mutmut 3.8.0 has no '
                    f'{path}.\n{ADVICE}',
                )
                t.assertEqual(t.mutmut.tested, [])

    def test_other_parameters(t) -> None:
        def run(self: Any, names: Any, max_children: Any) -> None:
            """A `_run` with another name for its first parameter."""

        with patch.object(MutmutMain, '_run', new=run):
            _, code = run_script(t.mutmut)

        t.assertEqual(
            code,
            'scripts/mutmut_properties.py: _run of mutmut 3.8.0 has other '
            f'parameters.\n{ADVICE}',
        )

    def test_other_release(t) -> None:
        _, code = run_script(t.mutmut, release='3.9.0')

        t.assertEqual(
            code,
            'scripts/mutmut_properties.py: mutmut 3.9.0 is not a 3.8 '
            f'release.\n{ADVICE}',
        )
        t.assertEqual(t.mutmut.tested, [])


class Runner:
    """A stand-in for a runner of mutmut. It records its suite runs."""

    def __init__(self) -> None:
        self.runs: list[str] = []

    def run_clean_tests(self, tests: Any) -> int:
        self.runs.append('clean')
        return 0


class MutmutMain(ModuleType):
    """A stand-in for `mutmut.__main__`: the steps of `mutmut run`."""

    MutantRunner = Runner

    def __init__(
        self,
        codes: dict[str, int | None],
        mutant_names: tuple[str, ...] = (),
        saved_stats: bool = False,
        new_tests: set[str] | None = None,
        stats_code: int = 0,
    ) -> None:
        super().__init__('mutmut.__main__')
        self.runner = Runner()
        self._saved_stats = saved_stats
        self._new_tests = new_tests
        self._stats_code = stats_code
        self.status_by_exit_code = {
            0: 'survived',
            1: 'killed',
            33: 'no tests',
            36: 'timeout',
        }
        self.tested: list[str] = []
        self._codes = codes
        self._mutant_names = mutant_names

    def cli(self) -> None:
        self._run(self._mutant_names, None)
        sys.exit(0)

    def _run(self, mutant_names: Any, max_children: Any) -> None:
        if not self._saved_stats:
            self.run_stats_collection(self.runner)
        elif self._new_tests:
            self.run_stats_collection(self.runner, tests=self._new_tests)
        mutants, _ = self.collect_source_file_mutation_data(
            mutant_names=mutant_names
        )
        if self.runner.run_clean_tests(tests=set()) != 0:
            sys.exit(1)
        for data, name, _ in mutants:
            data.exit_code_by_key[name] = self._codes[name]
            self.tested.append(name)

    def run_stats_collection(self, runner: Any, tests: Any = None) -> None:
        runner.runs.append('stats')
        if self._stats_code:
            sys.exit(self._stats_code)

    def collect_source_file_mutation_data(self, *, mutant_names: Any) -> Any:
        data = SimpleNamespace(exit_code_by_key=dict.fromkeys(self._codes))
        mutants = [
            (data, name, None)
            for name in self._codes
                if not mutant_names
                or any(fnmatch(name, glob) for glob in mutant_names)
        ]  # fmt: skip
        return mutants, {'path': data}


class MutationVisitor:
    """A stand-in for the visitor that finds the mutants of a file."""

    def _skip_node_and_children(self, node: Any) -> bool:
        return False


def function_trampoline_arrangement(
    function: Any, mutants: Any, class_name: Any
) -> None:
    """A stand-in for the function that arranges the mutants."""


def four_shares(codes: dict[str, int | None]) -> list[list[str]]:
    """The mutants of each share from 1/4 to 4/4."""
    return [selection(codes, f'{number}/4') for number in range(1, 5)]


def selection(codes: dict[str, int | None], share: str | None) -> list[str]:
    """The mutants that a run of the share tests, in the order of the run."""
    mutmut = MutmutMain(codes=codes)
    run_script(mutmut, share)
    return mutmut.tested


def run_script(
    mutmut_main: MutmutMain, share: str | None = None, release: str = '3.8.0'
) -> tuple[str, Any]:
    """Run the script on the stand-in. Returns stdout and the exit code.

    A `share` of None runs it without the variable MUTATION_SHARE, which
    the environment of the test run can hold.
    """
    out = StringIO()
    with (
        patch.dict('sys.modules', stand_ins(mutmut_main)),
        patch.dict('os.environ', MUTATION_SHARE=share or ''),
        patch('importlib.metadata.version', autospec=True) as version,
        redirect_stdout(out),
    ):
        version.return_value = release
        if share is None:
            del environ['MUTATION_SHARE']
        try:
            run_path(str(SCRIPT), run_name='__main__')
        except SystemExit as exit:
            return out.getvalue(), exit.code
    return out.getvalue(), None


def stand_ins(mutmut_main: MutmutMain) -> dict[str, ModuleType]:
    """The modules that the script imports, by name."""
    file_mutation = module(
        'mutmut.mutation.file_mutation',
        MutationVisitor=type('MutationVisitor', (MutationVisitor,), {}),
        function_trampoline_arrangement=function_trampoline_arrangement,
    )
    return {
        'libcst': module(
            'libcst', CSTNode=object, FunctionDef=object, Name=object
        ),
        'mutmut': module('mutmut', __main__=mutmut_main),
        'mutmut.__main__': mutmut_main,
        'mutmut.mutation': module(
            'mutmut.mutation', file_mutation=file_mutation
        ),
        'mutmut.mutation.file_mutation': file_mutation,
    }


def module(name: str, **members: Any) -> ModuleType:
    """A module that holds the members."""
    built = ModuleType(name)
    vars(built).update(members)
    return built
