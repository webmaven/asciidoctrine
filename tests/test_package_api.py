"""
Unit tests for the asciidoctrine public package API (__init__.py).

Verifies that all symbols in __all__ are importable from the package root,
that __version__ exists and is a valid string, and that the most
commonly-used public functions work end-to-end from the top-level import.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.unit


class TestPackageImports:
    """All symbols in __all__ must be importable from the package root."""

    def test_parse_ast_importable(self) -> None:
        from asciidoctrine import parse_ast  # noqa: F401

        assert callable(parse_ast)

    def test_parse_inlines_importable(self) -> None:
        from asciidoctrine import parse_inlines  # noqa: F401

        assert callable(parse_inlines)

    def test_ascii_doc_syntax_error_importable(self) -> None:
        from asciidoctrine import AsciiDocSyntaxError  # noqa: F401

        assert issubclass(AsciiDocSyntaxError, Exception)

    def test_serialize_to_asciidoc_importable(self) -> None:
        from asciidoctrine import serialize_to_asciidoc  # noqa: F401

        assert callable(serialize_to_asciidoc)

    def test_serialize_to_asg_importable(self) -> None:
        from asciidoctrine import serialize_to_asg  # noqa: F401

        assert callable(serialize_to_asg)

    def test_parse_importable(self) -> None:
        from asciidoctrine import parse  # noqa: F401

        assert callable(parse)

    def test_node_importable(self) -> None:
        from asciidoctrine import Node  # noqa: F401

        assert Node is not None

    def test_block_node_importable(self) -> None:
        from asciidoctrine import BlockNode  # noqa: F401

        assert BlockNode is not None

    def test_inline_node_importable(self) -> None:
        from asciidoctrine import InlineNode  # noqa: F401

        assert InlineNode is not None

    def test_document_importable(self) -> None:
        from asciidoctrine import Document  # noqa: F401

        assert Document is not None

    def test_extension_block_importable(self) -> None:
        from asciidoctrine import ExtensionBlock  # noqa: F401

        assert ExtensionBlock is not None

    def test_inline_image_importable(self) -> None:
        from asciidoctrine import InlineImage  # noqa: F401

        assert InlineImage is not None

    def test_source_span_importable(self) -> None:
        from asciidoctrine import SourceSpan  # noqa: F401

        assert SourceSpan is not None

    def test_column_spec_importable(self) -> None:
        from asciidoctrine import ColumnSpec  # noqa: F401

        assert ColumnSpec is not None

    def test_footnote_entry_importable(self) -> None:
        from asciidoctrine import FootnoteEntry  # noqa: F401

        assert FootnoteEntry is not None

    def test_node_visitor_importable(self) -> None:
        from asciidoctrine import NodeVisitor  # noqa: F401

        assert NodeVisitor is not None

    def test_node_transformer_importable(self) -> None:
        from asciidoctrine import NodeTransformer  # noqa: F401

        assert NodeTransformer is not None

    def test_semantic_resolver_importable(self) -> None:
        from asciidoctrine import SemanticResolver  # noqa: F401

        assert SemanticResolver is not None

    def test_icon_importable(self) -> None:
        from asciidoctrine import Icon  # noqa: F401

        assert Icon is not None

    def test_table_sections_importable(self) -> None:
        from asciidoctrine import TableSections  # noqa: F401

        assert TableSections is not None

    def test_preprocessor_warning_importable(self) -> None:
        from asciidoctrine import PreprocessorWarning  # noqa: F401

        assert issubclass(PreprocessorWarning, Warning)

    def test_workspace_catalog_importable(self) -> None:
        from asciidoctrine import WorkspaceCatalog  # noqa: F401

        assert WorkspaceCatalog is not None

    def test_workspace_builder_importable(self) -> None:
        from asciidoctrine import WorkspaceBuilder  # noqa: F401

        assert WorkspaceBuilder is not None


class TestPackageMetadata:
    def test_version_exists(self) -> None:
        import asciidoctrine

        assert hasattr(asciidoctrine, "__version__")

    def test_zero_shim_exports_and_canonical_modules(self) -> None:
        import asciidoctrine
        from asciidoctrine import lark_parser
        from asciidoctrine.auditor import ASTSyntaxAuditor
        from asciidoctrine.errors import AsciiDocSyntaxError
        from asciidoctrine.grammar import DEFAULT_GRAMMAR, build_uri_terminal
        from asciidoctrine.list_continuations import resolve_list_continuations
        from asciidoctrine.transformers import AsciiDocTransformer

        assert not hasattr(asciidoctrine, "loads")
        assert not hasattr(asciidoctrine, "dumps")
        assert "loads" not in asciidoctrine.__all__
        assert "dumps" not in asciidoctrine.__all__
        for removed in (
            "ASGResolver",
            "Section",
            "Paragraph",
            "Text",
            "Docinfo",
            "extract_plain_text",
            "get_document_title",
            "partition_table_rows",
            "resolve_docinfo",
        ):
            assert not hasattr(asciidoctrine, removed)
            assert removed not in asciidoctrine.__all__
        assert "parse_cols" in asciidoctrine.__all__
        assert "FootnoteRegistry" in asciidoctrine.__all__

        assert not hasattr(lark_parser, "AsciiDocSyntaxError")
        assert not hasattr(lark_parser, "ASTSyntaxAuditor")
        assert not hasattr(lark_parser, "resolve_list_continuations")
        assert not hasattr(lark_parser, "AsciiDocTransformer")

        assert issubclass(AsciiDocSyntaxError, Exception)
        assert callable(build_uri_terminal)
        assert isinstance(DEFAULT_GRAMMAR, str)
        assert ASTSyntaxAuditor is not None
        assert callable(resolve_list_continuations)
        assert AsciiDocTransformer is not None

        doc = asciidoctrine.parse_ast("= Title\n\nBody.\n")
        assert doc.name == "document"

    def test_version_is_string(self) -> None:
        import asciidoctrine

        assert isinstance(asciidoctrine.__version__, str)

    def test_version_not_empty(self) -> None:
        import asciidoctrine

        assert len(asciidoctrine.__version__) > 0

    def test_all_defined(self) -> None:
        import asciidoctrine

        assert hasattr(asciidoctrine, "__all__")
        assert isinstance(asciidoctrine.__all__, list)

    def test_all_symbols_importable(self) -> None:
        """Every name in __all__ must be a real attribute on the module."""
        import asciidoctrine

        for name in asciidoctrine.__all__:
            assert hasattr(asciidoctrine, name), (
                f"__all__ contains {name!r} but it is not importable"
            )


class TestPackageEndToEnd:
    """Light end-to-end smoke tests exercising the public API."""

    def test_parse_ast_returns_document(self) -> None:
        from asciidoctrine import Document, parse_ast

        doc = parse_ast("= Hello\n\nWorld.")
        assert isinstance(doc, Document)

    def test_semantic_resolver_round_trip(self) -> None:
        from asciidoctrine import SemanticResolver, parse_ast, serialize_to_asg

        doc = parse_ast("= Title\n\nParagraph text.")
        resolver = SemanticResolver()
        resolved = resolver.resolve(doc)
        asg = serialize_to_asg(resolved)
        assert asg["name"] == "document"

    def test_serialize_to_asciidoc_round_trip(self) -> None:
        from asciidoctrine import parse_ast, serialize_to_asciidoc

        src = "= Simple\n\nA paragraph.\n"
        doc = parse_ast(src)
        out = serialize_to_asciidoc(doc)
        assert isinstance(out, str)
        assert len(out) > 0

    def test_workspace_catalog_basic(self) -> None:
        from asciidoctrine import WorkspaceCatalog, parse_ast

        catalog = WorkspaceCatalog()
        doc = parse_ast("= Doc\n\nContent.")
        catalog.index_document("doc.adoc", doc)
        assert "doc.adoc#" in catalog.by_fqid
