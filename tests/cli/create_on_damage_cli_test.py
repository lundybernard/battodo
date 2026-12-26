"""CLI tests for the create of a list on a journal with a damaged line."""

from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.sources import held, source_dir

from .cli_runner import run_cli


class CreateOnDamageTests(TestCase):
    """CLI tests for `btodo list <list> create` on a damaged journal."""

    maxDiff = None

    def test_refusal(t) -> None:
        source = source_dir(t)
        env = {SOURCE_VAR: str(source)}
        log = source / '.journal' / 'log.jsonl'
        create = ['list', 'a-lost-list', 'create']
        for args in (['list', 'a-kept-list', 'create'], create):
            run_cli(args, env)
        kept, lost = log.read_text(encoding='utf-8').splitlines()
        # Each case: the journal, and the number of its damaged line, which
        # has no last bracket.
        cases = {
            'no other import': (f'{lost[:-1]}\n', 1),
            'below a whole import': (f'{kept}\n{lost[:-1]}\n', 2),
        }
        for name, (journal, line) in cases.items():
            with t.subTest(f'{name}: refused, and no file changes'):
                log.write_text(journal, encoding='utf-8')
                # Only the damaged record can then say that the list exists.
                (source / 'a-lost-list.md').unlink(missing_ok=True)
                before = held(source)

                out, err, code = run_cli(create, env)

                t.assertEqual((out, code), ('', 1))
                # The lines above it warn about the journal and its lists.
                t.assertEqual(
                    err.splitlines()[-1],
                    "the list 'a-lost-list' is not created; a create reads "
                    f'the journal, and these lines of {log} are '
                    f'unreadable: {line}',
                )
                t.assertEqual(held(source), before)
