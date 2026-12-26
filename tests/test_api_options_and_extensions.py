"""Tests for Unpack parse/resolve options, Pass-2 ExtensionInline, slugify_id, xref_ext, engine digest, and module hygiene."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import asciidoctrine
from asciidoctrine import (
    lark_parser,
    parse,
    parse_ast,
    parse_file,
    parse_inlines,
    resolve,
    serialize_to_asciidoc,
    serialize_to_asg,
)
from asciidoctrine.catalog import WorkspaceCatalog
from asciidoctrine.nodes import Node, Paragraph, Ref, Section, Text
from asciidoctrine.resolver import SemanticResolver


def test_typed_options_and_exports_available() -> None:
    """ParseOptions, ResolveOptions, FullParseOptions, ExtensionInline, slugify_id, get_engine_digest are exported."""
    for name in (
        "ParseOptions",
        "ResolveOptions",
        "FullParseOptions",
        "ExtensionInline",
        "slugify_id",
        "get_engine_digest",
    ):
        assert name in asciidoctrine.__all__, (
            f"{name} missing from asciidoctrine.__all__"
        )
        assert hasattr(asciidoctrine, name)


def test_pass2_extension_inline_span_escape_and_prose_isolation() -> None:
    """extra_inline_macros compiles custom inline macros in Pass 2 with exact spans and escape support."""
    from asciidoctrine import ExtensionInline

    # 1. Custom inline macro with target and attributes gets exact SourceSpan
    doc = parse_ast(
        "Status: badge:v2.0[color=green] ok.\n",
        extra_inline_macros=["badge"],
    )
    para = doc.blocks[0]
    assert isinstance(para, Paragraph)
    ext_nodes = [n for n in para.inlines if isinstance(n, ExtensionInline)]
    assert len(ext_nodes) == 1
    ext = ext_nodes[0]
    assert ext.kind == "badge"
    assert ext.target == "v2.0"
    assert ext.attributes.get("color") == "green"
    assert ext.location is not None
    assert (ext.location.start_line, ext.location.start_col) == (1, 9)
    assert (ext.location.end_line, ext.location.end_col) == (1, 31)

    # ASG & AsciiDoc serialization (positional + named attrs round-trip cleanly pre- and post-resolve)
    asg = serialize_to_asg(ext, include_locations=False)
    assert asg["name"] == "extension"
    assert asg["type"] == "inline"
    assert asg["kind"] == "badge"
    assert asg["target"] == "v2.0"
    assert serialize_to_asciidoc(ext) == "badge:v2.0[color=green]"

    pos_doc = parse_ast(
        "Status: badge:v2.0[New, color=green].\n",
        extra_inline_macros=["badge"],
    )
    pos_ext = next(n for n in pos_doc.walk() if isinstance(n, ExtensionInline))
    assert serialize_to_asciidoc(pos_ext) == "badge:v2.0[New, color=green]"
    pos_resolved = resolve(pos_doc)
    pos_ext_resolved = next(
        n for n in pos_resolved.walk() if isinstance(n, ExtensionInline)
    )
    assert serialize_to_asciidoc(pos_ext_resolved) == "badge:v2.0[New, color=green]"

    # Container ExtensionBlock preserves child blocks/inlines when serialized to AsciiDoc
    container_ext = asciidoctrine.ExtensionBlock(
        kind="returns-card", blocks=[Paragraph([Text("incremented value")])]
    )
    assert "incremented value" in serialize_to_asciidoc(container_ext)

    # 2. Empty-target inline macro (cite:[knuth1984])
    cite_nodes = parse_inlines("Ref cite:[knuth1984].", extra_inline_macros=["cite"])
    cites = [n for n in cite_nodes if isinstance(n, ExtensionInline)]
    assert len(cites) == 1
    assert cites[0].kind == "cite"
    assert cites[0].target == ""
    assert cites[0].attributes.get("style") == "knuth1984"

    # 3. Backslash escape produces literal Text, not ExtensionInline (including inside monospace)
    escaped = parse_inlines(
        r"Literal \badge:v2.0[color=green] here.",
        extra_inline_macros=["badge"],
    )
    assert not any(isinstance(n, ExtensionInline) for n in escaped)
    assert (
        "".join(n.plain_text for n in escaped)
        == "Literal badge:v2.0[color=green] here."
    )
    mono_escaped = parse_inlines(
        r"`\badge:v2.0[color=green]` and `\\badge:v2.0[]` and `\\link:foo[]`",
        extra_inline_macros=["badge", "link"],
    )
    assert not any(isinstance(n, ExtensionInline) for n in mono_escaped)
    assert (
        "".join(n.plain_text for n in mono_escaped)
        == r"badge:v2.0[color=green] and \badge:v2.0[] and \link:foo[]"
    )

    # 4. Boundary guard: mybadge:v2.0[] must not split into "my" + badge:
    boundary = parse_inlines("mybadge:v2.0[ok]", extra_inline_macros=["badge"])
    assert not any(isinstance(n, ExtensionInline) for n in boundary)
    assert "".join(n.plain_text for n in boundary) == "mybadge:v2.0[ok]"

    # 5. Ordinary prose without extra_inline_macros never produces ExtensionInline
    prose = parse_ast("Type hint dict:str[int] stays text.\n")
    prose_para = prose.blocks[0]
    assert isinstance(prose_para, Paragraph)
    assert not any(isinstance(n, ExtensionInline) for n in prose_para.inlines)
    assert prose_para.plain_text == "Type hint dict:str[int] stays text."

    # 6. Invalid macro name raises ValueError eagerly even on plain prose or empty text
    with pytest.raises(ValueError):
        parse_inlines("bad macro:foo[]", extra_inline_macros=["bad macro!"])
    with pytest.raises(ValueError):
        parse_inlines("Plain prose without colons", extra_inline_macros=["123bad"])
    with pytest.raises(ValueError):
        parse_inlines("", extra_inline_macros=["123bad"])
    with pytest.raises(ValueError):
        parse_ast("Plain prose without colons\n", extra_inline_macros=["123bad"])


def test_parse_auto_populates_extra_inline_macros_from_macro_handlers(
    tmp_path: Path,
) -> None:
    """parse() and parse_file() auto-populate Pass-2 extra_inline_macros from macro_handlers keys."""
    from asciidoctrine import ExtensionInline

    seen_spans: list[tuple[int, int]] = []

    def handle_badge(node: Node, resolver: SemanticResolver) -> Text:
        assert isinstance(node, ExtensionInline)
        assert node.location is not None
        seen_spans.append((node.location.start_col, node.location.end_col))
        return Text(f"[{node.target}:{node.attributes.get('color', '')}]")

    doc = parse(
        "Status: badge:v2.0[color=green] and \\badge:raw[x].\n",
        macro_handlers={"badge": handle_badge},
    )
    para = doc.blocks[0]
    assert isinstance(para, Paragraph)
    assert para.plain_text == "Status: [v2.0:green] and badge:raw[x]."
    assert seen_spans == [(9, 31)]

    # Same through parse_file
    adoc_file = tmp_path / "sample.adoc"
    adoc_file.write_text("File: badge:ok[color=blue].\n", encoding="utf-8")
    file_doc = parse_file(adoc_file, macro_handlers={"badge": handle_badge})
    assert file_doc.blocks[0].plain_text == "File: [ok:blue]."


def test_slugify_id_and_collision_safe_section_ids_before_catalog() -> None:
    """SemanticResolver assigns collision-safe section IDs before catalog indexing and honors attributes."""
    from asciidoctrine import slugify_id

    assert slugify_id("Getting Started") == "_getting_started"
    assert slugify_id("Getting Started", prefix="", separator="-") == "getting-started"
    assert slugify_id("Hello, World! (v2)") == "_hello_world_v2"
    assert slugify_id("!!!") == ""

    # Collision avoidance skipping explicit [#_overview_2] and resolving shorthand xref <<_overview>>
    doc = parse(
        "= Guide\n\n"
        "See <<_overview>>.\n\n"
        "== Overview\n\nBody 1.\n\n"
        "== Overview\n\nBody 2.\n\n"
        "[#_overview_2]\n"
        "== Explicit\n\nBody 3.\n\n"
        "== Overview\n\nBody 4.\n"
    )
    sections = doc.find_all(Section)
    assert [s.id for s in sections] == [
        "_overview",
        "_overview_3",
        "_overview_2",
        "_overview_4",
    ]

    refs = [r for r in doc.find_all(Ref) if r.variant == "xref"]
    assert len(refs) == 1
    assert refs[0].resolved_strategy == "same_file"
    assert refs[0].target_node_instance is sections[0]

    # Document :idprefix: and :idseparator: attributes
    custom_doc = parse(":idprefix:\n:idseparator: -\n\n== First Heading\n\nBody.\n")
    assert custom_doc.find_all(Section)[0].id == "first-heading"

    # Opt-out via assign_section_ids=False, header :!sectids: / :sectids!:, and body toggling
    no_id_doc = parse("== No Auto ID\n\nBody.\n", assign_section_ids=False)
    assert no_id_doc.find_all(Section)[0].id is None

    negated_prefix = parse("= Title\n:!sectids:\n\n== Overview\n\nBody.\n")
    assert negated_prefix.find_all(Section)[0].id is None

    negated_suffix = parse("= Title\n:sectids!:\n\n== Overview\n\nBody.\n")
    assert negated_suffix.find_all(Section)[0].id is None

    body_toggled = parse(
        "== First\n\nBody 1.\n\n:!sectids:\n\n== Second\n\nBody 2.\n\n:sectids:\n\n== Third\n\nBody 3.\n"
    )
    assert [s.id for s in body_toggled.find_all(Section)] == [
        "_first",
        None,
        "_third",
    ]


def test_workspace_builder_indexes_auto_assigned_section_ids() -> None:
    """WorkspaceBuilder indexes auto-assigned section IDs for cross-file xrefs without mutating raw ASTs."""
    from asciidoctrine import MemoryLoader, WorkspaceBuilder

    loader = MemoryLoader(
        {
            "index.adoc": "= Home\n\nSee xref:guide.adoc#_overview[].\n",
            "guide.adoc": "= Guide\n\n== Overview\n\nDetails.\n",
        },
        base_dir="/workspace",
    )
    builder = WorkspaceBuilder("/workspace", loader=loader)
    resolved = builder.build()

    # Raw AST stays un-mutated
    assert builder.raw_documents["guide.adoc"].find_all(Section)[0].id is None

    # Catalog and resolved cross-file xref bind to the auto-assigned section ID
    assert "guide.adoc#_overview" in builder.catalog.by_fqid
    guide_sec = resolved["guide.adoc"].find_all(Section)[0]
    assert guide_sec.id == "_overview"
    xref = next(r for r in resolved["index.adoc"].find_all(Ref) if r.variant == "xref")
    assert xref.resolved_strategy == "cross_file"
    assert xref.target_node_instance is guide_sec


def test_resolver_xref_ext_rewrites_after_catalog_lookup() -> None:
    """xref_ext rewrites interdocument .adoc targets to .html without breaking WorkspaceCatalog lookup."""
    catalog = WorkspaceCatalog()
    target_doc = parse("== Details\n\nBody.\n")
    catalog.index_document("guides/intro.adoc", target_doc)

    doc = parse(
        "See xref:guides/intro.adoc#_details[Details], xref:other.adoc[Other], "
        "xref:#local[Local], and link:https://example.com/doc.adoc[External].\n",
        catalog=catalog,
        current_file_id="index.adoc",
        xref_ext=".html",
    )
    refs = doc.find_all(Ref)
    xrefs = [r for r in refs if r.variant == "xref"]
    links = [r for r in refs if r.variant == "link"]

    assert xrefs[0].resolved_strategy == "cross_file"
    assert xrefs[0].target == "guides/intro.html#_details"
    assert xrefs[1].target == "other.html"
    assert xrefs[2].target == "#local"
    assert links[0].target == "https://example.com/doc.adoc"

    # resolve() also accepts xref_ext via Unpack[ResolveOptions]
    raw = parse_ast("See xref:page.adoc#top[Top].\n")
    resolved = resolve(raw, xref_ext="html")
    assert resolved.find_all(Ref)[0].target == "page.html#top"


def test_get_engine_digest_deterministic_sha256() -> None:
    """get_engine_digest() returns a stable 64-char SHA-256 hex digest over version and grammar files."""
    from asciidoctrine import get_engine_digest

    digest1 = get_engine_digest()
    digest2 = get_engine_digest()
    assert digest1 == digest2
    assert re.fullmatch(r"[0-9a-f]{64}", digest1)


def test_lark_parser_shim_deleted_no_private_pipeline_imports_and_explicit_all() -> (
    None
):
    """lark_parser.__getattr__ shim is gone, pipeline uses public APIs, and public modules declare __all__."""
    assert "__getattr__" not in vars(lark_parser)
    with pytest.raises(AttributeError):
        _ = lark_parser.parse  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        _ = lark_parser.parse_file  # type: ignore[attr-defined]

    pipeline_src = (
        Path(__file__).resolve().parents[1] / "src" / "asciidoctrine" / "pipeline.py"
    ).read_text(encoding="utf-8")
    assert "_parse_ast_impl" not in pipeline_src
    assert "_derive_file_id" not in pipeline_src
    assert "_read_via_loader_or_path" not in pipeline_src

    pkg_root = Path(__file__).resolve().parents[1] / "src" / "asciidoctrine"
    missing_all: list[str] = []
    for py_file in sorted(pkg_root.glob("*.py")):
        if py_file.name.startswith("_") and py_file.name != "__init__.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        has_all = any(
            isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets)
            for n in tree.body
        )
        if not has_all:
            missing_all.append(py_file.name)
    assert missing_all == [], f"Public submodules missing __all__: {missing_all}"


def test_node_walk_and_visitors_traverse_header_titles_and_footnotes_without_double_visit() -> (
    None
):
    """Node.walk(), find_all(), NodeVisitor, NodeTransformer, and WorkspaceCatalog visit header, titles, and footnotes once."""
    from asciidoctrine import WorkspaceCatalog, parse
    from asciidoctrine.nodes import (
        IndexTerm,
        NodeTransformer,
        NodeVisitor,
        Ref,
    )

    src = (
        "= Doc ((HeaderTerm))footnote:[Header fn ((HeaderFnTerm)).]\n\n"
        "== Section [[sec-inline-anchor]] ((SectionTerm))\n\n"
        ".Block ((BlockTerm))\n"
        "Body textfootnote:[Footnote with ((FootnoteTerm)).].\n\n"
        "[discrete]\n"
        "=== Discrete ((DiscreteTerm))\n"
    )
    doc = parse(src)

    expected_terms = [
        "HeaderTerm",
        "HeaderFnTerm",
        "SectionTerm",
        "BlockTerm",
        "FootnoteTerm",
        "DiscreteTerm",
    ]

    # find_all() via Node.walk() finds all 6 index terms exactly once
    terms = [t.terms[0] for t in doc.find_all(IndexTerm)]
    assert terms == expected_terms

    # NodeVisitor.generic_visit() visits each IndexTerm exactly once (no double-visiting)
    visited_terms: list[str] = []

    class _TermCollector(NodeVisitor):
        def visit_indexterm(self, node: IndexTerm) -> None:
            visited_terms.append(node.terms[0])

    _TermCollector().visit(doc)
    assert visited_terms == expected_terms

    # NodeTransformer.generic_visit() visits header, titles, and footnote inlines once
    transformed_terms: list[str] = []

    class _TermTransformer(NodeTransformer):
        def visit_indexterm(self, node: IndexTerm) -> Node:
            transformed_terms.append(node.terms[0])
            return node

        def visit_text(self, node: Text) -> Node:
            return node

    _TermTransformer().visit(doc)
    assert transformed_terms == expected_terms

    # WorkspaceCatalog indexes inline anchors inside section titles
    catalog = WorkspaceCatalog()
    catalog.index_document("doc.adoc", doc)
    anchors = [r for r in doc.find_all(Ref) if r.variant == "anchor"]
    assert any(a.target == "sec-inline-anchor" for a in anchors)
    assert "doc.adoc#sec-inline-anchor" in catalog.by_fqid

    # Standalone Document.footnotes (not duplicated in body Ref.inlines) are also walked & visited
    from asciidoctrine.footnotes import FootnoteEntry
    from asciidoctrine.nodes import Document

    standalone_fn_term = IndexTerm(terms=["StandaloneFnTerm"], variant="flow_double")
    standalone_doc = Document(blocks=[])
    standalone_doc.footnotes = [
        FootnoteEntry(id=None, index=1, inlines=[standalone_fn_term])
    ]
    assert [t.terms[0] for t in standalone_doc.find_all(IndexTerm)] == [
        "StandaloneFnTerm"
    ]
    visited_terms.clear()
    _TermCollector().visit(standalone_doc)
    assert visited_terms == ["StandaloneFnTerm"]
    transformed_terms.clear()
    _TermTransformer().visit(standalone_doc)
    assert transformed_terms == ["StandaloneFnTerm"]


def test_pipeline_parse_option_keys_introspected_from_typed_dict() -> None:
    """pipeline._PARSE_OPTION_KEYS matches ParseOptions.__required_keys__ | __optional_keys__."""
    from asciidoctrine import pipeline
    from asciidoctrine.lark_parser import ParseOptions

    expected = frozenset(
        ParseOptions.__required_keys__ | ParseOptions.__optional_keys__
    )
    assert pipeline._PARSE_OPTION_KEYS == expected
