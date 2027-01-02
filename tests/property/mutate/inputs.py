"""Strategies that draw the inputs of the list writes."""

import re
from functools import cache
from typing import Any, NamedTuple
from unicodedata import category

from hypothesis import strategies as st

from ..strategies import NEARBY, TODAY, grammar

# Description lines the parser reads back as something else.
REFUSED_LINES = (
    '',
    '   ',
    '- [ ] A task line',
    '  - [x] A done task line',
    '## A heading',
    '<!-- A comment -->',
    'A line\rbroken',
    '\tA line',
    'A \x1bline',
)
# Titles of no text. The last one is U+3000 IDEOGRAPHIC SPACE.
BLANK_TITLES = ('', '  ', '\t', '\u3000')
# What a supplied text holds where it breaks its task line.
LINE_BREAKERS = ('\n', '\r', '\r\n')
# Other control characters, which no supplied text can hold.
CONTROLS = ('\t', '\x00', '\x1b', '\x7f', '\x85', '\x9f')
# How each known field starts. The name keeps each apart from `NEW_ID`.
FIELD_MARKERS = (
    '[P:',
    '[LOE:',
    '[DUE:',
    '[BUMPED:',
    '[ADDED:',
    '[REPEAT:',
    '[TAGS:',
    '[ID:',
)
# An attribute key, and the comma-then-key that ends a segment.
ATTRIBUTE_KEY = r'[a-z][a-z0-9_]*'
SEPARATOR_RE = re.compile(rf',[ \t]*{ATTRIBUTE_KEY}=')


def list_names() -> st.SearchStrategy[str]:
    """A list the source holds, or a name no list need carry."""
    return st.one_of(st.sampled_from(['a-list', 'b-list']), grammar.titles)


def supplied_titles() -> st.SearchStrategy[str]:
    """A title a caller supplies.

    One draw in eight holds one of `breakers`, and one in eight is
    blank.
    """
    broken = st.tuples(
        grammar.titles,
        breakers(),
        grammar.titles,
    ).map(''.join)
    odd = either(broken, st.sampled_from(BLANK_TITLES))
    some_odd = either(whole_titles(), odd)
    return either(whole_titles(), some_odd)


def breakers() -> st.SearchStrategy[str]:
    """Text that no write takes, or that changes how a task line reads back."""
    return st.one_of(
        st.sampled_from(LINE_BREAKERS),
        st.sampled_from(CONTROLS),
        st.sampled_from(FIELD_MARKERS),
        # A title that holds one reads back whole.
        st.just(']'),
    )


def whole_titles() -> st.SearchStrategy[str]:
    """An accepted title with text. Half the draws have outer spaces."""
    titles = grammar.titles.map(without_controls)
    return either(titles, titles.map(lambda title: f'  {title} '))


def without_controls(text: str) -> str:
    """The text of a list file as a write takes it.

    A letter stands for each control character, so that no text becomes
    blank and no bracket comes to start a field.
    """
    return ''.join(
        'x' if category(character) == 'Cc' else character for character in text
    )


def attribute_values() -> st.SearchStrategy[str]:
    """A value without a control character, rich in commas, `=` and spaces.

    A comma followed by a key and `=` ends a segment by design, so no
    value holds one.
    """
    text = st.text(
        st.characters(codec='utf-8', exclude_categories=['Cc']),
        max_size=4,
    )
    pieces = st.one_of(st.sampled_from([',', '=', ', ', ' Suite 4']), text)
    values = st.lists(pieces, min_size=1, max_size=4).map(''.join)
    return values.filter(lambda value: value and separated(value))


def separated(text: str) -> bool:
    """Whether `text` holds no comma-then-key, so it stays one segment."""
    return SEPARATOR_RE.search(text) is None


# Cached: the strategy is a deep tree, and a draw is cheap only once it
# is built.
@cache
def supplied_attributes() -> st.SearchStrategy['Attributes']:
    """The attribute inputs of a write, each left off or given.

    One first segment in four, and one note in four, does not read.
    """
    some_odd_first = either(attribute_segments(), odd_first_segments())
    first = either(attribute_segments(), some_odd_first)
    later_segments = st.lists(attribute_segments(), max_size=2)
    segments = st.tuples(first, later_segments).map(
        lambda drawn: [drawn[0], *drawn[1]]
    )
    some_odd_notes = either(attribute_values(), odd_values())
    notes = either(attribute_values(), some_odd_notes)
    optional_segments = st.one_of(st.none(), segments)
    optional_notes = st.one_of(st.none(), notes)
    return st.builds(Attributes, optional_segments, optional_notes)


def attribute_segments() -> st.SearchStrategy[str]:
    """A `key=value` segment with a key of the grammar.

    The keys repeat often, `note` among them, and one value in eight
    does not read.
    """
    keys = either(
        st.from_regex(ATTRIBUTE_KEY, fullmatch=True),
        st.sampled_from(['a_key', 'note']),
    )
    odd = either(attribute_values(), odd_values())
    some_odd = either(attribute_values(), odd)
    values = either(attribute_values(), some_odd)
    return st.builds('{}={}'.format, keys, values).filter(separated)


def odd_first_segments() -> st.SearchStrategy[str]:
    """A first segment that does not read: no `=`, or an odd key.

    Only the first segment can hold one: the split takes a later
    segment from its own key.
    """
    text = st.text(
        st.characters(codec='utf-8', exclude_characters='='),
        max_size=6,
    )
    odd_keys = text.filter(lambda key: not re.fullmatch(ATTRIBUTE_KEY, key))
    keyed = st.builds('{}={}'.format, odd_keys, attribute_values())
    return st.one_of(text, keyed).filter(separated)


def odd_values() -> st.SearchStrategy[str]:
    """A value that does not read: empty, or with a control character.

    Some breaks follow a comma and lead a key, which does not split.
    """
    breaks = [*LINE_BREAKERS, *CONTROLS, ',\na_key=', ',\r\nnote=']
    broken = st.tuples(
        attribute_values(),
        st.sampled_from(breaks),
        attribute_values(),
    ).map(''.join)
    return st.one_of(st.just(''), broken.filter(separated))


def supplied_options(
    table: dict[str, str],
) -> st.SearchStrategy[dict[str, str]]:
    """Each option `table` names, left off or given a drawn value.

    Half the options are left off.
    """
    drawn = {
        option: either(st.none(), option_values(field))
        for field, option in table.items()
    }
    return st.fixed_dictionaries(drawn).map(given_options)


def supplied_descriptions() -> st.SearchStrategy[str | None]:
    """A description a caller supplies, or None for none supplied.

    Half the draws supply none. The rest are empty or `None`, which an
    update reads as a clear, or one to three lines; one draw in four of
    those holds a line the parser reads back as something else.
    """
    lines = st.lists(description_texts(), min_size=1, max_size=3)
    refused = st.tuples(lines, st.sampled_from(REFUSED_LINES), st.data())
    given = either(
        either(lines, lines),
        refused.map(with_refused_line),
    ).map('\n'.join)
    supplied = either(st.sampled_from(['', 'None']), given)
    return either(st.none(), supplied)


def description_texts() -> st.SearchStrategy[str]:
    """One description line as a caller types it, indent and all."""
    return st.builds(
        str.__add__,
        st.sampled_from(['', ' ', '    ']),
        grammar.note_texts.map(without_controls),
    )


def with_refused_line(
    drawn: tuple[list[str], str, st.DataObject],
) -> list[str]:
    """The lines with the refused line at a drawn place among them."""
    lines, refused, data = drawn
    places = st.integers(min_value=0, max_value=len(lines))
    place = data.draw(places)
    return [*lines[:place], refused, *lines[place:]]


def described(
    options: dict[str, str],
    description: str | None,
) -> dict[str, str]:
    """The options, and the description where one is supplied."""
    if description is None:
        return options
    return {**options, 'description': description}


def near_days() -> st.SearchStrategy[str]:
    """A date near TODAY, in ISO form."""
    return st.dates(
        min_value=TODAY - NEARBY,
        max_value=TODAY + NEARBY,
    ).map(str)


def change_days() -> st.SearchStrategy[str | None]:
    """The day input of an update or a note.

    It is left off, given, or one that does not read.
    One day given in four does not read.
    """
    some_odd = either(near_days(), st.just('a day'))
    return either(st.none(), either(near_days(), some_odd))


def logs() -> st.SearchStrategy[str | None]:
    """A completed log as a write finds it.

    Absent, empty, or a heading with or without its newline.
    """
    heading = '# Completed Tasks'
    return st.sampled_from([None, '', f'{heading}\n', heading])


def either(
    first: st.SearchStrategy[Any],
    second: st.SearchStrategy[Any],
) -> st.SearchStrategy[Any]:
    """A draw from `first` or from `second`, half the draws each."""
    return st.booleans().flatmap(lambda picked: first if picked else second)


def option_values(field: str) -> st.SearchStrategy[str]:
    """A value given for `field`.

    Three draws in four read as the field; the rest are any field value
    of the grammar, or a readable one that ends in one of `breakers`.
    Half the readable draws but those of a `P` are `None`, which an update
    reads as a clear. An add writes it as tags, and refuses it as any
    other field.
    """
    readable = {
        'P': st.integers(min_value=0, max_value=130).map(str),
        # Nine digits, the longest that a write takes.
        'LOE': either(
            st.integers(min_value=1, max_value=999_999_999).map(str),
            st.just('None'),
        ),
        'DUE': either(near_days(), st.just('None')),
        'REPEAT': either(grammar.repeats, st.just('None')),
        'TAGS': either(
            grammar.field_values.map(without_controls), st.just('None')
        ),
    }
    reads = readable[field]
    broken = st.tuples(reads, breakers()).map(''.join)
    odd = either(grammar.field_values, broken)
    return either(reads, either(reads, odd))


def given_options(options: dict[str, str | None]) -> dict[str, str]:
    """The options a value was given for."""
    return {
        option: value
        for option, value in options.items()
            if value is not None
    }  # fmt: skip


class Attributes(NamedTuple):
    """The attribute inputs of a write, the segments not yet joined."""

    segments: list[str] | None
    note: str | None

    @property
    def text(self) -> str | None:
        """The `attrs` input: the segments joined, or None."""
        if self.segments is None:
            return None
        return ', '.join(self.segments)
