"""
Integration tests for AST location coordinate tracking.

Each LOCATION_CASES entry verifies the start/end line of a verbatim block
and the text node it contains.
"""

import pytest

from asciidoctrine.lark_parser import parse_to_ast
from asciidoctrine.nodes import Listing, Literal, SourceSpan

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# (id, source, node_type, block_start, block_end, text_start, text_end)
# ---------------------------------------------------------------------------
LOCATION_CASES = [
    (
        "listing_no_attributes",
        '----\nimport os\nprint("hello")\n----\n',
        Listing,
        1,
        4,  # block delimiter lines
        2,
        3,  # content lines
    ),
    (
        "listing_with_attributes",
        '[source,python]\n----\nimport os\nprint("hello")\n----\n',
        Listing,
        1,
        5,  # attribute line counts as block start
        3,
        4,
    ),
    (
        "literal_delimited",
        "....\nliteral content\n....\n",
        Literal,
        1,
        3,
        2,
        2,
    ),
    (
        "literal_indented",
        "  indented literal\n",
        Literal,
        1,
        1,
        1,
        1,
    ),
]


@pytest.mark.parametrize(
    "source,node_type,block_start,block_end,text_start,text_end",
    [(s, t, bs, be, ts, te) for _, s, t, bs, be, ts, te in LOCATION_CASES],
    ids=[id_ for id_, *_ in LOCATION_CASES],
)
def test_verbatim_block_coordinates(
    source, node_type, block_start, block_end, text_start, text_end
):
    ast = parse_to_ast(source)
    node = ast.blocks[0]

    assert isinstance(node, node_type)
    assert node.location is not None
    assert node.location.start_line == block_start
    assert node.location.end_line == block_end

    text_node = node.inlines[0]
    assert text_node.location is not None
    assert text_node.location.start_line == text_start
    assert text_node.location.end_line == text_end


def test_discrete_heading_and_section_end_location():
    """DiscreteHeading and Section locations span through the heading title line (#144)."""
    doc = parse_to_ast("[#float-id.lead, float]\n== Floating Heading\n")
    assert doc.location == SourceSpan(1, 1, 2, 19)
    heading = doc.blocks[0]
    assert heading.name == "heading"
    assert heading.location == SourceSpan(1, 1, 2, 19)

    sec_doc = parse_to_ast("== Section\n")
    assert sec_doc.blocks[0].location == SourceSpan(1, 1, 1, 10)


@pytest.mark.parametrize(
    "source,expected_end_line,expected_end_col",
    [
        ('[source, python]\n----\nprint("hello")\n----\n', 4, 4),
        ("------\ncode\n------\n", 3, 6),
        ("....\nlit\n....\n", 3, 4),
        ("++++\nraw\n++++\n", 3, 4),
        ("////\ncomment\n////\n", 3, 4),
    ],
)
def test_outer_verbatim_block_end_column(source, expected_end_line, expected_end_col):
    """Outer verbatim blocks report the real delimiter end column, not synthetic marker length (#145)."""
    doc = parse_to_ast(source)
    assert doc.location is not None
    assert (doc.location.end_line, doc.location.end_col) == (
        expected_end_line,
        expected_end_col,
    )
    block = doc.blocks[0]
    assert block.location is not None
    assert (block.location.end_line, block.location.end_col) == (
        expected_end_line,
        expected_end_col,
    )
