"""Unit tests for typed AST node helpers and ASG serialization (Task 8.1)."""

from __future__ import annotations

import pytest

import asciidoctrine
from asciidoctrine import (
    Document,
    Node,
    SemanticResolver,
    TableSections,
    WorkspaceCatalog,
    parse,
    parse_ast,
    serialize_to_asg,
)
from asciidoctrine.nodes import (
    DescriptionList,
    DescriptionListItem,
    Paragraph,
    Section,
    Span,
    Table,
    Text,
    Title,
)

pytestmark = pytest.mark.unit


def test_public_node_and_span_exports_in_all() -> None:
    """Top-level __all__ exports typed AST/ASG symbols and omits removed helpers."""
    expected_present = (
        "Node",
        "BlockNode",
        "InlineNode",
        "Document",
        "ExtensionBlock",
        "InlineImage",
        "Icon",
        "SourceSpan",
        "ColumnSpec",
        "FootnoteEntry",
        "TableSections",
        "SemanticResolver",
        "PreprocessorWarning",
        "serialize_to_asg",
        "parse",
        "parse_ast",
    )
    for name in expected_present:
        assert name in asciidoctrine.__all__

    removed = (
        "ASGResolver",
        "Section",
        "Paragraph",
        "Text",
        "Docinfo",
        "extract_plain_text",
        "get_document_title",
        "partition_table_rows",
        "resolve_docinfo",
    )
    for name in removed:
        assert name not in asciidoctrine.__all__
    assert "parse_cols" in asciidoctrine.__all__
    assert "FootnoteRegistry" in asciidoctrine.__all__


def test_document_title_property() -> None:
    """Document.document_title extracts title from header.title or fallback title."""
    ast = parse_ast("= My _Awesome_ Guide\n\nBody.\n")
    assert ast.document_title == "My Awesome Guide"

    assert Document().document_title is None

    fallback_doc = Document()
    fallback_doc.title = [Text("Alt Title")]
    assert fallback_doc.document_title == "Alt Title"

    attr_doc = Document(attributes={"title": "Attr Title"})
    assert attr_doc.document_title == "Attr Title"


def test_table_partition_rows() -> None:
    """Table.partition_rows() splits header, body, and footer rows without mutating the Table."""
    ast = parse_ast('[options="header"]\n|===\n| H1 | H2\n| C1 | C2\n|===\n')
    table = ast.blocks[0]
    assert isinstance(table, Table)

    sections = table.partition_rows()
    assert isinstance(sections, TableSections)
    head, body, footer = sections
    assert len(head) == 1 and len(body) == 1 and footer == []
    assert (
        sections.header == head and sections.body == body and sections.footer == footer
    )
    assert head[0].cells[0].plain_text == "H1"
    assert body[0].cells[0].plain_text == "C1"
    assert len(table.rows) == 2

    plain_ast = parse_ast("|===\n| A | B\n|===\n")
    plain_table = plain_ast.blocks[0]
    assert isinstance(plain_table, Table)
    h_plain, b_plain, f_plain = plain_table.partition_rows()
    assert h_plain == [] and len(b_plain) == 1 and f_plain == []

    empty_header_table = Table(attributes={"options": ["header"]})
    assert empty_header_table.partition_rows() == TableSections([], [], [])


def test_node_id_and_role_properties() -> None:
    """Node.id and Node.role read/normalize attributes['id'] and attributes['role']."""
    para = Paragraph([Text("hello")])
    assert para.id is None
    assert para.role is None

    para.id = "my-para"
    assert para.id == "my-para"
    assert para.attributes["id"] == "my-para"

    para.id = None
    assert para.id is None
    assert "id" not in para.attributes

    para_str_role = Paragraph([Text("x")], attributes={"role": "lead highlight"})
    assert para_str_role.role == "lead highlight"
    assert para_str_role.roles == ("lead", "highlight")
    assert para_str_role.has_role("lead")

    para_list_role = Paragraph([Text("y")], attributes={"role": ["a", "", "b"]})
    assert para_list_role.role == "a b"

    para_int_role = Paragraph([Text("z")], attributes={"role": 42})
    assert para_int_role.role == "42"


def test_description_list_item_plain_text() -> None:
    """DescriptionListItem.plain_text joins terms and description blocks."""
    ast = parse_ast("CPU:: Central Processing Unit\nRAM:: Random Access Memory\n")
    dlist = ast.blocks[0]
    assert isinstance(dlist, DescriptionList)

    assert "CPU" in dlist.plain_text and "Central Processing Unit" in dlist.plain_text
    assert "RAM" in dlist.plain_text and "Random Access Memory" in dlist.plain_text

    item0 = dlist.items[0]
    assert isinstance(item0, DescriptionListItem)
    assert item0.plain_text == "CPU\nCentral Processing Unit"


def test_node_find_all_and_find_first() -> None:
    """Node.find_all() and Node.find_first() filter by node type(s) and optional role."""
    ast = parse_ast("= Doc\n\n== Sec\n\n[.lead]#First *bold*#\n\n[.note]#second#\n")

    all_spans = ast.find_all(Span)
    assert len(all_spans) == 3

    lead_spans = ast.find_all(Span, role="lead")
    assert len(lead_spans) == 1
    assert lead_spans[0].plain_text == "First bold"

    multi_matches = ast.find_all((Section, Paragraph))
    assert any(isinstance(n, Section) for n in multi_matches)
    assert len([n for n in multi_matches if isinstance(n, Paragraph)]) == 2

    first_note = ast.find_first(Span, role="note")
    assert first_note is not None
    assert first_note.plain_text == "second"

    assert ast.find_first(Table) is None
    assert ast.find_first(Span, role="nonexistent") is None


def test_node_pretty() -> None:
    """Node.pretty() produces indented tree outline with optional locations."""
    ast = parse_ast("Hello *world*.\n")

    outline = ast.pretty()
    lines = outline.splitlines()
    assert lines[0].startswith("Document(")
    assert any(line.startswith("  Paragraph(") for line in lines)
    assert any(line.startswith("    Span(") for line in lines)
    assert "[" not in lines[0]

    outline_loc = ast.pretty(include_locations=True)
    loc_lines = outline_loc.splitlines()
    assert "[1:1-" in loc_lines[0]


def test_node_getattr_diagnostics() -> None:
    """Node.__getattr__ gives helpful AttributeError messages for common mistakes."""
    para = Paragraph([Text("hi")], attributes={"custom_key": "val"})

    with pytest.raises(AttributeError, match="use serialize_to_asg\\(node\\) instead"):
        _ = para.to_dict

    for dict_method in ("get", "keys", "items", "values"):
        with pytest.raises(AttributeError, match="is a typed Node, not a dict"):
            _ = getattr(para, dict_method)

    with pytest.raises(
        AttributeError,
        match="in node\\.attributes; use node\\.attributes\\.get\\('custom_key'\\)",
    ):
        _ = para.custom_key

    with pytest.raises(AttributeError, match="Did you mean: inlines"):
        _ = para.inline

    with pytest.raises(AttributeError, match="Child collections: inlines"):
        _ = para.zzzz_unknown

    with pytest.raises(AttributeError):
        _ = para._private_missing


def test_serialize_to_asg() -> None:
    """serialize_to_asg serializes Nodes and Titles with optional locations and strict_tck."""
    ast = parse_ast("= Doc Title\n\nHello *bold*.\n")

    asg = serialize_to_asg(ast)
    assert isinstance(asg, dict)
    assert asg["name"] == "document"
    assert "location" in asg
    assert asg["blocks"][0]["inlines"][1]["variant"] == "strong"

    asg_no_loc = serialize_to_asg(ast, include_locations=False)
    assert isinstance(asg_no_loc, dict)
    assert "location" not in asg_no_loc
    assert "location" not in asg_no_loc["blocks"][0]

    empty_doc = Document(blocks=[Paragraph()])
    tck_asg = serialize_to_asg(empty_doc, strict_tck=True, include_locations=False)
    assert isinstance(tck_asg, dict)
    assert "location" not in tck_asg
    assert "inlines" not in tck_asg["blocks"][0]

    title = Title([Text("My Title")])
    title_asg = serialize_to_asg(title, include_locations=False)
    assert title_asg == [{"name": "text", "type": "string", "value": "My Title"}]


def test_parse_exported_and_resolves() -> None:
    """parse() resolves attributes, locations, catalog, and macros on a Document."""
    source = "= Doc Title\n:greeting: Hello\n\n{greeting} *world*.\n"
    doc_resolved = parse(source)
    assert isinstance(doc_resolved, Document)
    asg_with_loc = serialize_to_asg(doc_resolved)
    assert asg_with_loc["name"] == "document"
    assert asg_with_loc["attributes"]["greeting"] == "Hello"
    assert "location" in asg_with_loc

    ast_resolved = SemanticResolver().resolve(parse_ast(source))
    assert ast_resolved.blocks[0].plain_text == "Hello world."

    asg_no_loc = serialize_to_asg(doc_resolved, include_locations=False)
    assert "location" not in asg_no_loc
    assert "location" not in asg_no_loc["blocks"][0]

    catalog = WorkspaceCatalog()
    target_doc = parse_ast("[[sec-a]]\n== Target Section\n\nBody.\n")
    catalog.index_document("other.adoc", target_doc)
    doc_xref = parse(
        "See <<other.adoc#sec-a,Other>>.\n",
        catalog=catalog,
        current_file_id="index.adoc",
    )
    asg_xref = serialize_to_asg(doc_xref)
    ref_node = asg_xref["blocks"][0]["inlines"][1]
    assert ref_node["name"] == "ref"
    assert ref_node["resolved_strategy"] == "cross_file"

    def badge_handler(node: Node, resolver: SemanticResolver) -> Text:
        return Text("[BADGE]")

    doc_macro = parse(
        "Status: badge:ok[]\n",
        macro_handlers={"badge": badge_handler},
    )
    asg_macro = serialize_to_asg(doc_macro)
    assert asg_macro["blocks"][0]["inlines"][1]["value"] == "[BADGE]"
