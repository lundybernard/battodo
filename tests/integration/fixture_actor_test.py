"""The names of writers that the fixtures and the golden files hold."""

import re
from pathlib import Path
from unittest import TestCase

import battodo

# A quoted name after `:` or `=`, in JSON, Python or TOML. The word before
# it holds `actor` or `pw_name`, after no letter. A suffix, a `]` and an
# annotation without a comma or a quote can follow. A name passed by
# position does not match.
QUOTED_RE = re.compile(
    r"""
    (?<![a-z])(?:actor|pw_name)\w*\\?['"]?\]?   # not the end of `factor`
    \s*(?::|(?::[^=,'"\n]*)?=)\s*
    \\?(?P<quote>['"])(?P<name>.*?)\\?(?P=quote)
    """,
    re.IGNORECASE | re.VERBOSE,
)
# A name without quotes, as a shell line sets it.
BARE_RE = re.compile(r'BATTODO_ACTOR=(?P<name>[\w.@+-]+)')
# Invented names. The empty value counts as absent, and a write refuses
# the one with a space. `BATTODO_ACTOR` is the value of `ACTOR_VAR`.
DECLARED = {
    'agent',
    'import',
    'a-writer',
    'another-writer',
    'an-account',
    'a writer',
    '',
    'BATTODO_ACTOR',
}
ROOTS = (Path(__file__).parents[1], Path(battodo.__file__).parent)


class FixtureActorTests(TestCase):
    """No file of a test names an account of the machine that wrote it."""

    def test_actor(t) -> None:
        named: dict[str, set[str]] = {}
        for root in ROOTS:
            for path in filter(Path.is_file, root.rglob('*.*')):
                # Mutmut keeps a hash for each function here: `actor` too.
                if path.name.endswith('.py.meta'):
                    continue
                text = path.read_text(encoding='utf-8', errors='replace')
                for pattern in (QUOTED_RE, BARE_RE):
                    for match in pattern.finditer(text):
                        named.setdefault(match['name'], set()).add(path.name)

        undeclared = {
            name: files
            for name, files in named.items()
                if name not in DECLARED
        }  # fmt: skip
        t.assertEqual(undeclared, {})
        # The pattern finds the values, so an empty result means something.
        t.assertLessEqual(
            {'agent', 'import', 'a-writer', 'an-account'}, named.keys()
        )
