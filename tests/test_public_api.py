import pytest

import asciidoctrine

pytestmark = pytest.mark.unit


def test_top_level_exports_include_parse_inlines():
    """Verify parse_inlines is exported directly from top-level asciidoctrine."""
    assert hasattr(asciidoctrine, "parse_inlines")
    assert callable(asciidoctrine.parse_inlines)
    assert "parse_inlines" in asciidoctrine.__all__


def test_top_level_exports_include_footnote_registry():
    """Verify FootnoteRegistry is exported from top-level asciidoctrine.__all__."""
    from asciidoctrine.footnotes import FootnoteRegistry

    assert "FootnoteRegistry" in asciidoctrine.__all__
    assert getattr(asciidoctrine, "FootnoteRegistry", None) is FootnoteRegistry


def test_top_level_exports_include_cache_utilities():
    """Verify parser caching and entry-point utilities are exported cleanly from top-level asciidoctrine."""
    import asciidoctrine.lark_parser as lp

    assert hasattr(asciidoctrine, "clear_caches")
    assert hasattr(asciidoctrine, "parse")
    assert hasattr(asciidoctrine, "parse_ast")
    assert hasattr(asciidoctrine, "parse_file")
    assert hasattr(asciidoctrine, "parse_ast_file")
    assert "clear_caches" in asciidoctrine.__all__
    assert "parse" in asciidoctrine.__all__
    assert "parse_ast" in asciidoctrine.__all__
    assert "parse_file" in asciidoctrine.__all__
    assert "parse_ast_file" in asciidoctrine.__all__
    assert not hasattr(asciidoctrine, "get_document_parser")
    assert not hasattr(asciidoctrine, "get_inline_parser")
    assert hasattr(lp, "_get_document_parser")
    assert hasattr(lp, "_get_inline_parser")


def test_parse_inlines_top_level_execution():
    """Verify parse_inlines executes cleanly via top-level import."""
    nodes = asciidoctrine.parse_inlines("*strong* and _emphasis_")
    assert len(nodes) >= 2
    assert any(getattr(n, "variant", None) == "strong" for n in nodes)


def test_parse_matches_manual_resolve():
    """Verify parse matches parse_ast + SemanticResolver().resolve."""
    from asciidoctrine.resolver import SemanticResolver

    source = "= Title\n:k: val\n\n{k} *bold*.\n"
    expected = asciidoctrine.serialize_to_asg(
        SemanticResolver().resolve(asciidoctrine.parse_ast(source)),
        include_locations=False,
    )
    actual = asciidoctrine.serialize_to_asg(
        asciidoctrine.parse(source),
        include_locations=False,
    )
    assert actual == expected


def test_document_is_pure_data_and_resolver_accepts_loader():
    """Verify Document has no loader attribute and SemanticResolver accepts a FileProvider."""
    from asciidoctrine.loader import MemoryLoader
    from asciidoctrine.nodes import Document
    from asciidoctrine.resolver import SemanticResolver

    doc = Document()
    assert not hasattr(doc, "loader")

    loader = MemoryLoader({"a": "b"})
    resolver = SemanticResolver(loader=loader)
    assert resolver.loader is loader


def test_nodes_all_exports_every_concrete_node_class():
    """Verify asciidoctrine.nodes.__all__ explicitly exports every Node subclass."""
    import inspect

    import asciidoctrine.nodes as nodes_mod

    assert hasattr(nodes_mod, "__all__")
    exported = set(nodes_mod.__all__)
    defined_classes = {
        name
        for name, obj in inspect.getmembers(nodes_mod, inspect.isclass)
        if obj.__module__ == "asciidoctrine.nodes" and not name.startswith("_")
    }
    missing = defined_classes - exported
    assert not missing, f"Missing from asciidoctrine.nodes.__all__: {sorted(missing)}"
