"""Unit tests for fast header parsing (`parse_header` / `DocumentHeaderInfo`)."""

from __future__ import annotations

import pytest

import asciidoctrine
from asciidoctrine import DocumentHeaderInfo, parse_ast, parse_header

pytestmark = pytest.mark.unit


def test_parse_header_exported_in_all() -> None:
    """parse_header and DocumentHeaderInfo are exported at top-level."""
    assert "parse_header" in asciidoctrine.__all__
    assert "DocumentHeaderInfo" in asciidoctrine.__all__


def test_parse_header_basic_title_and_attributes() -> None:
    """parse_header extracts document title, attributes, and body presence."""
    source = (
        "= My Document Title\n"
        "Jane Doe <jane@example.com>\n"
        "v1.0, 2026-01-01: Initial\n"
        ":author: Jane Doe\n"
        ":toc: left\n"
        ":!sectnums:\n"
        "\n"
        "Body paragraph here.\n"
    )
    info = parse_header(source)
    assert isinstance(info, DocumentHeaderInfo)
    assert info.title == "My Document Title"
    assert info.authors == ("Jane Doe <jane@example.com>",)
    assert info.revision == "v1.0, 2026-01-01: Initial"
    assert info.attributes["author"] == "Jane Doe"
    assert info.attributes["toc"] == "left"
    assert "sectnums" not in info.attributes
    assert info.has_content_body is True
    assert not hasattr(info, "__dict__")
    with pytest.raises(AttributeError):
        info.title = "Other"  # type: ignore[misc]
    with pytest.raises(TypeError):
        info.attributes["x"] = "y"  # type: ignore[index]


def test_parse_header_leading_comments_and_attributes() -> None:
    """Leading comments and attribute entries before title are parsed."""
    source = (
        "// Leading comment\n"
        ":pre-attr: yes\n"
        "= Title After Attr\n"
        ":post-attr: also-yes\n"
        "\n"
    )
    info = parse_header(source)
    assert info.title == "Title After Attr"
    assert info.attributes["pre-attr"] == "yes"
    assert info.attributes["post-attr"] == "also-yes"
    assert info.has_content_body is False


def test_parse_header_no_title_body_only() -> None:
    """Body-only documents return title=None and has_content_body=True."""
    info = parse_header("Just a paragraph.\n")
    assert info.title is None
    assert info.attributes == {}
    assert info.has_content_body is True


def test_parse_header_empty_or_comments_only() -> None:
    """Empty or comment-only documents report has_content_body=False."""
    info = parse_header("// only a comment\n\n")
    assert info.title is None
    assert info.attributes == {}
    assert info.has_content_body is False


def test_parse_header_multiline_attribute_continuation() -> None:
    """Multiline attribute continuations match full-parse semantics."""
    source = "= Doc\n:description: First line \\\nsecond line\n\nBody.\n"
    info = parse_header(source)
    full = parse_ast(source)
    assert info.title == (
        full.header.title.plain_text if full.header and full.header.title else None
    )
    assert info.attributes["description"] == "First line second line"
    assert info.has_content_body is True


def test_parse_header_matches_full_parse_on_level2_heading() -> None:
    """Level-2 heading (`== Section`) is body content, not document title."""
    source = "== Not a Doc Title\n\nBody.\n"
    info = parse_header(source)
    assert info.title is None
    assert info.has_content_body is True


def test_parse_header_continuation_edge_cases() -> None:
    """Trailing backslash at EOF and hard-wrap `+` continuations are handled."""
    # Trailing ` \` at EOF
    info_bs_eof = parse_header("= Doc\n:a: hello \\")
    assert info_bs_eof.attributes["a"] == "hello"
    assert info_bs_eof.has_content_body is False

    # Hard-wrap ` +` across multiple lines
    info_plus = parse_header("= Doc\n:b: first +\nsecond +\nthird\n\nBody.\n")
    assert info_plus.attributes["b"] == "first\nsecond\nthird"
    assert info_plus.has_content_body is True

    # Hard-wrap ` +` at EOF
    info_plus_eof = parse_header("= Doc\n:c: only +")
    assert info_plus_eof.attributes["c"] == "only\n"
    assert info_plus_eof.has_content_body is False


def test_parse_header_post_header_comments_and_blank_lines() -> None:
    """Post-header blank lines and comments alone do not count as body content."""
    # Blank lines + block comment + line comment, no body
    no_body = "= Doc\n\n\n////\nignored block comment\n////\n// ignored line comment\n"
    info_empty = parse_header(no_body)
    assert info_empty.title == "Doc"
    assert info_empty.has_content_body is False

    # Same comments followed by real body content
    with_body = no_body + "\nReal body paragraph.\n"
    info_body = parse_header(with_body)
    assert info_body.title == "Doc"
    assert info_body.has_content_body is True


def test_parse_header_leading_block_comment_and_pre_title_negation() -> None:
    """Leading `////` block comments and pre-title negated attributes are processed."""
    source = (
        "////\n"
        "Leading block comment\n"
        "across multiple lines\n"
        "////\n"
        ":foo: bar\n"
        ":!foo:\n"
        ":baz: qux\n"
        ":baz!:\n"
        "= Title After Block Comment\n"
        "// line comment inside header\n"
        ":toc: right\n"
        "== Immediate Section Without Blank Line\n"
    )
    info = parse_header(source)
    assert info.title == "Title After Block Comment"
    assert "foo" not in info.attributes
    assert "baz" not in info.attributes
    assert info.attributes["toc"] == "right"
    assert info.has_content_body is True


def test_parse_header_extended_block_comment_delimiters_match_parse_ast() -> None:
    """Block comments with >= 4 slashes close only on exact matching delimiter length."""
    source = (
        "//////\n"
        "Extended 6-slash leading comment\n"
        "////\n"
        "= Ignored Inner Title Inside Comment\n"
        ":ignored-pre: no\n"
        "////\n"
        "//////\n"
        ":pre-attr: yes\n"
        "= Real Document Title\n"
        "//////\n"
        "////\n"
        ":ignored-post: no\n"
        "////\n"
        "//////\n"
        ":post-attr: kept\n"
        "\n"
        "//////\n"
        "////\n"
        "Still inside post-header block comment, not body!\n"
        "////\n"
        "//////\n"
    )
    info = parse_header(source)
    full = parse_ast(source)
    assert full.header is not None and full.header.title is not None
    assert info.title == full.header.title.plain_text == "Real Document Title"
    assert info.attributes == {"pre-attr": "yes", "post-attr": "kept"}
    assert info.has_content_body is False

    # A blank line after pre-title attribute entries terminates the header before `= ...`
    split_header = ":pre-attr: yes\n\n= Body Part Heading\n"
    split_info = parse_header(split_header)
    split_ast = parse_ast(split_header)
    assert split_info.title is None
    assert split_ast.header is None
    assert split_info.attributes == {"pre-attr": "yes"}
    assert split_info.has_content_body is True
