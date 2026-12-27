"""CLI tests for the author that a new journal record names."""

from os import environ, geteuid
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from battodo.journal import Journal
from tests.environment import ACTOR_VAR, CLOCK, NOW, SOURCE_VAR
from tests.sources import held, source_dir

from .cli_runner import run_cli


class AuthorTests(TestCase):
    """CLI tests for the writer of the record that a command adds."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        ret = t.run_as('a-writer', CREATE)
        t.assertEqual(ret[1:], ('', 0))

    def run_as(t, actor: str, args: list[str]) -> tuple[str, str, int]:
        """Run a command with `actor` as the configured name."""
        env = {SOURCE_VAR: str(t.source), ACTOR_VAR: actor}
        return run_cli(args, env)

    def test_configured(t) -> None:
        _, err, code = t.run_as('another-writer', ADD)

        create, add = Journal(t.source).events
        t.assertEqual((err, code), ('', 0))
        t.assertEqual(create['metadata']['actor'], 'a-writer')
        t.assertEqual(add['metadata']['actor'], 'another-writer')

    def test_metadata(t) -> None:
        (create,) = Journal(t.source).events
        t.assertEqual(
            create['metadata'],
            {
                'actor': 'a-writer',
                'front_end': 'cli',
                'source_file': 'a-list.md',
            },
        )

    @patch('battodo.author.getpwuid', autospec=True)
    def test_account(t, getpwuid: MagicMock) -> None:
        """No variable of the environment names the account."""
        account = Mock(spec=['pw_name'], pw_name='an-account')
        getpwuid.return_value = account
        others = ('LOGNAME', 'USER', 'LNAME', 'USERNAME', 'SUDO_USER')
        t.enterContext(patch.dict(environ, dict.fromkeys(others, 'another')))

        # An empty value is no name.
        _, err, code = t.run_as('', ADD)

        add = Journal(t.source).events[-1]
        t.assertEqual((err, code), ('', 0))
        t.assertEqual(add['metadata']['actor'], 'an-account')
        getpwuid.assert_called_once_with(geteuid())

    @patch(CLOCK, autospec=True)
    def test_refused(t, clock: MagicMock) -> None:
        clock.now.return_value = NOW
        before = held(t.source)

        with t.subTest('a write stops, and writes nothing'):
            out, err, code = t.run_as('a writer', ADD)

            t.assertEqual((out, code), ('', 1))
            t.assertEqual(
                err,
                'actor must hold 1 to 64 ASCII letters, digits or ._@+-, '
                "and not start with one of .@+-: 'a writer'\n",
            )
            t.assertEqual(held(t.source), before)

        with t.subTest('a read gives its answer'):
            expected = t.run_as('a-writer', ['view'])
            ret = t.run_as('a writer', ['view'])
            t.assertEqual(ret, expected)


CREATE = ['list', 'a-list', 'create']
ADD = ['list', 'a-list', 'add', 'A task']
