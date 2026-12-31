from errno import ELOOP
from os import chown, fstat, getegid, getgroups, strerror, umask
from pathlib import Path
from stat import S_IMODE
from unittest import TestCase

from battodo.mutate.replacement import Replacement
from tests.sources import empty_dir


class ReplacementTests(TestCase):
    """Contract tests for battodo.mutate.replacement.Replacement."""

    def setUp(t) -> None:
        t.source = empty_dir(t)
        t.path = t.source / 'a-list.md'
        t.path.write_text('the old text\n', encoding='utf-8')

    def test_errors(t) -> None:
        """A byte that is not UTF-8 stays as it is."""
        text = b'a text \xff\r\n'.decode(errors='surrogateescape')

        Replacement(t.path, text, errors='surrogateescape').write()

        t.assertEqual(t.path.read_bytes(), b'a text \xff\r\n')

    def test_write(t) -> None:
        with t.subTest('the file takes the text, and no other file stays'):
            with t.path.open(encoding='utf-8') as reader:
                Replacement(t.path, 'the new text\n').write()
                seen = reader.read()

            # The rename leaves the old file to a reader that has it open.
            t.assertEqual(seen, 'the old text\n')
            t.assertEqual(t.path.read_text(encoding='utf-8'), 'the new text\n')
            t.assertEqual([*t.source.iterdir()], [t.path])

        with t.subTest('a link is refused: it stays, and so does its target'):
            link = t.source / 'a-link.md'
            link.symlink_to(t.path.name)
            mode = t.path.stat().st_mode
            refusal = OSError(ELOOP, strerror(ELOOP), str(link))

            with t.assertRaises(OSError) as caught:
                Replacement(link, 'the text at the link\n').write()

            t.assertEqual(str(caught.exception), str(refusal))
            t.assertEqual({*t.source.iterdir()}, {t.path, link})
            t.assertEqual(link.readlink(), Path(t.path.name))
            t.assertEqual(t.path.read_text(encoding='utf-8'), 'the new text\n')
            t.assertEqual(t.path.stat().st_mode, mode)

        with t.subTest('a name of the greatest length'):
            longest = t.source / f'{"a" * 252}.md'
            Replacement(longest, 'the new text\n').write()
            t.assertTrue(longest.exists())

        with t.subTest('a temporary name that is taken: that file stays'):
            rp = Replacement(t.path, 'the new text\n')
            rp._temporary.write_text('another file\n', encoding='utf-8')

            with t.assertRaises(FileExistsError):
                rp.write()

            kept = rp._temporary.read_text(encoding='utf-8')
            t.assertEqual(kept, 'another file\n')

        t.addCleanup(umask, umask(0o027))
        # Each case: the mode of the old file, the mode of the new one.
        cases = {
            'a replaced file keeps its mode': (0o664, 0o664),
            'a replaced file loses its special bits': (0o6664, 0o664),
        }
        for name, (old, expected) in cases.items():
            with t.subTest(name):
                t.path.chmod(old)

                Replacement(t.path, 'the new text\n').write()

                mode = S_IMODE(t.path.stat().st_mode)
                t.assertEqual(mode, expected)

        with t.subTest('a new file takes the mode of a plain create'):
            new = t.source / 'a-new-list.md'

            Replacement(new, 'the new text\n').write()

            mode = S_IMODE(new.stat().st_mode)
            t.assertEqual(mode, 0o640)

        with t.subTest('a replaced file keeps its group'):
            others = [group for group in getgroups() if group != getegid()]
            if not others:
                t.skipTest('this process is in one group only')
            chown(t.path, -1, others[0])

            Replacement(t.path, 'the new text\n').write()

            t.assertEqual(t.path.stat().st_gid, others[0])

    def test__create(t) -> None:
        t.addCleanup(umask, umask(0))

        with t.subTest('a file to replace: its owner alone has access'):
            t.path.chmod(0o666)

            with Replacement(t.path, 'the new text\n')._create() as handle:
                status = fstat(handle.fileno())

            t.assertEqual(S_IMODE(status.st_mode), 0o600)

        with t.subTest('a new file: a plain create'):
            new = t.source / 'a-new-list.md'

            with Replacement(new, 'the new text\n')._create() as handle:
                status = fstat(handle.fileno())

            t.assertEqual(S_IMODE(status.st_mode), 0o666)
