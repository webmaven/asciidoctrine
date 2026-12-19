"""Tests for SPPF-to-CST hot-path optimization in earley_optimizer."""

from __future__ import annotations

import warnings
from concurrent.futures import ThreadPoolExecutor

import pytest
from lark import Lark, Token, Tree

import asciidoctrine.earley_optimizer as earley_opt
from asciidoctrine import serialize_to_asg
from asciidoctrine.earley_optimizer import optimize_earley_parser
from asciidoctrine.lark_parser import (
    clear_parser_cache,
    get_document_parser,
    get_inline_parser,
    parse_inlines,
    parse_to_ast,
)

pytestmark = pytest.mark.unit


def _cst_with_meta(node: object) -> object:
    """Serialize a Lark Tree/Token including Meta positions for strict parity checks."""
    if isinstance(node, Tree):
        meta = node.meta
        pos = (
            (
                meta.line,
                meta.column,
                meta.end_line,
                meta.end_column,
                meta.start_pos,
                meta.end_pos,
                meta.empty,
            )
            if not meta.empty
            else ("empty",)
        )
        return (node.data, pos, tuple(_cst_with_meta(c) for c in node.children))
    if isinstance(node, Token):
        return (
            "TOK",
            node.type,
            str(node),
            node.line,
            node.column,
            node.end_line,
            node.end_column,
            node.start_pos,
            node.end_pos,
        )
    return node


def test_sppf_optimizer_flag_active() -> None:
    """Optimized document and inline parsers mark SPPF fast-path active."""
    clear_parser_cache()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        doc_parser = get_document_parser()
        inline_parser = get_inline_parser()

    runtime_warnings = [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert not runtime_warnings
    assert (
        getattr(doc_parser.parser.parser, "_asciidoctrine_sppf_optimized", False)
        is True
    )
    assert (
        getattr(inline_parser.parser.parser, "_asciidoctrine_sppf_optimized", False)
        is True
    )


def test_sppf_cst_and_location_parity_with_stock_lark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Optimized SPPF->CST produces identical Trees, Tokens, and Meta positions."""
    doc_sample = (
        "= Document Title\n"
        ":author: Ada Lovelace\n\n"
        "== Section One\n\n"
        "First paragraph with *bold*, _italic_, and `mono`.\n\n"
        "* Item 1\n"
        "** Nested item\n"
        "* Item 2\n\n"
        "|===\n"
        "| Cell A | Cell B\n"
        "|===\n"
    )
    inline_sample = (
        "Text with *bold _nested_* and https://example.com[a link] and `code`."
    )

    clear_parser_cache()
    opt_doc_cst = get_document_parser().parse(doc_sample)
    opt_inline_cst = get_inline_parser().parse(inline_sample)
    opt_ast = parse_to_ast(doc_sample)

    monkeypatch.setenv("ASCIIDOCTRINE_NO_EARLEY_OPT", "1")
    clear_parser_cache()
    try:
        stock_doc_cst = get_document_parser().parse(doc_sample)
        stock_inline_cst = get_inline_parser().parse(inline_sample)
        stock_ast = parse_to_ast(doc_sample)
    finally:
        monkeypatch.delenv("ASCIIDOCTRINE_NO_EARLEY_OPT", raising=False)
        clear_parser_cache()

    assert _cst_with_meta(opt_doc_cst) == _cst_with_meta(stock_doc_cst)
    assert _cst_with_meta(opt_inline_cst) == _cst_with_meta(stock_inline_cst)
    assert serialize_to_asg(opt_ast) == serialize_to_asg(stock_ast)


def test_sppf_ambiguous_and_priority_resolution_parity() -> None:
    """Ambiguous grammars with rule priorities and explicit mode match stock Lark."""
    grammar_priority = r"""
        start: expr
        expr.2: ab1 -> high
              | ab2 -> low
        ab1: "a" "b"
        ab2: "a" "b"
    """
    stock = Lark(grammar_priority, parser="earley", propagate_positions=True)
    opt = Lark(grammar_priority, parser="earley", propagate_positions=True)
    optimize_earley_parser(opt)

    assert _cst_with_meta(opt.parse("ab")) == _cst_with_meta(stock.parse("ab"))

    grammar_explicit = r"""
        start: expr
        expr: ab1 -> first
            | ab2 -> second
        ab1: "a" "b"
        ab2: "a" "b"
    """
    stock_exp = Lark(
        grammar_explicit,
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
    )
    opt_exp = Lark(
        grammar_explicit,
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
    )
    optimize_earley_parser(opt_exp)

    assert _cst_with_meta(opt_exp.parse("ab")) == _cst_with_meta(stock_exp.parse("ab"))


def test_sppf_cyclic_grammar_handling() -> None:
    """Cyclic SPPF derivations (nullable self-recursion) match stock Lark without hanging."""
    cyclic_grammar = r"""
        start: s
        s: s | "x"
    """
    stock = Lark(cyclic_grammar, parser="earley", propagate_positions=True)
    opt = Lark(cyclic_grammar, parser="earley", propagate_positions=True)
    optimize_earley_parser(opt)

    assert _cst_with_meta(opt.parse("x")) == _cst_with_meta(stock.parse("x"))


def test_sppf_optimizer_thread_safety() -> None:
    """Concurrent threads sharing cached optimized parsers produce identical results."""
    clear_parser_cache()
    doc = "= Title\n\n* item 1\n* item 2 with *bold* and _italic_\n"
    expected_ast = serialize_to_asg(parse_to_ast(doc))
    expected_inlines = [
        serialize_to_asg(n) for n in parse_inlines("Hello *world* _test_!")
    ]

    def _worker(_: int) -> tuple[dict, list[dict]]:
        ast = serialize_to_asg(parse_to_ast(doc))
        inlines = [serialize_to_asg(n) for n in parse_inlines("Hello *world* _test_!")]
        return ast, inlines

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_worker, range(24)))

    for ast_dict, inline_dicts in results:
        assert ast_dict == expected_ast
        assert inline_dicts == expected_inlines


def test_sppf_optimizer_no_opt_env_and_missing_internals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ASCIIDOCTRINE_NO_EARLEY_OPT=1 and missing earley_forest internals fall back cleanly."""
    clear_parser_cache()
    monkeypatch.setenv("ASCIIDOCTRINE_NO_EARLEY_OPT", "1")
    try:
        dp = get_document_parser()
        assert (
            getattr(dp.parser.parser, "_asciidoctrine_sppf_optimized", False) is False
        )
    finally:
        monkeypatch.delenv("ASCIIDOCTRINE_NO_EARLEY_OPT", raising=False)
        clear_parser_cache()

    monkeypatch.setattr(earley_opt, "ForestToParseTree", None)
    try:
        with pytest.warns(RuntimeWarning, match="SPPF"):
            dp = get_document_parser()
        assert (
            getattr(dp.parser.parser, "_asciidoctrine_sppf_optimized", False) is False
        )
        ast = parse_to_ast("Hello *world*.\n")
        assert "Hello world." in ast.plain_text
    finally:
        clear_parser_cache()


def test_sppf_capability_checks_missing_node_attrs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing attributes on SymbolNode, PackedNode, or TokenNode disable SPPF opt."""
    grammar = 'start: "a"'
    for cls_name, missing_attr in (
        ("SymbolNode", "paths_loaded"),
        ("PackedNode", "rule"),
        ("TokenNode", "token"),
    ):
        orig_cls = getattr(earley_opt, cls_name)

        class _DummyNode:
            pass

        for attr in dir(orig_cls):
            if attr.startswith("__") or attr == missing_attr:
                continue
            try:
                setattr(_DummyNode, attr, getattr(orig_cls, attr))
            except (AttributeError, TypeError):
                pass

        parser = Lark(grammar, parser="earley", propagate_positions=True)
        monkeypatch.setattr(earley_opt, cls_name, _DummyNode)
        with pytest.warns(RuntimeWarning, match=f"{cls_name} missing {missing_attr!r}"):
            optimize_earley_parser(parser)
        assert (
            getattr(parser.parser.parser, "_asciidoctrine_sppf_optimized", False)
            is False
        )
        monkeypatch.undo()


def test_sppf_debug_fallback_and_custom_forest_sum_visitor() -> None:
    """Debug mode falls back to orig_parse and custom forest_sum_visitor is invoked."""
    grammar = 'start: "a" "b"'
    dbg_parser = Lark(grammar, parser="earley", debug=True, propagate_positions=True)
    optimize_earley_parser(dbg_parser)
    assert dbg_parser.parse("ab").data == "start"

    opt_parser = Lark(grammar, parser="earley", propagate_positions=True)
    optimize_earley_parser(opt_parser)
    visited: list[bool] = []

    class _CustomFSV(earley_opt.ForestSumVisitor):  # type: ignore[valid-type, misc]
        def visit(self, root: object) -> object:
            visited.append(True)
            return super().visit(root)

    opt_parser.parser.parser.forest_sum_visitor = _CustomFSV
    assert opt_parser.parse("ab").data == "start"
    assert visited == [True]


def test_sppf_explicit_ambiguity_iambig_nested_ambig_and_cache() -> None:
    """Explicit ambiguity handles _iambig, nested _ambig collapse, and PackedNode cache."""
    # Intermediate node ambiguity (_iambig) + shared PackedNode cache hit
    grammar_iambig = r"""
        start: s
        s: a b c
        a: "x" | "x" "y"
        b: "y" "z" | "z"
        c: "w"
    """
    stock_ia = Lark(
        grammar_iambig, parser="earley", ambiguity="explicit", propagate_positions=True
    )
    opt_ia = Lark(
        grammar_iambig, parser="earley", ambiguity="explicit", propagate_positions=True
    )
    optimize_earley_parser(opt_ia)
    assert _cst_with_meta(opt_ia.parse("xyzw")) == _cst_with_meta(
        stock_ia.parse("xyzw")
    )

    # Shared PackedNode cache hit in explicit ambiguity
    grammar_shared = r"""
        start: s
        s: a b | a c
        a: "x"
        b: "y"
        c: "y"
    """
    stock_sh = Lark(
        grammar_shared, parser="earley", ambiguity="explicit", propagate_positions=True
    )
    opt_sh = Lark(
        grammar_shared, parser="earley", ambiguity="explicit", propagate_positions=True
    )
    optimize_earley_parser(opt_sh)
    assert _cst_with_meta(opt_sh.parse("xy")) == _cst_with_meta(stock_sh.parse("xy"))

    # Nested _ambig collapse via inlined rule
    grammar_nested = r"""
        start: s
        s: _a | _a
        _a: "x" | "x"
    """
    stock_na = Lark(
        grammar_nested, parser="earley", ambiguity="explicit", propagate_positions=True
    )
    opt_na = Lark(
        grammar_nested, parser="earley", ambiguity="explicit", propagate_positions=True
    )
    optimize_earley_parser(opt_na)
    assert _cst_with_meta(opt_na.parse("x")) == _cst_with_meta(stock_na.parse("x"))


def test_sppf_cyclic_last_child_and_left_recursion_parity() -> None:
    """Cycles on last packed child and left-recursive rules match stock Lark."""
    grammar_last_cycle = r"""
        start: s
        s: _a | _a | s
        _a: "x" | "x"
    """
    stock_lc = Lark(
        grammar_last_cycle,
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
    )
    opt_lc = Lark(
        grammar_last_cycle,
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
    )
    optimize_earley_parser(opt_lc)
    assert _cst_with_meta(opt_lc.parse("x")) == _cst_with_meta(stock_lc.parse("x"))

    grammar_left_rec = r"""
        start: s
        s: "x" | s opt
        opt:
    """
    stock_lr = Lark(
        grammar_left_rec,
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
    )
    opt_lr = Lark(
        grammar_left_rec,
        parser="earley",
        ambiguity="explicit",
        propagate_positions=True,
    )
    optimize_earley_parser(opt_lr)
    assert _cst_with_meta(opt_lr.parse("x")) == _cst_with_meta(stock_lr.parse("x"))


def test_earley_nullable_held_completions_parity() -> None:
    """Nullable non-terminals exercise held_completions for terminal and non-terminal next states."""
    grammar_nullable = r"""
        start: opt1 opt2 "z"
        opt1:
        opt2: opt1 "y" | opt1 opt1
    """
    stock = Lark(grammar_nullable, parser="earley", propagate_positions=True)
    opt = Lark(grammar_nullable, parser="earley", propagate_positions=True)
    optimize_earley_parser(opt)

    for text in ("z", "yz"):
        assert _cst_with_meta(opt.parse(text)) == _cst_with_meta(stock.parse(text))
