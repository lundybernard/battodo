"""Hypothesis strategies for the task-list grammar `battodo.parser` reads.

Each strategy draws one construct the parser distinguishes, built from
the field vocabulary and the open heading the parser itself declares.
They feed a higher-order suite, outside the coverage and mutation gates.
Each definition is followed by the definitions it uses, so the file
reads top-down.

Every drawn character is one a UTF-8 file can hold. A list file is read
and written as UTF-8, so a surrogate code point is not a list file that
exists, and a suite that writes what it draws cannot encode one. No
drawn line holds a carriage return: a list file is read in text mode,
where a carriage return ends the line.
"""

from datetime import date, timedelta
from functools import cached_property
from typing import NamedTuple

from hypothesis import strategies as st

from battodo.parser import FIELD_NAMES, OPEN_HEADING
from battodo.repeat import WEEKDAYS

# The day the suites read at.
TODAY = date(2026, 8, 5)
# How far either side of TODAY a nearby date falls.
NEARBY = timedelta(days=100)
# How a bracketed text that names a field starts.
FIELD_MARKS = tuple(f'{name}:' for name in FIELD_NAMES)
# How a line below a task starts when it is no note: a heading, a
# comment, or a task line.
OTHER_MARKS = ('#', '<!--', '- [ ]', '- [x]', '- [X]')


# `Node` leads the classes: the annotations below it name this type, and
# an annotation evaluates at definition time.
class Node(NamedTuple):
    """One task line, with its note lines and its child nodes."""

    line: str
    notes: list[str]
    children: list['Node']


class Grammar:
    """The constructs of a list file that no indentation depth changes."""

    @cached_property
    def documents(self) -> st.SearchStrategy[tuple[str, list[Node]]]:
        """A whole list file and the task tree of its open section."""
        return self.draw_document(self)

    # A composite takes `draw` first, so the method is static.
    @staticmethod
    @st.composite
    def draw_document(
        draw: st.DrawFn, grammar: 'Grammar'
    ) -> tuple[str, list[Node]]:
        """Draw a whole list file and the task tree of its open section.

        A list file titles itself, opens the section, and closes it with
        Done.
        """
        lines = [f'# {draw(grammar.titles)}']
        comments = draw(st.lists(grammar.comments, max_size=2))
        lines.extend(comments)
        lines.extend(draw(grammar.blank_runs))
        lines.append(OPEN_HEADING)
        lines.extend(draw(grammar.blank_runs))

        top_level = Level(0, grammar)
        nodes = draw(st.lists(top_level.nodes, max_size=6))
        for node in nodes:
            grammar.write_node(draw, lines, node)

        if draw(st.booleans()):
            lines.append('## Done')
            done_lines = draw(st.lists(grammar.task_lines, max_size=3))
            lines.extend(done_lines)
        return '\n'.join(lines) + '\n', nodes

    @cached_property
    def titles(self) -> st.SearchStrategy[str]:
        """A title: plain text, or text around a bracketed text.

        The two forms draw as one strategy, so a `one_of` that holds
        this one gives a title the weight of one branch, not two.
        """
        forms = [self.plain_titles, self.bracket_titles]
        return st.sampled_from(forms).flatmap(lambda form: form)

    @cached_property
    def plain_titles(self) -> st.SearchStrategy[str]:
        """A title that holds no bracket."""
        return self.plain_text(max_size=16).filter(str.strip)

    @cached_property
    def bracket_titles(self) -> st.SearchStrategy[str]:
        """A title that holds one bracketed text, which names no field."""
        return st.builds(
            '{}[{}]{}'.format,
            self.plain_text(max_size=4),
            self.bracketed,
            self.plain_text(max_size=4),
        )

    @cached_property
    def bracketed(self) -> st.SearchStrategy[str]:
        """The text between two brackets, which names no field.

        Text that short seldom comes close to a field, so three near
        misses are drawn apart: a field name with no colon, a field name
        in lower case, and a field name after a space.
        """
        names = st.sampled_from(FIELD_NAMES)
        lower_names = names.map(str.lower)
        text = self.plain_text(max_size=6)
        return st.one_of(
            text,
            names,
            st.builds('{}:{}'.format, lower_names, text),
            st.builds(' {}:{}'.format, names, text),
        ).filter(lambda inner: not inner.startswith(FIELD_MARKS))

    def plain_text(self, max_size: int) -> st.SearchStrategy[str]:
        """Text on one line that holds no bracket."""
        return st.text(
            alphabet=st.characters(
                codec='utf-8',
                exclude_characters='[]\n\r',
            ),
            max_size=max_size,
        )

    @cached_property
    def comments(self) -> st.SearchStrategy[str]:
        """A comment holds one line of title text, so nothing ends it."""
        return self.titles.map(lambda text: f'<!-- {text} -->')

    @cached_property
    def blank_runs(self) -> st.SearchStrategy[list[str]]:
        """Zero to two blank lines.

        Blank lines mean nothing to the parser, so a run may sit after
        any entry.
        """
        return st.lists(st.just(''), max_size=2)

    def write_node(
        self, draw: st.DrawFn, lines: list[str], node: Node
    ) -> None:
        """Append the node, its notes, its subtree, then a blank run.

        Parents come before children.
        """
        lines.append(node.line)
        lines.extend(node.notes)
        for child in node.children:
            self.write_node(draw, lines, child)
        lines.extend(draw(self.blank_runs))

    @cached_property
    def task_lines(self) -> st.SearchStrategy[str]:
        """One task line at any depth the schema allows."""
        return st.integers(
            min_value=0,
            max_value=Level.MAX_DEPTH,
        ).flatmap(lambda depth: Level(depth, self).task_line)

    @cached_property
    def note_runs(self) -> st.SearchStrategy[list[str]]:
        """Zero to two notes, the run one task line carries."""
        return st.lists(self.notes, max_size=2)

    @cached_property
    def marks(self) -> st.SearchStrategy[str]:
        """The checkbox mark: open, or either case of the done mark."""
        return st.sampled_from(' xX')

    @cached_property
    def fields(self) -> st.SearchStrategy[str]:
        """Zero to four fields, each written as the parser's pattern."""
        return st.lists(self._field_pairs, max_size=4).map(
            lambda pairs: ''.join(
                f' [{name}:{value}]'
                for name, value in pairs  # nofmt
            )
        )

    @cached_property
    def notes(self) -> st.SearchStrategy[str]:
        """A note is indented text, never a heading, comment, or task."""
        return st.builds(
            note_line,
            st.integers(min_value=2, max_value=6),
            self._note_texts,
        )

    @cached_property
    def _field_pairs(self) -> st.SearchStrategy[tuple[str, str]]:
        """The name of one field, and its value."""
        return st.tuples(st.sampled_from(FIELD_NAMES), self.field_values)

    @cached_property
    def _note_texts(self) -> st.SearchStrategy[str]:
        """A title that does not read as a heading, comment, or task."""
        return self.titles.filter(
            lambda text: not text.strip().startswith(OTHER_MARKS)
        )

    @cached_property
    def field_values(self) -> st.SearchStrategy[str]:
        """A field value is anything up to the closing bracket.

        Text that short seldom spells an ISO date, a whole number or a
        recurrence, so each is drawn apart. A whole number reads as an
        `LOE` or as a `P`, the legacy scale included. Some dates fall
        near TODAY, where an age and a due date weigh on a rank. An
        empty value is drawn apart too: a field present with nothing in
        it.
        """
        return st.one_of(
            st.just(''),
            self._field_texts,
            st.dates().map(date.isoformat),
            st.dates(
                min_value=TODAY - NEARBY,
                max_value=TODAY + NEARBY,
            ).map(date.isoformat),
            st.integers(min_value=0, max_value=130).map(str),
            self.repeats,
        )

    @cached_property
    def _field_texts(self) -> st.SearchStrategy[str]:
        """Text on one line that holds no closing bracket."""
        return st.text(
            alphabet=st.characters(
                codec='utf-8',
                exclude_characters=']\n\r',
            ),
            max_size=8,
        )

    @cached_property
    def repeats(self) -> st.SearchStrategy[str]:
        """A `REPEAT` value the scheduler reads: an interval or a schedule.

        The three forms draw as one strategy, so a `one_of` that holds
        this one gives a repeat the weight of one branch, not three.
        """
        forms = [
            st.builds(
                interval_text,
                st.integers(min_value=1, max_value=60),
                st.sampled_from('dw'),
            ),
            st.sampled_from(WEEKDAYS).map('weekly:{}'.format),
            st.integers(min_value=1, max_value=31).map('monthly:{}'.format),
        ]
        return st.sampled_from(forms).flatmap(lambda form: form)


class Level:
    """One indentation depth, and every construct the schema puts there."""

    # Three levels exercise the recursion the schema declares.
    MAX_DEPTH: int = 2

    def __init__(self, depth: int, grammar: Grammar) -> None:
        self.depth = depth
        self.grammar = grammar

    @cached_property
    def nodes(self) -> st.SearchStrategy[Node]:
        """A task at this depth: its line, its notes, then its children.

        A note belongs to the task line above it, so the two travel
        together.
        """
        return st.builds(
            Node,
            self.task_line,
            self.grammar.note_runs,
            self.children,
        )

    @cached_property
    def task_line(self) -> st.SearchStrategy[str]:
        """One task line at this depth, with zero to four fields."""
        return st.builds(
            task_text,
            self.indent,
            self.grammar.marks,
            self.grammar.titles,
            self.grammar.fields,
        )

    @cached_property
    def children(self) -> st.SearchStrategy[list[Node]]:
        """The subtasks of a task at this depth: zero to three."""
        if self.depth >= self.MAX_DEPTH:
            return st.builds(list)
        return st.lists(self.below.nodes, max_size=3)

    @cached_property
    def indent(self) -> st.SearchStrategy[str]:
        """The two-space indent the schema gives this depth."""
        return st.just('  ' * self.depth)

    @cached_property
    def below(self) -> 'Level':
        """The level one indent deeper than this one."""
        return Level(self.depth + 1, self.grammar)


def task_text(indent: str, mark: str, title: str, field_run: str) -> str:
    """One task line: the indent, the checkbox, the title, then fields."""
    return f'{indent}- [{mark}] {title}{field_run}'


def note_line(indent: int, text: str) -> str:
    """One note line: the indent, then the text."""
    return f'{" " * indent}{text}'


def interval_text(count: int, unit: str) -> str:
    """One interval recurrence: a count of days or of weeks."""
    return f'{count}{unit}'


def document(lines: list[str]) -> str:
    """The lines as one list file with a single Open section."""
    return f'{OPEN_HEADING}\n\n' + '\n'.join(lines) + '\n'


grammar = Grammar()
