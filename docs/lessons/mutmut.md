# mutmut lessons

Findings from battodo's use of mutmut 3, grouped by status. Upstream state
read 2026-10-19 at mutmut 3.8.0 (`HISTORY.rst`). battodo locks 3.8.0
(`pixi.lock`).

## Open

- The copy step fails on a destination file that another user owns.
  `shutil.copy` runs `copystat`, which raises `PermissionError` even
  with group write on the directory. battodo works around it in the
  `_mutate` task of `pyproject.toml`. An upstream issue is optional.
- Only `rm -rf mutants/` gives a cold run. The cache is mtime-based on
  the copies, and a delete of `mutmut-stats.json` alone remaps only the
  new test ids. Why: a stale survivor list reads as a real result.
  Re-check on 3.8.0, which drops obsolete test ids (#564).

## Worked around in battodo

- mutmut 3.8.0 makes no mutant for a decorated function, except one whose
  lone decorator is `@staticmethod` or `@classmethod`. On 2026-12-23, this
  rule skips 465 of the 667 functions of `battodo/`, and nothing reports
  it (#235). `scripts/mutmut_properties.py`, which the `mutate` task runs,
  adds the bodies of `@property` and `@cached_property`. A function with
  another decorator, such as `@contextmanager`, or with two decorators
  still has no mutant.
  - Upstream state, read 2026-12-23: support for `@property` merged on
    2026-12-14 (#387, closed) and is not released. `@cached_property`
    stays skipped. After the release, remove the `@property` part of the
    script, keep the `@cached_property` part, and move the version check
    and the bound in `pyproject.toml` to that release. The weekly run
    with the newest dependencies obeys the bound, so it never meets
    mutmut 3.9: a maintainer checks for the release by hand.
  - Do not use `mutmut apply` on a property. The mutated copy has no
    decorator, so the command writes the property back as a method.
  - A control run checks the script. Replace
    `file_mutation.mutation_operators` with one operator that returns an
    equal copy of each `return` statement, and start without `mutants/`.
    Every mutant must then survive, because none changes the code. Remove
    `mutants/` after the run.
- mutmut 3.8.0 has no option that splits a run over several machines. With
  `MUTATION_SHARE=<number>/<count>`, the script gives mutmut one share of the
  mutants (#367). `mutmut results` still lists the mutants of the other
  shares, as `not checked`, so read the report at the end of the run.
- Without saved stats, mutmut 3.8.0 runs the whole suite two times before
  the first mutant: a stats run, then a clean run. No option turns the clean
  run off. In a share, the script skips it after a full stats run, because
  mutmut stops when a test of that run fails (#367). A share that reuses
  saved stats keeps it.
  - A run without a share always keeps the clean run, because the gate of
    the final review, the run on the changed modules, has no share. The full
    run of `final-check` has none either, and the nightly run has shares. A
    clean run after a stats run reports a test that fails on its second run
    in one process. Such a test counts each mutant that it covers as caught,
    and a share does not report it.
  - With saved stats, the clean run is the first run of each test, so it
    does not report such a test. Remove or move aside `mutants/` before the
    run of the final review.

## Resolved upstream

- `do_not_mutate` was file-level only. mutmut `main` has
  `# pragma: no mutate` for a line, a block, and a start/end region;
  3.8.0 fixes its edge cases (#554, #559).
- Decorated classes were skipped whole (`TaskNode`, a `@dataclass`).
  Fixed in 3.8.0 (#480, #539). Resolved by mutmut 3.8.0 (PR #133).
- A test under `patch.dict(os.environ, ..., clear=True)` removed
  `MUTANT_UNDER_TEST`, so it ran the original code against every
  mutant. Fixed in 3.8.0 (#511, #552). battodo's fixtures remove only
  the battodo variables (`tests/environment.py`, #123). Resolved by
  mutmut 3.8.0 (PR #133).
