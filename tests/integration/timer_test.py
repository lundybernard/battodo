"""Contract test for the delays of the terminal UI.

A driven test of an absence waits with `unchanged` of `tests/tui/closes.py`,
which must see each delay that can still change the screen. The source is
read, so the test does not need Textual.
"""

import ast
from collections.abc import Iterator
from pathlib import Path
from unittest import TestCase

import battodo

ROOT = Path(battodo.__file__).parent / 'tui'
# The names, of Textual and of Python, that can start or hold a delay.
# `run_worker` is not here, because `unchanged` waits for each worker.
NAMES = (
    'Thread',
    'Timer',
    'auto_refresh',
    'call_at',
    'call_later',
    'create_task',
    'delay_update',
    'ensure_future',
    'run_in_executor',
    'set_interval',
    'set_timer',
    'sleep',
    'timeout',
    'timeout_at',
    'to_thread',
    'wait_for',
)
ADVICE = (
    'a new delay: `unchanged` of tests/tui/closes.py must wait for it, or a '
    'comment here must say why no change of the screen comes late'
)


class TimerTests(TestCase):
    """Contract test for each delay in the modules of battodo.tui."""

    def test_places(t) -> None:
        # A mutation run adds copies of each function to the source.
        ret = [
            place
            for path in sorted(ROOT.glob('*.py'))
            for place in timers(
                ast.parse(path.read_text(encoding='utf-8')), path.stem
            )
                if '__mutmut_' not in place
        ]  # fmt: skip
        t.assertEqual(
            ret,
            [
                # This one takes no time: it is a message of Textual, and each
                # wait of a driven test sees it.
                'form_box.FormBox.on_focus: call_later',
                # `unchanged` reads this one from the event loop.
                'forms.FormScreen.action_send: call_later',
            ],
            ADVICE,
        )

    def test_forms(t) -> None:
        for source, expected in (
            ('self.set_timer(1, call)', ['page: set_timer']),
            ('def show(): sleep(1)', ['page.show: sleep']),
            (
                'class Page:\n async def show(self): get().call_at(1, call)',
                ['page.Page.show: call_at'],
            ),
            ('start = self.set_interval', ['page: set_interval']),
            ('from asyncio import sleep as pause', ['page: sleep']),
            ('from textual.timer import Timer as Clock', ['page: Timer']),
            (
                'create_task(a()); ensure_future(a()); to_thread(a)',
                [
                    'page: create_task',
                    'page: ensure_future',
                    'page: to_thread',
                ],
            ),
            (
                'run_in_executor(None, a); Thread(target=a); delay_update(1)',
                [
                    'page: run_in_executor',
                    'page: Thread',
                    'page: delay_update',
                ],
            ),
            ('self.call_after_refresh(call)', []),
        ):
            with t.subTest(source):
                ret = list(timers(ast.parse(source), 'page'))
                t.assertEqual(ret, expected)


def timers(node: ast.AST, place: str) -> Iterator[str]:
    """Each use of one of `NAMES` below `node`, after its dotted place.

    `node` stands in `place`.
    """
    for child in ast.iter_child_nodes(node):
        inner = place
        match child:
            # An import under another name still holds the real one.
            case (
                ast.Attribute(attr=name)
                | ast.Name(id=name)
                | ast.alias(name=name)
            ):
                if name in NAMES:
                    yield f'{place}: {name}'
            case (
                ast.ClassDef(name=name)
                | ast.FunctionDef(name=name)
                | ast.AsyncFunctionDef(name=name)
            ):
                inner = f'{place}.{name}'
        yield from timers(child, inner)
