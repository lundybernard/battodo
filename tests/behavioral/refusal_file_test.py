from collections.abc import Callable
from functools import partial
from unittest import TestCase

from battodo.lib import (
    RefusalError,
    complete_item,
    get_completed,
    get_view,
)
from tests.environment import configured
from tests.sources import empty_dir, held, make_source, write

from .refusals import NOW


class UndecodableFileTests(TestCase):
    """Contract tests for a source file that is not UTF-8."""

    def test_refusal(t) -> None:
        cases: dict[str, tuple[str, Callable[..., object]]] = {
            'a list, in a view': (
                'a-list.md',
                partial(get_view, show_all=True),
            ),
            'the completed log, in a digest': (
                'completed.md',
                partial(get_completed, period='week'),
            ),
            'the completed log, in a close': (
                'completed.md',
                partial(complete_item, front_end='cli', selector='ta01aa'),
            ),
        }
        for name, (file_name, call) in cases.items():
            with t.subTest(name):
                source = make_source(empty_dir(t) / 'source')
                write(source, 'a-list', '- [ ] A task [ID:ta01aa]')
                (source / file_name).write_bytes(b'\xff')
                conf = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(RefusalError) as caught:
                    call(conf, NOW)

                t.assertEqual(
                    str(caught.exception),
                    "'utf-8' codec can't decode byte 0xff in position 0: "
                    'invalid start byte',
                )
                t.assertIsNone(caught.exception.field)
                t.assertEqual(held(source), before)
