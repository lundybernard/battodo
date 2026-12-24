"""End-to-end tests of the command line, with no terminal behind it."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.tui.app import TodoApp
from battodo.tui.run import main
from tests.environment import isolate_environ


@patch.object(TodoApp, 'run', autospec=True)
class MainTests(TestCase):
    """End-to-end tests for battodo.tui.run.main."""

    def setUp(t) -> None:
        home = t.enterContext(TemporaryDirectory())
        t.home = Path(home)
        t.others = t.home / 'others'
        t.others.mkdir()
        (t.others / 'private.md').write_text('## Open\n\n- [ ] Private\n')
        # The lists of the person at the keyboard, by their configuration.
        t.enterContext(
            isolate_environ(
                {
                    'XDG_CONFIG_HOME': home,
                    'BATTODO_VIEW_SOURCE_DIR': str(t.others),
                }
            )
        )

    def test_demo(t, run: MagicMock) -> None:
        main([str(t.home / 'demo'), '--demo'])

        app = run.call_args.args[0]
        t.assertEqual(app._session.lists, ['chores', 'study', 'work'])
        t.assertEqual(
            [path.name for path in t.others.iterdir()], ['private.md']
        )

    def test_refusal(t, run: MagicMock) -> None:
        for label, args, text in (
            (
                'a demo in an old directory',
                [str(t.others), '--demo'],
                'exists',
            ),
            ('no such directory', [str(t.home / 'none')], 'not found'),
        ):
            with t.subTest(label):
                with t.assertRaises(SystemExit) as caught:
                    main(args)
                t.assertIn(text, str(caught.exception.code))
                run.assert_not_called()
