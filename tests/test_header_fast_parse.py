"""Unit tests for fast header parsing (`parse_header` / `DocumentHeaderInfo`)."""

from __future__ import annotations

import asciidoctrine
from asciidoctrine import DocumentHeaderInfo, parse_header, parse_to_ast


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
    assert info.attributes["author"] == "Jane Doe"
    assert info.attributes["toc"] == "left"
    assert "sectnums" not in info.attributes
    assert info.has_content_body is True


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
    full = parse_to_ast(source)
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
