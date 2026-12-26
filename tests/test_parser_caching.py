import pytest

from asciidoctrine.lark_parser import (
    _get_document_parser,
    _get_inline_parser,
    clear_caches,
    parse_ast,
)

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def clean_cache():
    clear_caches()
    yield
    clear_caches()


def test_get_document_parser_returns_same_instance():
    """Verify _get_document_parser caches and returns identical Lark instances."""
    parser1 = _get_document_parser()
    parser2 = _get_document_parser()
    assert parser1 is parser2


def test_get_inline_parser_returns_same_instance():
    """Verify _get_inline_parser caches and returns identical Lark instances."""
    parser1 = _get_inline_parser()
    parser2 = _get_inline_parser()
    assert parser1 is parser2


def test_clear_caches_creates_fresh_instances():
    """Verify clear_caches clears internal parser dictionaries."""
    parser1 = _get_document_parser()
    clear_caches()
    parser2 = _get_document_parser()
    assert parser1 is not parser2


def test_custom_schemes_cache_separately():
    """Verify Pass-2 inline parser caches custom schemes separately while Pass-1 document parser is shared."""
    doc_parser1 = _get_document_parser()
    doc_parser2 = _get_document_parser()
    assert doc_parser1 is doc_parser2

    inline_default = _get_inline_parser()
    inline_custom = _get_inline_parser(
        extra_authority_schemes=("custom",),
        extra_opaque_schemes=("isbn",),
    )
    assert inline_default is not inline_custom

    # Calling with identical custom schemes returns the cached custom inline parser
    inline_custom_repeat = _get_inline_parser(
        extra_authority_schemes=("custom",),
        extra_opaque_schemes=("isbn",),
    )
    assert inline_custom is inline_custom_repeat


def test_get_engine_digest_cached_and_cleared_by_clear_caches(monkeypatch):
    """Verify get_engine_digest() caches DEFAULT_GRAMMAR and clear_caches() invalidates it."""
    from asciidoctrine import grammar

    calls = 0
    original = grammar._compute_engine_digest

    def spy_compute(grammar_dir):
        nonlocal calls
        calls += 1
        return original(grammar_dir)

    monkeypatch.setattr(grammar, "_compute_engine_digest", spy_compute)
    clear_caches()

    d1 = grammar.get_engine_digest()
    d2 = grammar.get_engine_digest()
    assert d1 == d2
    assert calls == 1

    clear_caches()
    d3 = grammar.get_engine_digest()
    assert d3 == d1
    assert calls == 2


def test_parse_ast_uses_cached_parser(monkeypatch):
    """Verify parse_ast leverages cached parser and does not recompile."""
    import asciidoctrine.lark_parser as lp

    sample = (
        "= Document Title\n\nFirst paragraph with *bold* text.\n\n* Item 1\n* Item 2\n"
    )
    # First call populates cache
    doc1 = parse_ast(sample)
    assert doc1 is not None

    call_count = 0
    original_get_document_parser = lp._get_document_parser

    def spy_get_document_parser(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return original_get_document_parser(*args, **kwargs)

    monkeypatch.setattr(lp, "_get_document_parser", spy_get_document_parser)

    # 10 calls to parse_ast
    for _ in range(10):
        d = parse_ast(sample)
        assert len(d.blocks) >= 2

    assert call_count == 10
    # Cache should only contain 1 entry for default grammar
    assert len(lp._DOCUMENT_PARSERS) == 1


def test_legacy_ast_cache_removed():
    """Verify legacy clear_ast_cache, _cached_parse_to_ast, and use_cache are removed."""
    import asciidoctrine
    import asciidoctrine.lark_parser as lp

    assert not hasattr(asciidoctrine, "clear_ast_cache")
    assert "clear_ast_cache" not in asciidoctrine.__all__
    assert not hasattr(lp, "clear_ast_cache")
    assert not hasattr(lp, "_cached_parse_to_ast")
    with pytest.raises(TypeError):
        parse_ast("= Hello", use_cache=True)  # type: ignore[call-arg]
