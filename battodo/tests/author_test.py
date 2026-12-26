from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from ..author import Author, RefusalError, known_actor, known_front_end

SRC = 'battodo.author'


class AuthorTests(TestCase):
    """Unit tests for battodo.author.Author."""

    @patch(f'{SRC}.getpwuid', autospec=True)
    @patch(f'{SRC}.geteuid', autospec=True)
    def test_from_config(t, geteuid: Mock, getpwuid: Mock) -> None:
        geteuid.return_value = 1000

        with t.subTest('a configured name'):
            conf: Any = Mock(spec=['actor'], actor='a-writer')

            ret = Author.from_config(conf, 'tui')

            t.assertEqual(ret, Author('a-writer', 'tui'))
            getpwuid.assert_not_called()

        # No setting takes the form of an account without a name.
        for name in ('a writer', 'uid:1000'):
            with t.subTest('a refused name', name=name):
                conf = Mock(spec=['actor'], actor=name)

                with t.assertRaises(RefusalError) as caught:
                    Author.from_config(conf, 'cli')

                t.assertEqual(caught.exception.field, 'actor')

        no_name: dict[str, Any] = {
            # batconf raises for an item with an empty default.
            'an absent name': Mock(spec=[]),
            'an empty name': Mock(spec=['actor'], actor=''),
        }
        for name, conf in no_name.items():
            with t.subTest(name):
                getpwuid.reset_mock()
                account = Mock(spec=['pw_name'], pw_name='an-account')
                getpwuid.return_value = account

                ret = Author.from_config(conf, 'cli')

                t.assertEqual(ret, Author('an-account', 'cli'))
                getpwuid.assert_called_once_with(1000)

        conf = Mock(spec=[])
        for name in ('', 'an account'):
            with t.subTest('an unfit account name', name=name):
                account = Mock(spec=['pw_name'], pw_name=name)
                getpwuid.return_value = account

                ret = Author.from_config(conf, 'cli')

                t.assertEqual(ret, Author('uid:1000', 'cli'))

        with t.subTest('an account that the user database does not hold'):
            getpwuid.side_effect = KeyError
            ret = Author.from_config(conf, 'cli')
            t.assertEqual(ret, Author('uid:1000', 'cli'))

        writers = {
            'a-writer': 'the configured actor a-writer',
            '': 'the account uid:1000',
        }
        for name, writer in writers.items():
            with t.subTest('one debug record', configured=name):
                getpwuid.side_effect = KeyError
                conf = Mock(spec=['actor'], actor=name)
                message = f'a record of this write names {writer}'

                with t.assertLogs(SRC, 'DEBUG') as logs:
                    Author.from_config(conf, 'cli')

                t.assertEqual(logs.output, [f'DEBUG:{SRC}:{message}'])

    def test___post_init__(t) -> None:
        names = {
            'letters and an inner hyphen': 'a-writer',
            'each kind of character': 'Az09._@+-',
            'an underscore first': '_',
            'a digit first': '0a',
            '64 characters': 'a' * 64,
            'an account without a name': 'uid:1000',
            'an account with a number of 10 digits': 'uid:4294967295',
        }
        for name, actor in names.items():
            with t.subTest(name):
                ret = Author(actor, 'cli')
                t.assertEqual(ret.actor, actor)

        refused = {
            'no character': '',
            '65 characters': 'a' * 65,
            'a space alone': ' ',
            'an inner space': 'a writer',
            'a line end at the end': 'a-writer\n',
            'a control character': 'a\x07writer',
            'a direction mark': 'a\u202ewriter',
            'a letter outside ASCII': 'a-writ\u00e9r',
            'a lone surrogate': 'a-writer\udce9',
            'a bracket': '[a-writer]',
            'a hyphen first': '-a-writer',
            'a dot first': '.a-writer',
            'an account without its number': 'uid:',
            'an account with a word for its number': 'uid:a',
            'an account with a number of 11 digits': 'uid:42949672950',
            'an account with a line end at the end': 'uid:1000\n',
        }
        for name, actor in refused.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    Author(actor, 'cli')

                t.assertEqual(
                    str(caught.exception),
                    'actor must hold 1 to 64 ASCII letters, digits or '
                    f'._@+-, and not start with one of .@+-: {actor!r}',
                )
                t.assertEqual(caught.exception.field, 'actor')

        front_ends: tuple[Any, ...] = ('cli', 'tui')
        for front_end in front_ends:
            with t.subTest(f'the front end {front_end}'):
                ret = Author('a-writer', front_end)
                t.assertEqual(ret.front_end, front_end)

        unknown: dict[str, Any] = {
            'an unknown word': 'web',
            'an empty text': '',
            'no front end': None,
        }
        for name, front_end in unknown.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    Author('a-writer', front_end)

                t.assertEqual(
                    str(caught.exception),
                    f'unknown front end {front_end!r}; choose one of cli, tui',
                )
                t.assertEqual(caught.exception.field, 'front_end')


class KnownActorTests(TestCase):
    """Unit tests for battodo.author.known_actor."""

    def test_form(t) -> None:
        for value, expected in (
            ('a-writer', 'a-writer'),
            ('uid:1000', 'uid:1000'),
            ('a writer', None),
            ('', None),
            (None, None),
            (5, None),
            (['a-writer'], None),
        ):
            with t.subTest(value=value):
                ret = known_actor(value)
                t.assertEqual(ret, expected)


class KnownFrontEndTests(TestCase):
    """Unit tests for battodo.author.known_front_end."""

    def test_form(t) -> None:
        for value, expected in (
            ('cli', 'cli'),
            ('tui', 'tui'),
            ('web', 'unknown'),
            ('', None),
            (None, None),
            (5, None),
            (['tui'], None),
        ):
            with t.subTest(value=value):
                ret = known_front_end(value)
                t.assertEqual(ret, expected)
