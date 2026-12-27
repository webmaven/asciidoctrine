"""Tests for AST/ASG outline extraction (`OutlineEntry` and `extract_outline`)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

import asciidoctrine
from asciidoctrine import OutlineEntry, extract_outline
from asciidoctrine.nodes import Document, Paragraph, Section, Text, Title


def test_outline_exports_in_all() -> None:
    """OutlineEntry and extract_outline are part of asciidoctrine.__all__."""
    assert "OutlineEntry" in asciidoctrine.__all__
    assert "extract_outline" in asciidoctrine.__all__


def test_extract_outline_nested_parsed_document() -> None:
    """extract_outline builds a nested OutlineEntry tree from a parsed Document."""
    source = """= Doc Title

== Intro

Hello.

=== Background

Details.

=== Goals

More details.

== Reference

=== API

==== Deep
"""
    doc = asciidoctrine.parse(source)
    outline = extract_outline(doc)

    assert len(outline) == 2
    intro, ref = outline
    assert isinstance(intro, OutlineEntry)
    assert intro.id == "_intro"
    assert intro.title == "Intro"
    assert intro.level == 1
    assert [c.title for c in intro.children] == ["Background", "Goals"]
    assert [c.id for c in intro.children] == ["_background", "_goals"]
    assert all(c.level == 2 for c in intro.children)

    assert ref.title == "Reference"
    assert len(ref.children) == 1
    api = ref.children[0]
    assert api.title == "API"
    assert api.level == 2
    assert len(api.children) == 1
    assert api.children[0].title == "Deep"
    assert api.children[0].level == 3


def test_extract_outline_flat_sections_and_level_clamping() -> None:
    """extract_outline nests flat sibling sections and clamps levels below base_level."""
    sec1 = Section(level=1, title=Title(inlines=[Text("Introduction")]))
    sec2 = Section(level=2, title=Title(inlines=[Text("Details")]))
    doc = Document(blocks=[sec1, sec2])

    outline = extract_outline(doc)
    assert len(outline) == 1
    assert outline[0].id == "_introduction"
    assert outline[0].title == "Introduction"
    assert len(outline[0].children) == 1
    assert outline[0].children[0].id == "_details"
    assert outline[0].children[0].level == 2

    # Clamping when a subsequent section has level < base_level
    deep = Section(level=3, title=Title(inlines=[Text("Deep")]))
    shallow = Section(level=1, title=Title(inlines=[Text("Shallow")]))
    clamped = extract_outline(Document(blocks=[deep, shallow]))
    assert [(e.title, e.level) for e in clamped] == [("Deep", 3), ("Shallow", 3)]


def test_extract_outline_max_depth() -> None:
    """max_depth limits outline depth relative to base_level."""
    source = """= Doc

== L1

=== L2

==== L3
"""
    doc = asciidoctrine.parse(source)

    depth0 = extract_outline(doc, max_depth=0)
    assert depth0 == ()

    depth_neg = extract_outline(doc, max_depth=-2)
    assert depth_neg == ()

    depth1 = extract_outline(doc, max_depth=1)
    assert len(depth1) == 1
    assert depth1[0].title == "L1"
    assert depth1[0].children == ()

    depth2 = extract_outline(doc, max_depth=2)
    assert len(depth2) == 1
    assert len(depth2[0].children) == 1
    assert depth2[0].children[0].title == "L2"
    assert depth2[0].children[0].children == ()


def test_extract_outline_empty_and_non_section_document() -> None:
    """Documents without sections return an empty tuple."""
    assert extract_outline(Document(blocks=[])) == ()
    assert (
        extract_outline(Document(blocks=[Paragraph(inlines=[Text("Just text")])])) == ()
    )


def test_extract_outline_preserves_explicit_id_and_immutable_attributes() -> None:
    """Explicit section IDs and attributes are preserved without mutating the AST."""
    glyph = {"letter": "C", "css_class": "glyph-class", "label": "Class"}
    sec = Section(
        level=1,
        title=Title(inlines=[Text("Map<K, V>")]),
        attributes={"id": "custom-id", "glyph": glyph},
    )
    doc = Document(blocks=[sec])

    outline = extract_outline(doc)
    assert len(outline) == 1
    entry = outline[0]
    assert entry.id == "custom-id"
    assert entry.title == "Map<K, V>"
    assert entry.attributes["glyph"] == glyph

    with pytest.raises(FrozenInstanceError):
        entry.title = "mutated"  # type: ignore[misc]
    with pytest.raises(TypeError):
        entry.attributes["new"] = "nope"  # type: ignore[index]
    with pytest.raises(TypeError):
        entry.attributes["glyph"]["letter"] = "Z"

    # Mutating original section or nested dict does not affect extracted outline entry
    sec.attributes["extra"] = "later"
    glyph["letter"] = "Z"
    assert "extra" not in entry.attributes
    assert entry.attributes["glyph"]["letter"] == "C"

    # List and set attribute values are also recursively frozen
    sec2 = Section(
        level=1,
        title=Title(inlines=[Text("Collections")]),
        attributes={"tags": ["a", "b"], "flags": {"x"}},
    )
    entry2 = extract_outline(Document(blocks=[sec2]))[0]
    assert entry2.attributes["tags"] == ("a", "b")
    assert entry2.attributes["flags"] == frozenset({"x"})


def test_extract_outline_type_guard() -> None:
    """Non-Node inputs raise TypeError."""
    with pytest.raises(TypeError, match="Expected Node"):
        extract_outline("not-a-node")  # type: ignore[arg-type]
