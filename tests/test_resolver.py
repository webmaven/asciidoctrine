import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

import pytest

from asciidoctrine import ColumnSpec, FootnoteEntry, serialize_to_asg
from asciidoctrine.docinfo import resolve_docinfo
from asciidoctrine.nodes import (
    AttributeEntry,
    Attributes,
    Comment,
    Document,
    Header,
    Paragraph,
    Ref,
    Section,
    Table,
    TableCell,
    TableRow,
    Text,
    Title,
)
from asciidoctrine.resolver import SemanticResolver
from asciidoctrine.workspace import WorkspaceBuilder, WorkspaceCatalog

pytestmark = pytest.mark.unit


def test_resolver():
    doc = Document()
    doc.attributes = {"name": "World"}

    p = Paragraph(inlines=[Text("Hello {name}!")])
    doc.blocks.append(p)

    resolver = SemanticResolver()
    resolved = resolver.resolve(doc)
    asg = serialize_to_asg(resolved)

    expected_text = "Hello World!"
    actual_text = asg["blocks"][0]["inlines"][0]["value"]

    print(f"Actual text: {actual_text}")
    assert actual_text == expected_text
    print("Test passed!")


def test_resolver_block_attribute_cleaning_and_comment_removal():
    from asciidoctrine.nodes import Node, Paragraph, Text

    class MockComment(Node):
        def __init__(self):
            super().__init__()
            self.name = "comment"
            self.type = "block"

    doc = Document()
    doc.attributes = {}

    p_with_attrs = Paragraph(inlines=[Text("Some text")])
    p_with_attrs.attributes = {
        "style": "source",
        "1": "source",
        "positional": ["source"],
        "my-named-attr": "value",
    }

    p_with_only_positional = Paragraph(inlines=[Text("Other text")])
    p_with_only_positional.attributes = {
        "positional": ["some-style"],
        "style": "some-style",
    }

    comment_node = MockComment()

    doc.blocks.extend([p_with_attrs, p_with_only_positional, comment_node])

    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))

    # 1. Verify comment block is removed
    asg_block_names = [b["name"] for b in asg.get("blocks", [])]
    assert "comment" not in asg_block_names
    assert len(asg_block_names) == 2

    # 2. Verify p_with_attrs has had its positional/digit attributes removed, keeping my-named-attr and style
    cleaned_p = asg["blocks"][0]
    assert "attributes" in cleaned_p
    assert "my-named-attr" in cleaned_p["attributes"]
    assert "style" in cleaned_p["attributes"]
    assert "positional" not in cleaned_p["attributes"]
    assert "1" not in cleaned_p["attributes"]

    # 3. Verify p_with_only_positional keeps style in attributes
    empty_p = asg["blocks"][1]
    assert "attributes" in empty_p
    assert "style" in empty_p["attributes"]
    assert "positional" not in empty_p["attributes"]


# ---------------------------------------------------------------------------
# Additional resolver tests (WorkspaceCatalog, WorkspaceBuilder, SemanticResolver paths)
# ---------------------------------------------------------------------------


class TestWorkspaceCatalog:
    def test_index_document_root_indexed(self) -> None:
        catalog = WorkspaceCatalog()
        doc = Document()
        catalog.index_document("main.adoc", doc)
        assert "main.adoc#" in catalog.by_fqid
        assert catalog.by_fqid["main.adoc#"] is doc

    def test_index_document_with_anchor_id(self) -> None:
        catalog = WorkspaceCatalog()
        doc = Document()
        sec = Section(level=1, title=Title(inlines=[Text("Intro")]))
        sec.attributes["id"] = "intro"
        doc.blocks.append(sec)

        catalog.index_document("guide.adoc", doc)
        assert "guide.adoc#intro" in catalog.by_fqid
        assert catalog.by_fqid["guide.adoc#intro"] is sec
        assert "guide.adoc" in catalog.by_local_id["intro"]

    def test_index_document_with_header(self) -> None:
        catalog = WorkspaceCatalog()
        doc = Document()
        header = Header(title=Title(inlines=[Text("Doc")]))
        doc.header = header
        catalog.index_document("doc.adoc", doc)
        # header itself is traversed without error
        assert "doc.adoc#" in catalog.by_fqid

    def test_index_document_id_object_with_value_attr(self) -> None:
        """Cover the `hasattr(node_id, 'value')` branch in index_document."""
        catalog = WorkspaceCatalog()
        doc = Document()
        sec = Section(level=1)

        class NodeIdWrapper:
            def __init__(self, v: str) -> None:
                self.value = v

        sec.attributes["id"] = NodeIdWrapper("wrapped-id")
        doc.blocks.append(sec)
        catalog.index_document("f.adoc", doc)
        assert "f.adoc#wrapped-id" in catalog.by_fqid

    def test_index_document_no_duplicate_file_entries(self) -> None:
        catalog = WorkspaceCatalog()
        doc1 = Document()
        doc2 = Document()
        sec = Section(level=1)
        sec.attributes["id"] = "shared"
        doc1.blocks.append(sec)
        doc2.blocks.append(Section(level=1, title=Title(inlines=[Text("x")])))

        catalog.index_document("a.adoc", doc1)
        catalog.index_document("b.adoc", doc2)
        # "shared" id only in a.adoc
        assert "a.adoc" in catalog.by_local_id["shared"]
        assert "b.adoc" not in catalog.by_local_id["shared"]


# ---------------------------------------------------------------------------
# WorkspaceBuilder
# ---------------------------------------------------------------------------


class TestWorkspaceBuilder:
    def _create_workspace(self, files: dict[str, str]) -> str:
        """Helper: write adoc files to a temp directory and return its path."""
        tmpdir = tempfile.mkdtemp()
        for filename, content in files.items():
            p = Path(tmpdir) / filename
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return tmpdir

    def test_build_single_file(self) -> None:
        tmpdir = self._create_workspace({"doc.adoc": "= Hello\n\nParagraph."})
        builder = WorkspaceBuilder(tmpdir)
        docs = builder.build()
        assert "doc.adoc" in docs
        assert isinstance(docs["doc.adoc"], Document)
        assert docs["doc.adoc"].name == "document"

    def test_discover_and_parse_populates_raw_documents(self) -> None:
        tmpdir = self._create_workspace(
            {"a.adoc": "Paragraph A.", "sub/b.adoc": "Paragraph B."}
        )
        builder = WorkspaceBuilder(tmpdir)
        builder.discover_and_parse_project()
        assert "a.adoc" in builder.raw_documents
        assert "sub/b.adoc" in builder.raw_documents

    def test_index_workspace_symbols(self) -> None:
        tmpdir = self._create_workspace({"doc.adoc": "= Doc\n\nText."})
        builder = WorkspaceBuilder(tmpdir)
        builder.discover_and_parse_project()
        builder.index_workspace_symbols()
        assert "doc.adoc#" in builder.catalog.by_fqid

    def test_resolve_workspace_semantics(self) -> None:
        tmpdir = self._create_workspace({"doc.adoc": "= Title\n\nContent."})
        builder = WorkspaceBuilder(tmpdir)
        builder.discover_and_parse_project()
        builder.index_workspace_symbols()
        builder.resolve_workspace_semantics()
        assert "doc.adoc" in builder.resolved_documents

    def test_get_file_id_is_posix(self) -> None:
        tmpdir = self._create_workspace({"sub/doc.adoc": ""})
        builder = WorkspaceBuilder(tmpdir)
        abs_path = Path(tmpdir) / "sub" / "doc.adoc"
        fid = builder._get_file_id(abs_path.resolve())
        assert "\\" not in fid
        assert fid == "sub/doc.adoc"

    def test_build_with_custom_parser(self) -> None:
        tmpdir = self._create_workspace({"doc.adoc": "= Test\n\nText."})

        class FakeParser:
            def parse(self, content: str) -> Document:
                doc = Document()
                doc.blocks.append(Paragraph(inlines=[Text("fake")]))
                return doc

        builder = WorkspaceBuilder(tmpdir, parser=FakeParser())
        graphs = builder.build()
        assert "doc.adoc" in graphs
        graphs_second = builder.build()
        assert list(graphs_second.keys()) == ["doc.adoc"]
        assert builder.diagnostics == []


# ---------------------------------------------------------------------------
# resolve_docinfo
# ---------------------------------------------------------------------------


class TestResolveDocinfoFiles:
    def _make_doc(self, attrs: dict[str, Any], base_dir: str | None = None) -> Document:
        doc = Document(base_dir=base_dir)
        doc.attributes = attrs
        return doc

    def test_no_docinfo_attr_returns_empty(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        doc = self._make_doc({})
        head, foot = resolve_docinfo(doc)
        assert head == ""
        assert foot == ""

    def test_shared_docinfo_reads_html(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "docinfo.html").write_text("<meta/>", encoding="utf-8")
            doc = self._make_doc({"docinfo": "shared"}, base_dir=tmpdir)
            head, foot = resolve_docinfo(doc)
            assert "<meta/>" in head
            assert foot == ""

    def test_shared_docinfo_footer(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "docinfo-footer.html").write_text(
                "<footer/>", encoding="utf-8"
            )
            doc = self._make_doc({"docinfo": "shared"}, base_dir=tmpdir)
            head, foot = resolve_docinfo(doc)
            assert "<footer/>" in foot

    def test_private_docinfo_reads_docname(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "mydoc-docinfo.html").write_text(
                "<priv/>", encoding="utf-8"
            )
            doc = self._make_doc({"docinfo": "private"}, base_dir=tmpdir)
            head, foot = resolve_docinfo(doc, current_file_id="mydoc.adoc")
            assert "<priv/>" in head

    def test_docinfofiles_custom_file(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "extra.html").write_text("<extra/>", encoding="utf-8")
            doc = self._make_doc({"docinfofiles": "extra.html"}, base_dir=tmpdir)
            head, foot = resolve_docinfo(doc)
            assert "<extra/>" in head

    def test_docinfofiles_footer_detection(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "docinfo-footer-extra.html").write_text(
                "<fn/>", encoding="utf-8"
            )
            doc = self._make_doc(
                {"docinfofiles": "docinfo-footer-extra.html"}, base_dir=tmpdir
            )
            head, foot = resolve_docinfo(doc)
            assert "<fn/>" in foot

    def test_attribute_substitution_in_docinfo(self) -> None:
        from asciidoctrine.docinfo import resolve_docinfo

        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "docinfo.html").write_text(
                "Version: {version}", encoding="utf-8"
            )
            doc = self._make_doc(
                {"docinfo": "shared", "version": "2.0"}, base_dir=tmpdir
            )
            head, _ = resolve_docinfo(doc)
            assert "Version: 2.0" in head

    def test_confined_loader_blocks_escape(self) -> None:
        """confined=True on FsLoader and MemoryLoader raises AsciiDocConfinementError on escape."""
        from asciidoctrine.docinfo import resolve_docinfo
        from asciidoctrine.errors import AsciiDocConfinementError
        from asciidoctrine.loader import FsLoader, MemoryLoader

        with tempfile.TemporaryDirectory() as tmpdir:
            outside = tempfile.mkdtemp()
            outside_file = Path(outside) / "docinfo.html"
            outside_file.write_text("<outside/>", encoding="utf-8")
            loader = FsLoader(base_dir=tmpdir, confined=True)
            doc_files = self._make_doc(
                {"docinfofiles": str(outside_file)}, base_dir=tmpdir
            )
            with pytest.raises(AsciiDocConfinementError):
                resolve_docinfo(doc_files, loader=loader)

            doc_rel_escape = self._make_doc(
                {"docinfofiles": "../outside-docinfo.html"}, base_dir=tmpdir
            )
            with pytest.raises(AsciiDocConfinementError):
                resolve_docinfo(doc_rel_escape, loader=loader)

            doc_dir = self._make_doc(
                {"docinfo": "shared", "docinfodir": outside}, base_dir=tmpdir
            )
            with pytest.raises(AsciiDocConfinementError):
                resolve_docinfo(doc_dir, loader=loader)

        mem_loader = MemoryLoader(
            {"/workspace/docs/docinfo.html": "<ok/>"},
            base_dir="/workspace/docs",
            confined=True,
        )
        mem_doc_files = self._make_doc(
            {"docinfofiles": "../../secret.html"}, base_dir="/workspace/docs"
        )
        with pytest.raises(AsciiDocConfinementError):
            resolve_docinfo(mem_doc_files, loader=mem_loader)

        mem_doc_dir = self._make_doc(
            {"docinfo": "shared", "docinfodir": "../../"}, base_dir="/workspace/docs"
        )
        with pytest.raises(AsciiDocConfinementError):
            resolve_docinfo(mem_doc_dir, loader=mem_loader)

    def test_explicit_base_dir_overrides_doc_base_dir_with_loader(
        self, tmp_path: Path
    ) -> None:
        """Explicit base_dir= overrides doc.base_dir when resolving via a loader."""
        from asciidoctrine.docinfo import resolve_docinfo
        from asciidoctrine.loader import FsLoader, MemoryLoader

        root_dir = tmp_path / "root"
        sub_dir = root_dir / "nested"
        sub_dir.mkdir(parents=True)
        (root_dir / "docinfo.html").write_text("<root-head/>", encoding="utf-8")
        (sub_dir / "docinfo.html").write_text("<nested-head/>", encoding="utf-8")

        fs_loader = FsLoader(base_dir=root_dir, confined=True)
        doc = self._make_doc({"docinfo": "shared"}, base_dir=str(root_dir))
        head, _ = resolve_docinfo(doc, loader=fs_loader, base_dir=sub_dir)
        assert head == "<nested-head/>"

        mem_loader = MemoryLoader(
            {
                "/ws/docinfo.html": "<ws-head/>",
                "/ws/sub/docinfo.html": "<sub-head/>",
            },
            base_dir="/ws",
            confined=True,
        )
        mem_doc = self._make_doc({"docinfo": "shared"}, base_dir="/ws")
        mem_head, _ = resolve_docinfo(mem_doc, loader=mem_loader, base_dir="/ws/sub")
        assert mem_head == "<sub-head/>"


# ---------------------------------------------------------------------------
# SemanticResolver footnote resolution
# ---------------------------------------------------------------------------


class TestFootnoteResolution:
    def _resolve_doc(self, doc: Document) -> dict[str, Any]:
        resolver = SemanticResolver()
        return serialize_to_asg(resolver.resolve(doc))

    def test_auto_numbered_footnote(self) -> None:
        doc = Document()
        footnote_ref = Ref(variant="footnote", target="")
        footnote_ref.inlines.append(Text("First footnote"))
        doc.blocks.append(Paragraph(inlines=[footnote_ref]))

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        assert len(resolver.footnotes) == 1
        fn = resolver.footnotes[0]
        assert fn.index == 1
        assert fn.id is None
        assert "First footnote" in fn.text
        assert asg["footnotes"][0]["index"] == 1

    def test_named_footnote_definition(self) -> None:
        doc = Document()
        footnote_ref = Ref(variant="footnote", target="fn-a")
        footnote_ref.inlines.append(Text("Named fn"))
        doc.blocks.append(Paragraph(inlines=[footnote_ref]))

        resolver = SemanticResolver()
        resolver.resolve(doc)

        assert "fn-a" in resolver.footnote_registry.by_id
        fn = resolver.footnote_registry.by_id["fn-a"]
        assert fn.id == "fn-a"
        assert fn.index == 1

    def test_named_footnote_backreference(self) -> None:
        """footnoteref:[id] with no inlines references existing footnote."""
        doc = Document()
        # First: define the named footnote
        first_ref = Ref(variant="footnote", target="fn-b")
        first_ref.inlines.append(Text("Defined here"))
        # Second: back-reference with no inlines
        back_ref = Ref(variant="footnote", target="fn-b")
        doc.blocks.append(Paragraph(inlines=[first_ref, back_ref]))

        resolver = SemanticResolver()
        resolver.resolve(doc)

        # Both should share the same index
        assert resolver.footnote_registry.by_id["fn-b"].index == 1

    def test_dangling_footnote_ref_creates_placeholder(self) -> None:
        """footnoteref:[id] with no prior definition creates a placeholder entry."""
        doc = Document()
        back_ref = Ref(variant="footnote", target="fn-missing")
        doc.blocks.append(Paragraph(inlines=[back_ref]))

        resolver = SemanticResolver()
        resolver.resolve(doc)

        assert "fn-missing" in resolver.footnote_registry.by_id
        fn = resolver.footnote_registry.by_id["fn-missing"]
        assert fn.text == ""
        assert fn.inlines == []

    def test_multiple_auto_footnotes_increment_counter(self) -> None:
        doc = Document()
        for i in range(3):
            fn_ref = Ref(variant="footnote", target="")
            fn_ref.inlines.append(Text(f"fn {i}"))
            doc.blocks.append(Paragraph(inlines=[fn_ref]))

        resolver = SemanticResolver()
        resolver.resolve(doc)

        assert len(resolver.footnotes) == 3
        assert [fn.index for fn in resolver.footnotes] == [1, 2, 3]


# ---------------------------------------------------------------------------
# SemanticResolver xref resolution (3-tier)
# ---------------------------------------------------------------------------


class TestXrefResolution:
    def _setup_catalog_and_docs(self) -> tuple[WorkspaceCatalog, Document, Document]:
        catalog = WorkspaceCatalog()

        doc1 = Document()
        sec = Section(level=1, title=Title(inlines=[Text("Intro")]))
        sec.attributes["id"] = "intro"
        doc1.blocks.append(sec)
        catalog.index_document("guide.adoc", doc1)

        doc2 = Document()
        catalog.index_document("other.adoc", doc2)

        return catalog, doc1, doc2

    def test_xref_tier1_explicit_file(self) -> None:
        catalog, doc1, doc2 = self._setup_catalog_and_docs()
        xref = Ref(variant="xref", target="guide.adoc#intro")
        doc2.blocks.append(Paragraph(inlines=[xref]))

        resolver = SemanticResolver(catalog=catalog, current_file_id="other.adoc")
        resolved_doc = resolver.resolve(doc2)
        resolved_xref = resolved_doc.blocks[0].inlines[0]

        # Resolve succeeded if no exception
        assert resolved_xref.resolved_strategy in ("same_file", "cross_file", None)

    def test_xref_tier2_local_anchor(self) -> None:
        catalog = WorkspaceCatalog()
        doc = Document()
        sec = Section(level=1)
        sec.attributes["id"] = "local-sec"
        doc.blocks.append(sec)
        catalog.index_document("curr.adoc", doc)

        xref = Ref(variant="xref", target="local-sec")
        p = Paragraph(inlines=[xref])
        doc2 = Document()
        doc2.blocks.append(p)
        # Don't add doc2 to catalog, but current_file_id points to doc which has the anchor
        catalog.index_document("curr.adoc", doc)

        resolver = SemanticResolver(catalog=catalog, current_file_id="curr.adoc")
        asg = serialize_to_asg(resolver.resolve(doc))
        assert asg["name"] == "document"

    def test_xref_tier3_global_lookup(self) -> None:
        catalog = WorkspaceCatalog()
        doc_a = Document()
        sec = Section(level=1)
        sec.attributes["id"] = "global-sec"
        doc_a.blocks.append(sec)
        catalog.index_document("a.adoc", doc_a)

        doc_b = Document()
        xref = Ref(variant="xref", target="global-sec")
        doc_b.blocks.append(Paragraph(inlines=[xref]))
        catalog.index_document("b.adoc", doc_b)

        resolver = SemanticResolver(catalog=catalog, current_file_id="b.adoc")
        asg = serialize_to_asg(resolver.resolve(doc_b))
        assert asg["name"] == "document"

    def test_xref_missing_raises_key_error(self) -> None:
        """Unresolved cross-reference emits structured diagnostic and sets strategy to unresolved."""
        catalog = WorkspaceCatalog()
        doc = Document()
        catalog.index_document("only.adoc", doc)

        xref = Ref(variant="xref", target="nonexistent#anchor")
        doc2 = Document()
        doc2.blocks.append(Paragraph(inlines=[xref]))

        resolver = SemanticResolver(catalog=catalog, current_file_id="only.adoc")
        asg = serialize_to_asg(resolver.resolve(doc2))
        assert len(resolver.diagnostics) == 1
        assert resolver.diagnostics[0].code == "unresolved_xref"
        assert resolver.diagnostics[0].target == "nonexistent#anchor"
        assert asg["blocks"][0]["inlines"][0]["resolved_strategy"] == "unresolved"

    def test_xref_file_only_target(self) -> None:
        """xref to file with no anchor (e.g. xref:guide.adoc[])."""
        catalog = WorkspaceCatalog()
        doc_target = Document()
        catalog.index_document("guide.adoc", doc_target)

        doc_src = Document()
        xref = Ref(variant="xref", target="guide.adoc")
        doc_src.blocks.append(Paragraph(inlines=[xref]))
        catalog.index_document("src.adoc", doc_src)

        resolver = SemanticResolver(catalog=catalog, current_file_id="src.adoc")
        asg = serialize_to_asg(resolver.resolve(doc_src))
        assert asg["name"] == "document"

    def test_xref_attribute_substitution_ordering_in_visit_ref(self) -> None:
        """xref:{otherdoc}[] substitutes attributes before splitting/catalog lookup in visit_ref."""
        from asciidoctrine.lark_parser import parse_ast

        catalog = WorkspaceCatalog()
        target_doc = parse_ast("[#target-sec]\n== Target Section\n\nTarget body.\n")
        catalog.index_document("guide.adoc", target_doc)

        src_doc = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Ref(variant="xref", target="{otherdoc}"),
                        Ref(variant="xref", target="{otherdoc}#{secid}"),
                    ]
                )
            ],
            attributes={"otherdoc": "guide.adoc", "secid": "target-sec"},
        )
        resolver = SemanticResolver(catalog=catalog, current_file_id="index.adoc")
        resolved = resolver.resolve(src_doc)
        assert resolver.diagnostics == []

        para = next(b for b in resolved.blocks if isinstance(b, Paragraph))
        refs = [n for n in para.inlines if isinstance(n, Ref) and n.variant == "xref"]
        assert len(refs) == 2

        assert refs[0].target == "guide.adoc"
        assert refs[0].resolved_strategy == "cross_file"
        assert refs[0].resolved_file_target == "guide.adoc"
        assert refs[0].resolved_anchor_target == ""
        assert refs[0].target_node_instance is target_doc

        assert refs[1].target == "guide.adoc#target-sec"
        assert refs[1].resolved_strategy == "cross_file"
        assert refs[1].resolved_file_target == "guide.adoc"
        assert refs[1].resolved_anchor_target == "target-sec"
        assert refs[1].target_node_instance is target_doc.blocks[0]


# ---------------------------------------------------------------------------
# SemanticResolver: visit_comment, visit_text, visit_attributes
# ---------------------------------------------------------------------------


class TestResolverVisitorMethods:
    def test_visit_comment_filters_out_comments(self) -> None:
        """Comments should be removed from block lists."""

        doc = Document()
        doc.blocks.append(Paragraph(inlines=[Text("keep me")]))
        doc.blocks.append(Comment(value="this is a comment"))

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        names = [b["name"] for b in asg["blocks"]]
        assert "comment" not in names
        assert "paragraph" in names

    def test_visit_text_substitutes_attributes(self) -> None:
        doc = Document()
        doc.attributes = {"lang": "Python"}
        p = Paragraph(inlines=[Text("Language: {lang}")])
        doc.blocks.append(p)

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        assert asg["blocks"][0]["inlines"][0]["value"] == "Language: Python"

    def test_visit_attributes_substitutes_in_values(self) -> None:

        doc = Document()
        doc.attributes = {"ver": "2.0"}
        # Put an Attributes node (grouped attribute entries) with a substitutable value
        attrs_node = Attributes({"myattr": {"value": "Version {ver}"}})
        doc.blocks.append(attrs_node)

        resolver = SemanticResolver()
        resolver.resolve(doc)
        # The resolver should substitute without error


# ---------------------------------------------------------------------------
# SemanticResolver: AttributeEntry grouping in generic_visit
# ---------------------------------------------------------------------------


class TestAttributeEntryGrouping:
    def test_consecutive_attribute_entries_grouped(self) -> None:
        """Multiple consecutive attribute_entry nodes should be grouped into Attributes."""
        doc = Document()
        doc.blocks.append(AttributeEntry("key1", "val1"))
        doc.blocks.append(AttributeEntry("key2", "val2"))
        doc.blocks.append(Paragraph(inlines=[Text("text")]))

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        names = [b["name"] for b in asg["blocks"]]
        assert "attributes" in names
        assert "paragraph" in names
        assert "attribute_entry" not in names

    def test_non_consecutive_entries_create_separate_groups(self) -> None:
        doc = Document()
        doc.blocks.append(AttributeEntry("a", "1"))
        doc.blocks.append(Paragraph(inlines=[Text("between")]))
        doc.blocks.append(AttributeEntry("b", "2"))

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        blocks = asg["blocks"]
        names = [b["name"] for b in blocks]
        assert names.count("attributes") == 2
        assert "paragraph" in names


# ---------------------------------------------------------------------------
# SemanticResolver: constructor fallback for current_file_id
# ---------------------------------------------------------------------------


class TestResolverCurrentFileId:
    def test_default_file_id_is_root(self) -> None:
        resolver = SemanticResolver()
        assert resolver.current_file_id == "root"

    def test_file_id_ignores_doc_id(self) -> None:
        doc = Document()
        doc.id = "my-doc"
        resolver = SemanticResolver()
        resolver.resolve(doc)
        assert resolver.current_file_id == "root"

    def test_explicit_file_id_overrides(self) -> None:
        resolver = SemanticResolver(current_file_id="explicit.adoc")
        assert resolver.current_file_id == "explicit.adoc"

    def test_empty_string_file_id_preserved(self) -> None:
        resolver_no_doc = SemanticResolver(current_file_id="")
        assert resolver_no_doc.current_file_id == ""

        doc = Document()
        doc.id = "my-doc"
        resolver_with_doc = SemanticResolver(current_file_id="")
        assert resolver_with_doc.current_file_id == ""


# ---------------------------------------------------------------------------
# Integration tests relocated from test_integration.py / test_workspace_builder.py
# These require parse_ast so they stay marked unit=False; they live here
# because their subject matter is the resolver/workspace layer.
# ---------------------------------------------------------------------------


class TestResolverIntegration(unittest.TestCase):
    pytestmark = pytest.mark.integration
    """Pipeline-level tests for SemanticResolver — parse then resolve."""

    def test_attribute_entry_consumed_into_asg(self):
        """parse + resolve: attribute_entry nodes are consumed; ASG gains an 'attributes' block."""
        from asciidoctrine.lark_parser import parse_ast

        source = ":my-attr: my-value\n\nThis is a paragraph.\n"
        ast = parse_ast(source)

        ast_block_names = [b["name"] for b in serialize_to_asg(ast).get("blocks", [])]
        self.assertIn("attribute_entry", ast_block_names)

        asg = serialize_to_asg(SemanticResolver().resolve(ast))
        asg_block_names = [b["name"] for b in asg.get("blocks", [])]
        self.assertNotIn("attribute_entry", asg_block_names)
        self.assertIn("attributes", asg_block_names)
        self.assertIn("paragraph", asg_block_names)

        attr_block = next(b for b in asg["blocks"] if b["name"] == "attributes")
        self.assertIn("my-attr", attr_block["attributes"])
        self.assertEqual(attr_block["attributes"]["my-attr"]["value"], "my-value")
        self.assertIn("location", attr_block["attributes"]["my-attr"])


class TestWorkspaceBuilderIntegration(unittest.TestCase):
    pytestmark = pytest.mark.integration
    """End-to-end WorkspaceBuilder tests requiring real files on disk."""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        Path(self.tmp_dir, "subdir").mkdir(parents=True, exist_ok=True)
        with open(os.path.join(self.tmp_dir, "doc1.adoc"), "w") as f:
            f.write("= Document One\n:id: doc1\n\n[[intro]]\n== Intro\n")
        with open(os.path.join(self.tmp_dir, "subdir", "doc2.adoc"), "w") as f:
            f.write("= Document Two\n\nRefer to <<../doc1.adoc#intro,link>>\n")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir)

    def test_cross_file_xref_resolution(self):
        """WorkspaceBuilder resolves cross-file xrefs with correct strategy and targets."""
        builder = WorkspaceBuilder(self.tmp_dir)
        docs = builder.build()

        self.assertIn("doc1.adoc", docs)
        self.assertIn("subdir/doc2.adoc", docs)

        doc2_asg = serialize_to_asg(docs["subdir/doc2.adoc"])
        ref = doc2_asg["blocks"][0]["inlines"][1]  # <<../doc1.adoc#intro>>
        self.assertEqual(ref["resolved_strategy"], "cross_file")
        self.assertEqual(ref["resolved_file_target"], "doc1.adoc")
        self.assertEqual(ref["resolved_anchor_target"], "intro")


# ---------------------------------------------------------------------------
# Resolver gap coverage — additional unit tests
# ---------------------------------------------------------------------------


class TestResolverGenericVisitBranches:
    """Covers generic_visit branches not hit by existing tests."""

    def test_all_positional_attributes_cleared(self):
        """When every attribute is a positional/digit key, node.attributes becomes {}."""
        doc = Document()
        p = Paragraph(inlines=[Text("text")])
        # Mix of digit and "positional" keys — both are stripped
        p.attributes = {"1": "python", "positional": "source"}
        doc.blocks.append(p)
        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))
        # After resolving, the paragraph's attributes should be empty
        para = asg["blocks"][0]
        assert para.get("attributes", {}) == {}

    def test_mixed_attributes_positional_stripped(self):
        """Non-positional keys survive; positional/digit keys are removed."""
        doc = Document()
        p = Paragraph(inlines=[Text("text")])
        p.attributes = {"id": "my-id", "positional": "source", "1": "python"}
        doc.blocks.append(p)
        asg = serialize_to_asg(SemanticResolver().resolve(doc))
        para = asg["blocks"][0]
        # 'id' survives; positional and '1' do not
        assert "id" in para.get("attributes", {})
        assert "positional" not in para.get("attributes", {})
        assert "1" not in para.get("attributes", {})


class TestResolverFootnotePaths:
    """Covers footnote handling branches in visit_ref."""

    def _make_resolver(self) -> SemanticResolver:
        return SemanticResolver()

    def test_auto_numbered_footnote_no_target(self):
        """footnote:[text] — auto-numbered, no custom id."""
        resolver = self._make_resolver()
        ref = Ref(variant="footnote", target="")
        ref.inlines = [Text("note text")]
        result = resolver.visit_ref(ref)
        assert result.index == 1
        assert len(resolver.footnotes) == 1
        assert resolver.footnotes[0].text == "note text"
        assert resolver.footnotes[0].id is None

    def test_footnoteref_first_definition_with_inlines(self):
        """footnoteref:[id,text] — first time seen, defines the footnote."""
        resolver = self._make_resolver()
        ref = Ref(variant="footnote", target="fn1")
        ref.inlines = [Text("footnote body")]
        result = resolver.visit_ref(ref)
        assert result.index == 1
        assert "fn1" in resolver.footnote_registry.by_id
        assert resolver.footnote_registry.by_id["fn1"].text == "footnote body"

    def test_footnoteref_second_definition_updates_inlines(self):
        """footnoteref:[id,text] called twice — second call updates text if first had no inlines."""
        resolver = self._make_resolver()
        # First: define a placeholder with empty inlines
        resolver.footnote_registry.counter = 1
        resolver.footnote_registry.by_id["fn2"] = FootnoteEntry(
            id="fn2", index=1, inlines=[]
        )
        resolver.footnote_registry.footnotes.append(
            resolver.footnote_registry.by_id["fn2"]
        )

        # Second: call with inlines — should update the existing entry (lines 354-358)
        ref2 = Ref(variant="footnote", target="fn2")
        ref2.inlines = [Text("filled in later")]
        result = resolver.visit_ref(ref2)
        assert result.index == 1  # reuses existing index
        assert resolver.footnote_registry.by_id["fn2"].text == "filled in later"

    def test_footnoteref_back_reference_existing_id(self):
        """footnoteref:[id] with no inlines, id already registered — back-reference."""
        resolver = self._make_resolver()
        resolver.footnote_registry.counter = 1
        resolver.footnote_registry.by_id["fn3"] = FootnoteEntry(
            id="fn3", index=1, inlines=[Text("original")]
        )
        ref = Ref(variant="footnote", target="fn3")
        ref.inlines = []  # no inlines = back-reference
        result = resolver.visit_ref(ref)
        assert result.index == 1  # reuses existing

    def test_footnoteref_back_reference_new_id_creates_placeholder(self):
        """footnoteref:[id] with no inlines and unknown id — creates empty placeholder."""
        resolver = self._make_resolver()
        ref = Ref(variant="footnote", target="new-fn")
        ref.inlines = []
        result = resolver.visit_ref(ref)
        assert result.index == 1
        assert "new-fn" in resolver.footnote_registry.by_id
        assert resolver.footnote_registry.by_id["new-fn"].text == ""

    def test_link_variant_passes_through_generic_visit(self):
        """A Ref with variant='link' (not footnote/xref) hits the generic_visit fallback."""
        doc = Document()
        ref = Ref(variant="link", target="https://example.com")
        ref.inlines = [Text("click here")]
        p = Paragraph(inlines=[ref])
        doc.blocks.append(p)
        asg = serialize_to_asg(SemanticResolver().resolve(doc))
        # Should survive resolution without error
        inline = asg["blocks"][0]["inlines"][0]
        assert inline["name"] == "ref"
        assert inline["variant"] == "link"


class TestResolverXrefTiers:
    """Covers the 3-tier xref resolution paths."""

    def _catalog_with(self, entries: dict) -> "WorkspaceCatalog":
        cat = WorkspaceCatalog()
        for fqid, node in entries.items():
            cat.by_fqid[fqid] = node
            local = fqid.split("#", 1)[1] if "#" in fqid else fqid
            cat.by_local_id.setdefault(local, []).append(fqid.split("#")[0])
        return cat

    def test_xref_tier2_local_file_implicit_match(self):
        """Tier 2: <<anchor>> resolved via current_file_id#anchor in catalog."""
        from asciidoctrine.nodes import Section, Title

        anchor_node = Section(level=1, title=Title(inlines=[Text("S")]))
        anchor_node.id = "intro"
        catalog = self._catalog_with({"doc.adoc#intro": anchor_node})

        doc = Document()
        ref = Ref(variant="xref", target="intro")
        ref.inlines = []
        p = Paragraph(inlines=[ref])
        doc.blocks.append(p)

        resolver = SemanticResolver(catalog=catalog, current_file_id="doc.adoc")
        result = resolver.visit_ref(ref)
        assert result.resolved_strategy == "same_file"
        assert result.resolved_file_target == "doc.adoc"

    def test_xref_tier3_global_lookup(self):
        """Tier 3: <<anchor>> found uniquely in global by_local_id catalog."""
        from asciidoctrine.nodes import Section, Title

        anchor_node = Section(level=1, title=Title(inlines=[Text("G")]))
        catalog = WorkspaceCatalog()
        catalog.by_fqid["other.adoc#global-id"] = anchor_node
        catalog.by_local_id["global-id"] = ["other.adoc"]

        doc = Document()
        ref = Ref(variant="xref", target="global-id")
        ref.inlines = []
        p = Paragraph(inlines=[ref])
        doc.blocks.append(p)

        resolver = SemanticResolver(catalog=catalog, current_file_id="main.adoc")
        result = resolver.visit_ref(ref)
        assert result.resolved_strategy == "cross_file"
        assert result.resolved_file_target == "other.adoc"


class TestTableResolution:
    """Test suite for Table columns resolution in SemanticResolver."""

    def test_table_node_to_dict_columns(self):
        """serialize_to_asg(Table) includes columns when set, omits when None."""
        table_no_cols = Table(
            rows=[TableRow(cells=[TableCell(blocks=[Paragraph(inlines=[Text("A")])])])]
        )
        assert table_no_cols.columns is None
        assert "columns" not in serialize_to_asg(table_no_cols)

        cols_specs = [
            ColumnSpec(
                index=0,
                width="50%",
                halign="left",
                valign="top",
                style="default",
            ),
            ColumnSpec(
                index=1,
                width="50%",
                halign="right",
                valign="middle",
                style="strong",
            ),
        ]
        cols_data = [
            {
                "index": 0,
                "width": "50%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
            {
                "index": 1,
                "width": "50%",
                "halign": "right",
                "valign": "middle",
                "style": "strong",
            },
        ]
        table_with_cols = Table(
            rows=[TableRow(cells=[TableCell(blocks=[Paragraph(inlines=[Text("A")])])])],
            columns=cols_specs,
        )
        assert table_with_cols.columns == cols_specs
        asg_dict = serialize_to_asg(table_with_cols)
        assert "columns" in asg_dict
        assert asg_dict["columns"] == cols_data

    def test_table_resolution_with_cols_dsl(self):
        """Resolver parses cols DSL and sets columns on Table while preserving attributes['cols']."""
        table = Table(
            rows=[
                TableRow(
                    cells=[
                        TableCell(blocks=[Paragraph(inlines=[Text("1")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("2")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("3")])]),
                    ]
                )
            ]
        )
        table.attributes = {"cols": "1,3,>1s"}

        doc = Document()
        doc.blocks.append(table)

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        table_asg = asg["blocks"][0]
        assert table_asg["name"] == "table"
        assert "columns" in table_asg
        assert table_asg["columns"] == [
            {
                "index": 0,
                "width": "20%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
            {
                "index": 1,
                "width": "60%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
            {
                "index": 2,
                "width": "20%",
                "halign": "right",
                "valign": "top",
                "style": "strong",
            },
        ]
        assert "attributes" in table_asg
        assert table_asg["attributes"]["cols"] == "1,3,>1s"

    def test_table_resolution_fallback_col_count_from_rows(self):
        """Resolver calculates fallback column count from rows when cols attribute is missing."""
        table = Table(
            rows=[
                TableRow(
                    cells=[
                        TableCell(blocks=[Paragraph(inlines=[Text("A")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("B")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("C")])]),
                    ]
                ),
                TableRow(
                    cells=[
                        TableCell(blocks=[Paragraph(inlines=[Text("1")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("2")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("3")])]),
                    ]
                ),
            ]
        )

        doc = Document()
        doc.blocks.append(table)

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        table_asg = asg["blocks"][0]
        assert "columns" in table_asg
        assert table_asg["columns"] == [
            {
                "index": 0,
                "width": "33.3333%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
            {
                "index": 1,
                "width": "33.3333%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
            {
                "index": 2,
                "width": "33.3333%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
        ]
        assert "attributes" not in table_asg or "cols" not in table_asg.get(
            "attributes", {}
        )

    def test_table_resolution_fallback_with_colspan(self):
        """Fallback column count takes cell colspan into account."""
        cell1 = TableCell(blocks=[Paragraph(inlines=[Text("Span")])])
        cell1.colspan = 2
        cell2 = TableCell(blocks=[Paragraph(inlines=[Text("Single")])])
        cell2.colspan = 1

        table = Table(rows=[TableRow(cells=[cell1, cell2])])

        doc = Document()
        doc.blocks.append(table)

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        table_asg = asg["blocks"][0]
        assert len(table_asg["columns"]) == 3
        for col in table_asg["columns"]:
            assert col["width"] == "33.3333%"

    def test_table_resolution_empty_table(self):
        """Empty table resolves to empty columns list."""
        table = Table()

        doc = Document()
        doc.blocks.append(table)

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        table_asg = asg["blocks"][0]
        assert "columns" in table_asg
        assert table_asg["columns"] == []

    def test_table_resolution_attribute_substitution_in_cols(self):
        """Resolver performs attribute substitution on cols attribute string."""
        table = Table(
            rows=[
                TableRow(
                    cells=[
                        TableCell(blocks=[Paragraph(inlines=[Text("A")])]),
                        TableCell(blocks=[Paragraph(inlines=[Text("B")])]),
                    ]
                )
            ]
        )
        table.attributes = {"cols": "{custom_cols}"}

        doc = Document()
        doc.attributes = {"custom_cols": "2,1"}
        doc.blocks.append(table)

        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        table_asg = asg["blocks"][0]
        assert table_asg["columns"] == [
            {
                "index": 0,
                "width": "66.6667%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
            {
                "index": 1,
                "width": "33.3333%",
                "halign": "left",
                "valign": "top",
                "style": "default",
            },
        ]

    def test_table_resolution_integration_from_parser(self):
        """End-to-end integration: parse AsciiDoc table syntax and resolve into ASG."""
        from asciidoctrine.lark_parser import parse_ast

        content = """[cols="2*^.<20%s,>60%"]
|===
| Header 1 | Header 2 | Header 3
| Cell 1 | Cell 2 | Cell 3
|===
"""
        doc = parse_ast(content)
        resolver = SemanticResolver()
        asg = serialize_to_asg(resolver.resolve(doc))

        table_asg = asg["blocks"][0]
        assert table_asg["name"] == "table"
        assert table_asg["attributes"]["cols"] == "2*^.<20%s,>60%"
        assert table_asg["columns"] == [
            {
                "index": 0,
                "width": "20%",
                "halign": "center",
                "valign": "top",
                "style": "strong",
            },
            {
                "index": 1,
                "width": "20%",
                "halign": "center",
                "valign": "top",
                "style": "strong",
            },
            {
                "index": 2,
                "width": "60%",
                "halign": "right",
                "valign": "top",
                "style": "default",
            },
        ]


def test_resolver_escaped_xref_macro_does_not_fail_resolution():
    """An escaped inline macro (e.g. \\xref:...) emits literal text and is never
    evaluated as an active cross-reference against the workspace catalog (#124, #113)."""
    from asciidoctrine.lark_parser import parse_ast

    source = (
        "= Document Title\n\n"
        "Here is an example: \\xref:nonexistent-chapter.adoc#missing[Chapter 2]\n\n"
        "And in monospace: `\\xref:another-missing.adoc[Another]`\n"
    )
    doc = parse_ast(source)
    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))
    assert asg is not None
    p1 = asg["blocks"][0]
    combined_p1 = "".join(
        n.get("value", "") for n in p1["inlines"] if n.get("name") == "text"
    )
    assert "xref:nonexistent-chapter.adoc#missing[Chapter 2]" in combined_p1
    assert "\\xref" not in combined_p1


# ---------------------------------------------------------------------------
# ASGResolver.resolve() & resolve() convenience function
# ---------------------------------------------------------------------------


class TestResolveToAst:
    def test_round_trip_parse_and_resolve(self) -> None:
        """parse_ast(src) -> resolve(doc, in_place=True) mutates Document; in_place=False returns copy."""
        from asciidoctrine import resolve
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import Document, Paragraph, Section

        source = (
            ":my-attr: world\n"
            ":my-role: highlight\n\n"
            "== Section Title\n\n"
            "[.lead]\n"
            "Hello {my-attr}!\n"
        )
        doc = parse_ast(source)
        pure_doc = resolve(doc)
        assert isinstance(pure_doc, Document)
        assert pure_doc is not doc

        resolved_doc = resolve(doc, in_place=True)

        assert isinstance(resolved_doc, Document)
        assert resolved_doc is doc
        assert resolved_doc.attributes.get("my-attr") == "world"
        assert resolved_doc.attributes.get("my-role") == "highlight"

        # AST structure preserved as typed nodes
        assert len(resolved_doc.blocks) >= 1
        sec = next(b for b in resolved_doc.blocks if isinstance(b, Section))
        assert sec.title is not None
        p = next(b for b in sec.blocks if isinstance(b, Paragraph))
        assert p.attributes.get("role") == "lead"
        text_content = "".join(t.value for t in p.inlines if hasattr(t, "value"))
        assert text_content == "Hello world!"

    def test_resolve_removes_comments_and_attribute_entries(self) -> None:
        """resolve removes comment and attribute_entry blocks while leaving paragraphs/sections as AST nodes."""
        from asciidoctrine import resolve
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import Paragraph, Section

        source = (
            ":attr1: value1\n"
            "// A comment line\n\n"
            "== Heading\n\n"
            "// Another comment\n"
            ":attr2: value2\n\n"
            "Paragraph text.\n"
        )
        doc = parse_ast(source)

        # Before resolve: attribute_entry and comment are present
        block_names_before = [b.name for b in doc.blocks]
        assert (
            "attribute_entry" in block_names_before or "comment" in block_names_before
        )

        resolved_doc = resolve(doc)

        # Collect all block names across the document recursively
        all_blocks = list(resolved_doc.blocks)
        for b in resolved_doc.blocks:
            for coll in b.get_child_collections().values():
                all_blocks.extend(coll)

        names = [b.name for b in all_blocks]
        assert "comment" not in names
        assert "attribute_entry" not in names
        assert "paragraph" in names
        # Structural nodes are typed AST nodes, not dicts
        for b in all_blocks:
            assert not isinstance(b, dict)
        assert any(isinstance(b, Section) for b in all_blocks)
        assert any(isinstance(b, Paragraph) for b in all_blocks)

    def test_semantic_resolver_resolve_in_place_no_arg_constructor(self) -> None:
        """SemanticResolver().resolve(doc, in_place=True) can be called with default constructor."""
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import Document, Paragraph

        source = ":key: resolved_value\n\nSome {key} text.\n"
        doc = parse_ast(source)

        resolver = SemanticResolver()
        result = resolver.resolve(doc, in_place=True)

        assert isinstance(result, Document)
        assert result is doc
        assert result.attributes["key"] == "resolved_value"
        p = next(b for b in result.blocks if isinstance(b, Paragraph))
        text_vals = [t.value for t in p.inlines if hasattr(t, "value")]
        assert "Some resolved_value text." in "".join(text_vals)

    def test_resolve_resolves_footnotes(self) -> None:
        """resolve correctly indexes footnotes in AST."""
        from asciidoctrine import resolve
        from asciidoctrine.lark_parser import parse_ast

        source = (
            "First note.footnote:[First note text]\n\n"
            "Second note.footnote:[Second note text]\n"
        )
        doc = parse_ast(source)
        resolved = resolve(doc)

        assert len(resolved.footnotes) == 2
        assert resolved.footnotes[0].index == 1
        assert resolved.footnotes[1].index == 2

    def test_resolve_indexes_references_and_resolves_xref(self) -> None:
        """resolve indexes references and resolves internal cross-references."""
        from asciidoctrine import resolve
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import Paragraph, Ref, Section

        source = "[#intro]\n== Introduction\n\nSee <<intro>> for details.\n"
        doc = parse_ast(source)
        resolved = resolve(doc)

        sec = next(b for b in resolved.blocks if isinstance(b, Section))
        p = next(b for b in sec.blocks if isinstance(b, Paragraph))
        ref = next(i for i in p.inlines if isinstance(i, Ref))

        assert ref.resolved_strategy == "same_file"
        assert ref.target_node_instance is sec
        assert ref.resolved_anchor_target == "intro"

    def test_resolve_macro_target_substitution(self) -> None:
        """resolve substitutes attribute references in block macro targets."""
        from asciidoctrine import resolve
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import Image

        source = ":imagesdir: assets/images\n\nimage::{imagesdir}/photo.png[Alt text]\n"
        doc = parse_ast(source)
        resolved = resolve(doc)

        img = next(b for b in resolved.blocks if isinstance(b, Image))
        assert img.target == "assets/images/photo.png"

    def test_resolve_identity_across_modules(self) -> None:
        """asciidoctrine.resolve is imported directly from asciidoctrine.resolver."""
        import asciidoctrine
        import asciidoctrine.resolver

        assert asciidoctrine.resolve is asciidoctrine.resolver.resolve
        assert not hasattr(asciidoctrine, "resolve_to_ast")
        assert not hasattr(asciidoctrine.resolver, "resolve_to_ast")

    def test_resolver_preserves_indexterms_asg(self) -> None:
        """serialize_to_asg(SemanticResolver().resolve()) preserves IndexTerm inline nodes in ASG dictionary output."""
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.resolver import SemanticResolver

        source = (
            "Paragraph with indexterm:[term1, term2, term3] macro, "
            "((visible term)) flow double, and (((tri1, tri2))) flow triple.\n"
        )
        doc = parse_ast(source)
        resolver = SemanticResolver()
        resolved = serialize_to_asg(resolver.resolve(doc))

        inlines = resolved["blocks"][0]["inlines"]
        idx_nodes = [i for i in inlines if i.get("name") == "indexterm"]
        assert len(idx_nodes) == 3

        # 1. Macro form
        assert idx_nodes[0]["variant"] == "macro"
        assert idx_nodes[0]["primary"] == "term1"
        assert idx_nodes[0]["secondary"] == "term2"
        assert idx_nodes[0]["tertiary"] == "term3"
        assert idx_nodes[0]["visible"] is False

        # 2. Flow double
        assert idx_nodes[1]["variant"] == "flow_double"
        assert idx_nodes[1]["primary"] == "visible term"
        assert idx_nodes[1]["visible"] is True

        # 3. Flow triple
        assert idx_nodes[2]["variant"] == "flow_triple"
        assert idx_nodes[2]["primary"] == "tri1"
        assert idx_nodes[2]["secondary"] == "tri2"
        assert idx_nodes[2]["visible"] is False

    def test_resolver_preserves_indexterms_ast(self) -> None:
        """resolve() preserves typed IndexTerm AST nodes."""
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import IndexTerm, Paragraph
        from asciidoctrine.resolver import resolve

        source = "Text with indexterm:[alpha, beta] and ((gamma)).\n"
        doc = parse_ast(source)
        resolved = resolve(doc)

        p = next(b for b in resolved.blocks if isinstance(b, Paragraph))
        idx_nodes = [i for i in p.inlines if isinstance(i, IndexTerm)]
        assert len(idx_nodes) == 2
        assert idx_nodes[0].primary == "alpha"
        assert idx_nodes[0].secondary == "beta"
        assert idx_nodes[0].visible is False
        assert idx_nodes[1].primary == "gamma"
        assert idx_nodes[1].visible is True

    def test_resolver_indexterm_attribute_substitution(self) -> None:
        """SemanticResolver and resolve perform attribute substitution on IndexTerm terms."""
        from asciidoctrine.lark_parser import parse_ast
        from asciidoctrine.nodes import IndexTerm, Paragraph
        from asciidoctrine.resolver import SemanticResolver, resolve

        source = (
            ":my_term: SuperFeature\n"
            ":sub_term: DeepDive\n\n"
            "Document with indexterm:[{my_term}, {sub_term}].\n"
        )
        doc = parse_ast(source)

        # AST resolution pass
        resolved_doc = resolve(doc)
        p = next(b for b in resolved_doc.blocks if isinstance(b, Paragraph))
        idx_ast = next(i for i in p.inlines if isinstance(i, IndexTerm))
        assert idx_ast.primary == "SuperFeature"
        assert idx_ast.secondary == "DeepDive"

        # ASG serialization pass
        doc2 = parse_ast(source)
        asg = serialize_to_asg(SemanticResolver().resolve(doc2))
        p_asg = next(b for b in asg["blocks"] if b.get("name") == "paragraph")
        idx_asg = next(i for i in p_asg["inlines"] if i.get("name") == "indexterm")
        assert idx_asg["primary"] == "SuperFeature"
        assert idx_asg["secondary"] == "DeepDive"


# ---------------------------------------------------------------------------
# Phase 1 Task 1.4: resolver.py >= 96% coverage hardening
# ---------------------------------------------------------------------------


def test_resolver_docinfo_loader_error_confined_and_private_footer(tmp_path) -> None:
    from asciidoctrine.loader import MemoryLoader
    from asciidoctrine.nodes import Docinfo, Paragraph, Text
    from asciidoctrine.resolver import SemanticResolver

    # 1. Loader raising exception in safe_read -> returns empty safely
    class FailingLoader(MemoryLoader):
        def is_file(self, path: str) -> bool:
            raise OSError("broken loader")

    doc_err = Document(base_dir="/workspace")
    doc_err.attributes = {"docinfo": "shared"}
    assert resolve_docinfo(doc_err, loader=FailingLoader(base_dir="/workspace")) == (
        "",
        "",
    )

    # 2. Private docinfo-footer file + non-UTF-8 unreadable docinfo.html on disk
    (tmp_path / "docinfo.html").write_bytes(b"\xff\xfe\x00bad")
    (tmp_path / "mydoc-docinfo-footer.html").write_text(
        "<footer>priv</footer>", encoding="utf-8"
    )
    doc_priv = Document(base_dir=str(tmp_path))
    doc_priv.attributes = {"docinfo": "shared,private"}
    doc_priv.id = "mydoc-custom"
    head, foot = resolve_docinfo(doc_priv, current_file_id="mydoc.adoc")
    assert head == ""
    assert foot == "<footer>priv</footer>"

    # 3. resolve keeps current_file_id independent of doc.id, attaches docinfo, and keeps non-str attrs
    doc_dir = tmp_path / "sub"
    doc_dir.mkdir()
    (doc_dir / "docinfo.html").write_text("<head/>", encoding="utf-8")
    para = Paragraph(inlines=[Text("Hi")])
    para.attributes = {"non_str": 42}
    doc_ast = Document(base_dir=str(doc_dir), blocks=[para])
    doc_ast.attributes = {"docinfo": "shared"}
    doc_ast.id = "root-override"
    r = SemanticResolver()
    resolved_doc = r.resolve(doc_ast, in_place=True)
    assert r.current_file_id == "root"
    assert isinstance(resolved_doc.docinfo, Docinfo)
    assert resolved_doc.blocks[0].attributes["non_str"] == 42


def test_resolver_resolve_uses_loader_and_confined_escape(tmp_path) -> None:
    from asciidoctrine.errors import AsciiDocConfinementError
    from asciidoctrine.loader import FsLoader
    from asciidoctrine.resolver import SemanticResolver

    outside = tmp_path / "outside"
    outside.mkdir()
    outside_file = outside / "docinfo.html"
    outside_file.write_text("<escape/>", encoding="utf-8")
    inside = tmp_path / "inside"
    inside.mkdir()

    doc = Document(base_dir=str(inside))
    doc.attributes = {"docinfofiles": str(outside_file)}
    doc.id = "asg-doc-id"
    r = SemanticResolver(loader=FsLoader(base_dir=inside, confined=True))
    with pytest.raises(AsciiDocConfinementError):
        r.resolve(doc)

    doc_missing = Document(base_dir=str(inside))
    doc_missing.attributes = {"docinfofiles": "missing-docinfo.html"}
    doc_missing.id = "asg-doc-id"
    resolved = r.resolve(doc_missing)
    assert r.current_file_id == "root"
    assert resolved.docinfo is None
    assert doc_missing.docinfo is None


def test_workspace_builder_get_file_id_variants(tmp_path) -> None:
    from asciidoctrine.workspace import WorkspaceBuilder

    root = tmp_path / "workspace"
    root.mkdir()
    wb = WorkspaceBuilder(str(root))
    assert wb._get_file_id(wb.workspace_root_str) == "workspace"
    assert wb._get_file_id("/other/place/doc.adoc") == "other/place/doc.adoc"


def test_extracted_modules_warnings_and_table_alignment(tmp_path) -> None:
    import asciidoctrine
    from asciidoctrine import resolver as resolver_mod
    from asciidoctrine.columns import parse_cols
    from asciidoctrine.docinfo import resolve_docinfo
    from asciidoctrine.footnotes import FootnoteRegistry
    from asciidoctrine.lark_parser import parse_ast
    from asciidoctrine.workspace import WorkspaceBuilder, WorkspaceCatalog

    assert "parse_cols" in asciidoctrine.__all__
    assert "resolve_docinfo" not in asciidoctrine.__all__
    assert "FootnoteRegistry" not in asciidoctrine.__all__
    assert "SemanticResolver" in asciidoctrine.__all__
    assert "TableSections" in asciidoctrine.__all__
    assert "Icon" in asciidoctrine.__all__
    assert "PreprocessorWarning" in asciidoctrine.__all__
    assert callable(parse_cols) and callable(resolve_docinfo)
    assert FootnoteRegistry is not None
    assert WorkspaceBuilder is not None and WorkspaceCatalog is not None
    assert not hasattr(resolver_mod, "WorkspaceCatalog")
    assert not hasattr(resolver_mod, "WorkspaceBuilder")

    # 1. SemanticResolver(catalog, current_file_id) positional signature & diagnostic coords (D4, D6)
    cat = WorkspaceCatalog()
    doc = parse_ast("See <<missing-sec>>.\n")
    res = SemanticResolver(cat, "chapter.adoc")
    res.resolve(doc)
    assert len(res.diagnostics) == 1
    w = res.diagnostics[0]
    assert w.code == "unresolved_xref"
    assert w.line == 1
    assert isinstance(w.column, int) and w.column >= 1
    assert w.span is not None

    # 2. Table column alignment propagation onto TableCell.halign / valign (D7)
    tbl_doc = parse_ast('[cols=">.^,<.>"]\n|===\n| A | B\n|===\n')
    resolved_tbl = SemanticResolver().resolve(tbl_doc)
    tbl = resolved_tbl.blocks[0]
    assert isinstance(tbl, Table)
    c0, c1 = tbl.rows[0].cells[0], tbl.rows[0].cells[1]
    assert c0.halign == "right" and c0.valign == "middle"
    assert c1.halign == "left" and c1.valign == "bottom"

    # 3. resolve(doc) does not mutate doc.docinfo on original doc
    (tmp_path / "docinfo.html").write_text("<meta/>", encoding="utf-8")
    d_doc = Document(base_dir=str(tmp_path))
    d_doc.attributes = {"docinfo": "shared"}
    asg = serialize_to_asg(SemanticResolver().resolve(d_doc))
    assert d_doc.docinfo is None
    assert asg["docinfo"]["head_content"] == "<meta/>"


def test_resolve_include_locations_false_and_tck_adapter():
    """Verify serialize_to_asg(..., include_locations=False) and bin/tck-adapter.py."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    from asciidoctrine import parse_ast
    from asciidoctrine.asg_serializer import clean_asg_for_tck

    doc = parse_ast("Hello *world*.\n")
    resolved = SemanticResolver().resolve(doc)
    asg_no_loc = serialize_to_asg(resolved, include_locations=False)
    assert "location" not in asg_no_loc
    assert "location" not in asg_no_loc["blocks"][0]

    cleaned = clean_asg_for_tck(asg_no_loc, include_locations=False)
    assert cleaned["name"] == "document"
    assert "location" not in cleaned

    adapter = Path(__file__).resolve().parent.parent / "bin" / "tck-adapter.py"
    proc = subprocess.run(
        [sys.executable, str(adapter)],
        input=json.dumps({"contents": "Hello *world*.", "type": "block"}),
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, f"tck-adapter.py failed: {proc.stderr}"
    parsed = json.loads(proc.stdout)
    assert parsed["name"] == "document"
    assert "location" not in parsed


def test_macro_handlers_expand_block_and_pass2_inline_extensions() -> None:
    """SemanticResolver(macro_handlers=...) expands custom block and Pass-2 ExtensionInline macros."""
    import asciidoctrine
    from asciidoctrine import (
        ExtensionBlock,
        ExtensionInline,
        MacroHandler,
        Node,
        parse_ast,
    )
    from asciidoctrine.nodes import Paragraph, Text

    assert "MacroHandler" in asciidoctrine.__all__
    assert MacroHandler is not None

    def handle_widget(node: Node, resolver: SemanticResolver) -> ExtensionBlock:
        return ExtensionBlock(
            kind="widget",
            attributes={"target": node.attributes.get("target", "")},
            blocks=[Paragraph([Text(f"Widget: {node.attributes.get('target')}")])],
        )

    def handle_badge(node: Node, resolver: SemanticResolver) -> list[Node]:
        assert isinstance(node, ExtensionInline)
        return [Text(f"[{node.target}]")]

    doc = parse_ast(
        "widget::hero[size=lg]\n\nStatus: badge:v2.0[color=green] ok.\n",
        extra_inline_macros=["badge"],
    )
    resolver = SemanticResolver(
        macro_handlers={"widget": handle_widget, "badge": handle_badge}
    )
    resolved = resolver.resolve(doc)

    assert isinstance(resolved.blocks[0], ExtensionBlock)
    assert resolved.blocks[0].kind == "widget"
    assert resolved.blocks[0].attributes["target"] == "hero"

    para = resolved.blocks[1]
    assert isinstance(para, Paragraph)
    assert para.plain_text == "Status: [v2.0] ok."


def test_resolve_assigns_section_ids_on_standalone_fragment() -> None:
    """resolve() assigns slugged section IDs and rewrites xrefs on non-Document fragments."""
    from asciidoctrine import resolve
    from asciidoctrine.nodes import Paragraph, Ref, Section, Text, Title

    child = Section(
        level=2,
        title=Title(inlines=[Text("Child Part")]),
        blocks=[Paragraph(inlines=[Ref(variant="xref", target="guide.adoc#top")])],
    )
    fragment = Section(
        level=1,
        title=Title(inlines=[Text("Standalone Fragment")]),
        blocks=[child],
    )

    resolved = resolve(
        fragment, in_place=False, assign_section_ids=True, xref_ext=".html"
    )

    assert resolved.id == "_standalone_fragment"
    resolved_child = resolved.blocks[0]
    assert isinstance(resolved_child, Section)
    assert resolved_child.id == "_child_part"
    resolved_ref = resolved_child.find_all(Ref)[0]
    assert resolved_ref.target == "guide.html#top"

    # Caller fragment remains untouched
    assert fragment.id is None
    assert child.id is None
    assert child.find_all(Ref)[0].target == "guide.adoc#top"
