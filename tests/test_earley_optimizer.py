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
    _get_document_parser,
    _get_inline_parser,
    clear_caches,
    parse_ast,
    parse_inlines,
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
    clear_caches()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        doc_parser = _get_document_parser()
        inline_parser = _get_inline_parser()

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

    clear_caches()
    opt_doc_cst = _get_document_parser().parse(doc_sample)
    opt_inline_cst = _get_inline_parser().parse(inline_sample)
    opt_ast = parse_ast(doc_sample)

    monkeypatch.setenv("ASCIIDOCTRINE_NO_EARLEY_OPT", "1")
    clear_caches()
    try:
        stock_doc_cst = _get_document_parser().parse(doc_sample)
        stock_inline_cst = _get_inline_parser().parse(inline_sample)
        stock_ast = parse_ast(doc_sample)
    finally:
        monkeypatch.delenv("ASCIIDOCTRINE_NO_EARLEY_OPT", raising=False)
        clear_caches()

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
    clear_caches()
    doc = "= Title\n\n* item 1\n* item 2 with *bold* and _italic_\n"
    expected_ast = serialize_to_asg(parse_ast(doc))
    expected_inlines = [
        serialize_to_asg(n) for n in parse_inlines("Hello *world* _test_!")
    ]

    def _worker(_: int) -> tuple[dict, list[dict]]:
        ast = serialize_to_asg(parse_ast(doc))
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
    clear_caches()
    monkeypatch.setenv("ASCIIDOCTRINE_NO_EARLEY_OPT", "1")
    try:
        dp = _get_document_parser()
        assert (
            getattr(dp.parser.parser, "_asciidoctrine_sppf_optimized", False) is False
        )
    finally:
        monkeypatch.delenv("ASCIIDOCTRINE_NO_EARLEY_OPT", raising=False)
        clear_caches()

    monkeypatch.setattr(earley_opt, "ForestToParseTree", None)
    try:
        with pytest.warns(RuntimeWarning, match="SPPF"):
            dp = _get_document_parser()
        assert (
            getattr(dp.parser.parser, "_asciidoctrine_sppf_optimized", False) is False
        )
        ast = parse_ast("Hello *world*.\n")
        assert "Hello world." in ast.plain_text
    finally:
        clear_caches()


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


def test_pr1_fast_ordered_set_and_lazy_symbol_node_paths() -> None:
    """PR 1 slotted _FastOrderedSet and _FastStableSymbolNode preserve set semantics and lazy paths."""
    from lark.grammar import NonTerminal

    from asciidoctrine.earley_optimizer import (
        _FastOrderedSet,
        _FastStableSymbolNode,
        _lark_has_pr1_ordered_set_and_lazy_paths,
    )

    s = _FastOrderedSet()
    assert not s
    assert len(s) == 0
    s.add("a")
    s.add("b")
    s.add("a")
    assert list(s) == ["a", "b"]
    assert "a" in s
    s.remove("a")
    assert list(s) == ["b"]
    assert "OrderedSet(" in repr(s)
    assert not hasattr(s, "__dict__")

    s2 = _FastOrderedSet(["x", "y", "x"])
    assert list(s2) == ["x", "y"]

    node = _FastStableSymbolNode(NonTerminal("expr"), 0, 1)
    assert node.paths is None
    assert node.paths_loaded is True
    node.load_paths()
    assert node.paths_loaded is True

    # Exercise lazy add_path() -> load_paths() transition
    class _FakeRule:
        origin = NonTerminal("expr")
        order = 0

    class _FakeReduction:
        rule = _FakeRule()
        start = 0
        node = None

    class _FakeTransitive:
        next_titem = None
        reduction = _FakeReduction()

    node.add_path(_FakeTransitive(), None)
    assert node.paths is not None
    assert node.paths_loaded is False
    node.load_paths()
    assert node.paths_loaded is True
    assert len(node._children) == 1

    # Current lark 1.3.1 does not yet ship PR 1; tripwire flips True once Lark incorporates #200
    assert _lark_has_pr1_ordered_set_and_lazy_paths() is False


def test_pr2_ambiguity_gated_priorities_and_tripwire(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR 2 skips _fast_compute_priorities on unambiguous parses and matches stock Lark on ambiguous ones."""
    from asciidoctrine import earley_optimizer as eo
    from asciidoctrine.lark_parser import _get_document_parser, clear_caches, parse_ast

    # Current lark 1.3.1 does not yet ship PR 2; tripwire flips True once Lark incorporates #201
    assert eo._lark_has_pr2_iterative_sum_visitor() is False

    # Simulate upstream Lark incorporating PR 2 (lark#1788): ForestSumVisitor.visit computes
    # node.priority iteratively without invoking ForestVisitor.visit_symbol_node_in reflection.
    orig_fsv = eo.ForestSumVisitor

    class _UpstreamPR2ForestSumVisitor(orig_fsv):  # type: ignore[valid-type, misc]
        def visit(self, root: object) -> None:
            if getattr(getattr(root, "s", None), "name", None) == "_probe":
                pn = next(iter(root._children))  # type: ignore[attr-defined]
                pn.priority = pn.rule.options.priority
                root.priority = pn.priority  # type: ignore[attr-defined]
                return
            super().visit(root)

    monkeypatch.setattr(eo, "ForestSumVisitor", _UpstreamPR2ForestSumVisitor)
    assert eo._lark_has_pr2_iterative_sum_visitor() is True
    monkeypatch.setattr(eo, "ForestSumVisitor", orig_fsv)

    sample = (
        "= Document Title\n\n"
        "== Section One\n\n"
        "A paragraph with *bold*, _italic_, and `code`.\n\n"
        "* Item 1\n"
        "* Item 2\n"
    )

    # Compare PR 1+2 enabled vs both disabled (stock SPPF priority path)
    monkeypatch.delenv("ASCIIDOCTRINE_NO_PR1_OPT", raising=False)
    monkeypatch.delenv("ASCIIDOCTRINE_NO_PR2_OPT", raising=False)
    clear_caches()
    parser_opt = _get_document_parser()
    impl_opt = parser_opt.parser.parser
    assert impl_opt._asciidoctrine_pr1_optimized is True
    assert impl_opt._asciidoctrine_pr2_optimized is True
    doc_opt = parse_ast(sample)

    monkeypatch.setenv("ASCIIDOCTRINE_NO_PR1_OPT", "1")
    monkeypatch.setenv("ASCIIDOCTRINE_NO_PR2_OPT", "1")
    clear_caches()
    parser_base = _get_document_parser()
    impl_base = parser_base.parser.parser
    assert impl_base._asciidoctrine_pr1_optimized is False
    assert impl_base._asciidoctrine_pr2_optimized is False
    doc_base = parse_ast(sample)

    assert doc_opt.pretty(include_locations=True) == doc_base.pretty(
        include_locations=True
    )

    # Explicit ambiguous + cyclic priority grammar parity vs stock Lark
    from lark import Lark

    cyclic_grammar = r"""
        start: y x
        y: a
        a: b
        b.3: a |
        x: x_a | x_z
        x_a.5: a "z" -> via_a
        x_z.2: "z" -> via_z
    """
    stock = Lark(cyclic_grammar, start="start", parser="earley", ambiguity="resolve")
    monkeypatch.setenv("ASCIIDOCTRINE_NO_PR1_OPT", "0")
    monkeypatch.setenv("ASCIIDOCTRINE_NO_PR2_OPT", "0")
    opt = Lark(cyclic_grammar, start="start", parser="earley", ambiguity="resolve")
    eo.optimize_earley_parser(opt)
    assert opt.parser.parser._asciidoctrine_pr1_optimized is True
    assert opt.parser.parser._asciidoctrine_pr2_optimized is True
    assert opt.parse("z") == stock.parse("z")
    clear_caches()


def test_pr3_iterative_forest_to_parse_tree_tripwire_and_bypass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR 3 tripwire detects direct ForestToParseTree.transform and retires _fast_forest_to_parse_tree."""
    from asciidoctrine import earley_optimizer as eo

    assert eo._lark_has_pr3_iterative_forest_to_parse_tree() is False

    sample = "= Document Title\n\n== Section One\n\nParagraph with *bold* and `code`.\n"
    clear_caches()
    baseline_pretty = parse_ast(sample).pretty(include_locations=True)

    # 1. Env kill-switch ASCIIDOCTRINE_NO_PR3_OPT=1 keeps PR 2 ambiguity-gated scoring active
    #    while delegating tree materialization to Lark's ForestToParseTree.transform
    monkeypatch.setenv("ASCIIDOCTRINE_NO_PR3_OPT", "1")
    clear_caches()
    p_no_pr3 = _get_document_parser()
    assert p_no_pr3.parser.parser._asciidoctrine_pr3_optimized is False
    assert p_no_pr3.parser.parser._asciidoctrine_pr2_optimized is True
    assert parse_ast(sample).pretty(include_locations=True) == baseline_pretty

    # Exercise ambiguous SPPF scoring under _score_ambiguous_subtrees (pr3_enabled=False, pr2_enabled=True)
    ambig_grammar = r"""
        start: expr
        expr.2: ab1 -> high | ab2 -> low
        ab1: "a" "b"
        ab2: "a" "b"
    """
    stock_ambig = Lark(ambig_grammar, parser="earley", propagate_positions=True)
    opt_ambig = Lark(ambig_grammar, parser="earley", propagate_positions=True)
    optimize_earley_parser(opt_ambig)
    assert _cst_with_meta(opt_ambig.parse("ab")) == _cst_with_meta(
        stock_ambig.parse("ab")
    )

    # 2. Simulate upstream Lark incorporating PR 3 (lark#1789): ForestToParseTree.transform
    #    materializes acyclic resolve_ambiguity=True SPPFs without ForestVisitor.visit_*_in
    orig_fpt = eo.ForestToParseTree

    class _UpstreamPR3ForestToParseTree(orig_fpt):  # type: ignore[valid-type, misc]
        def transform(self, root: object) -> object:
            if not self.resolve_ambiguity:
                return super().transform(root)
            if self.prioritizer:
                self.prioritizer.visit(root)
            # Bypass visit_symbol_node_in reflection for the probe and delegate real trees cleanly
            if getattr(getattr(root, "s", None), "name", None) == "_probe":
                pn = next(iter(root._children))  # type: ignore[attr-defined]
                return self.callbacks[pn.rule]([])
            return super().transform(root)

    monkeypatch.delenv("ASCIIDOCTRINE_NO_PR3_OPT", raising=False)
    monkeypatch.setattr(eo, "ForestToParseTree", _UpstreamPR3ForestToParseTree)
    assert eo._lark_has_pr3_iterative_forest_to_parse_tree() is True

    clear_caches()
    p_pr3_native = _get_document_parser()
    assert p_pr3_native.parser.parser._asciidoctrine_pr3_native is True
    assert p_pr3_native.parser.parser._asciidoctrine_pr3_optimized is False
    assert parse_ast(sample).pretty(include_locations=True) == baseline_pretty

    # 3. When ONLY PR 2 is native upstream (while PR 3 remains local), fast_parse delegates
    #    priority scoring to native ForestSumVisitor instead of eager _fast_compute_priorities
    monkeypatch.setattr(eo, "ForestToParseTree", orig_fpt)
    monkeypatch.setattr(eo, "_lark_has_pr2_iterative_sum_visitor", lambda: True)
    eager_calls: list[bool] = []
    orig_eager = eo._fast_compute_priorities
    monkeypatch.setattr(
        eo,
        "_fast_compute_priorities",
        lambda r: (eager_calls.append(True), orig_eager(r))[1],
    )
    clear_caches()
    p_pr2_only_native = _get_document_parser()
    assert p_pr2_only_native.parser.parser._asciidoctrine_pr2_native is True
    assert p_pr2_only_native.parser.parser._asciidoctrine_pr2_optimized is False
    assert p_pr2_only_native.parser.parser._asciidoctrine_pr3_optimized is True
    assert parse_ast(sample).pretty(include_locations=True) == baseline_pretty
    assert not eager_calls
    monkeypatch.setattr(eo, "_fast_compute_priorities", orig_eager)

    # 4. When BOTH PR 2 and PR 3 are native upstream, fast_parse wrapper is skipped completely
    monkeypatch.setattr(eo, "ForestToParseTree", _UpstreamPR3ForestToParseTree)
    clear_caches()
    p_pr23_native = _get_document_parser()
    assert p_pr23_native.parser.parser._asciidoctrine_pr2_optimized is False
    assert p_pr23_native.parser.parser._asciidoctrine_pr3_optimized is False
    assert p_pr23_native.parser.parser._asciidoctrine_sppf_optimized is False
    assert parse_ast(sample).pretty(include_locations=True) == baseline_pretty
    clear_caches()


def test_pr4_earley_chart_tripwire_and_bypass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR 4 tripwire detects upstream precomputed Earley item states / prediction caches and skips double-patching."""
    from asciidoctrine import earley_optimizer as eo

    assert eo._lark_has_pr4_earley_chart_optimizations() is False

    sample = "= Document Title\n\n* Item 1 with *bold*\n* Item 2 with `code`\n"
    clear_caches()
    baseline_pretty = parse_ast(sample).pretty(include_locations=True)

    # 1. Env kill-switch ASCIIDOCTRINE_NO_PR4_OPT=1 disables chart monkeypatch while keeping SPPF opts active
    #    and remains strictly idempotent across repeated optimize_earley_parser() calls
    monkeypatch.setenv("ASCIIDOCTRINE_NO_PR4_OPT", "1")
    clear_caches()
    p_no_pr4 = _get_document_parser()
    first_parse_wrapper = p_no_pr4.parser.parser.parse
    assert p_no_pr4.parser.parser._asciidoctrine_pr1_optimized is True
    assert p_no_pr4.parser.parser._asciidoctrine_pr4_optimized is False
    assert p_no_pr4.parser.parser._asciidoctrine_optimized is False
    assert p_no_pr4.parser.parser._asciidoctrine_sppf_optimized is True
    optimize_earley_parser(p_no_pr4)
    assert p_no_pr4.parser.parser._asciidoctrine_pr1_optimized is True
    assert p_no_pr4.parser.parser.parse is first_parse_wrapper
    assert parse_ast(sample).pretty(include_locations=True) == baseline_pretty
    monkeypatch.delenv("ASCIIDOCTRINE_NO_PR4_OPT", raising=False)

    # 2. Simulate upstream Lark incorporating PR 4 (lark#1790): Item.from_state or parser_impl._predicted_states
    class _UpstreamPR4Item(eo.Item):  # type: ignore[valid-type, misc]
        @classmethod
        def from_state(cls, state: object, start: int) -> object:
            return state

    monkeypatch.setattr(eo, "Item", _UpstreamPR4Item)
    assert eo._lark_has_pr4_earley_chart_optimizations() is True

    clear_caches()
    p_pr4_native = _get_document_parser()
    assert p_pr4_native.parser.parser._asciidoctrine_pr4_native is True
    assert p_pr4_native.parser.parser._asciidoctrine_pr4_optimized is False
    assert p_pr4_native.parser.parser._asciidoctrine_optimized is False
    assert p_pr4_native.parser.parser._asciidoctrine_sppf_optimized is True
    assert parse_ast(sample).pretty(include_locations=True) == baseline_pretty

    # 3. Also detect via parser_impl._predicted_states attribute on live Earley parser instance
    monkeypatch.undo()
    parser = Lark('start: "a" "b"', parser="earley", propagate_positions=True)
    parser.parser.parser._predicted_states = {}  # type: ignore[attr-defined]
    assert eo._lark_has_pr4_earley_chart_optimizations(parser.parser.parser) is True
    optimize_earley_parser(parser)
    assert parser.parser.parser._asciidoctrine_pr4_native is True
    assert parser.parser.parser._asciidoctrine_optimized is False
    assert parser.parse("ab").data == "start"
    clear_caches()


def test_fast_ordered_set_preserves_falsey_iterable_items() -> None:
    """_FastOrderedSet uses a sentinel empty default so falsey iterables are still consumed."""
    from asciidoctrine.earley_optimizer import _FastOrderedSet

    class _FalseyIterable:
        def __bool__(self) -> bool:
            return False

        def __iter__(self):
            yield "b"
            yield "a"
            yield "b"

    assert list(_FastOrderedSet(_FalseyIterable())) == ["b", "a"]


def test_fast_forest_to_parse_tree_discard_left_preserves_right_slot() -> None:
    """Discarding the left intermediate child must not shift a list right child into left."""
    from lark.grammar import NonTerminal, Rule
    from lark.parsers.earley_forest import SymbolNode
    from lark.visitors import Discard

    from asciidoctrine.earley_optimizer import _fast_forest_to_parse_tree

    nt_s = NonTerminal("s")
    nt_left = NonTerminal("left")
    nt_right = NonTerminal("right")
    rule_s = Rule(nt_s, [nt_left, nt_right])
    rule_right = Rule(nt_right, [])

    # Empty intermediate left child yields Discard; right child returns a list.
    root = SymbolNode(nt_s, 0, 1)
    left_inter = SymbolNode((rule_s, 1), 0, 0)
    right_sym = SymbolNode(nt_right, 0, 1)
    right_sym.add_family(nt_right, rule_right, 0, None, None)
    root.add_family(nt_s, rule_s, 0, left_inter, right_sym)

    # Non-intermediate left child whose callback returns Discard directly.
    rule_left = Rule(nt_left, [])
    root2 = SymbolNode(nt_s, 0, 1)
    left_sym = SymbolNode(nt_left, 0, 0)
    left_sym.add_family(nt_left, rule_left, 0, None, None)
    root2.add_family(nt_s, rule_s, 0, left_sym, right_sym)

    callbacks = {
        rule_left: lambda _children: Discard,
        rule_right: lambda _children: ["r1", "r2"],
        rule_s: lambda children: Tree("s", children),
    }

    res1 = _fast_forest_to_parse_tree(
        root, Tree, callbacks, resolve_ambiguity=True, lazy_priorities=False
    )
    res2 = _fast_forest_to_parse_tree(
        root2, Tree, callbacks, resolve_ambiguity=True, lazy_priorities=False
    )
    assert res1 == Tree("s", [["r1", "r2"]])
    assert res2 == Tree("s", [["r1", "r2"]])


def test_first1_lookahead_env_flag_toggle(monkeypatch: pytest.MonkeyPatch) -> None:
    """ASCIIDOCTRINE_NO_FIRST1_OPT disables FIRST1 lookahead while keeping PR 4 active."""
    sample = "= Title\n\nParagraph with *bold*, _italic_, and `code`.\n"

    monkeypatch.delenv("ASCIIDOCTRINE_NO_FIRST1_OPT", raising=False)
    clear_caches()
    dp_on = _get_document_parser()
    assert dp_on.parser.parser._asciidoctrine_pr4_optimized is True
    assert dp_on.parser.parser._asciidoctrine_first1_optimized is True
    ast_on = parse_ast(sample)
    assert dp_on.parser.parser._asciidoctrine_lookahead_hits > 0

    monkeypatch.setenv("ASCIIDOCTRINE_NO_FIRST1_OPT", "1")
    clear_caches()
    dp_off = _get_document_parser()
    assert dp_off.parser.parser._asciidoctrine_pr4_optimized is True
    assert dp_off.parser.parser._asciidoctrine_first1_optimized is False
    ast_off = parse_ast(sample)
    assert dp_off.parser.parser._asciidoctrine_lookahead_hits == 0
    assert serialize_to_asg(ast_off) == serialize_to_asg(ast_on)
    clear_caches()


def test_pr4_waiting_by_col_param_and_legacy_five_arg_call() -> None:
    """Aligned predict_and_complete accepts optional waiting_by_col and legacy 5-arg calls."""
    grammar = " | ".join(f"r{k}" for k in range(70))
    rules = "\n".join(f'r{k}: w{k}\nw{k}: "a" "b"' for k in range(70))
    p = Lark(f"start: {grammar}\n{rules}", parser="earley", propagate_positions=True)
    optimize_earley_parser(p)
    assert p.parse("ab") is not None

    impl = p.parser.parser
    cols = [impl.Set()]
    to_scan = impl.Set()
    # Legacy 5-argument signature remains callable
    impl.predict_and_complete(0, to_scan, cols, [{}], {})
    # Explicit 6-argument waiting_by_col signature also works
    impl.predict_and_complete(0, to_scan, cols, [{}], {}, {})


def test_xearley_opt_ignore_carryover_and_match_cache_parity() -> None:
    """Aligned _xearley_parse matches stock Lark with %ignore tokens and duplicate terminals."""
    grammar = r"""
        start: a | b
        a: "x" "y"
        b: "x" "z"
        %ignore " "
    """
    stock = Lark(grammar, parser="earley", propagate_positions=True)
    opt = Lark(grammar, parser="earley", propagate_positions=True)
    optimize_earley_parser(opt)
    assert opt.parser.parser._asciidoctrine_xearley_optimized is True

    for text in ("x y", " x   z ", "x  y"):
        assert _cst_with_meta(opt.parse(text)) == _cst_with_meta(stock.parse(text))


def test_pr3_cycle_fallback_scores_once_with_lazy_priorities() -> None:
    """Cyclic SPPF under lazy_priorities=True falls back to stock ForestToParseTree cleanly."""
    from asciidoctrine.earley_optimizer import _fast_forest_to_parse_tree

    grammar = 'start: a? | start start\n!a.1: "a"'
    stock = Lark(
        grammar, parser="earley", ambiguity="resolve", propagate_positions=True
    )
    forest_p = Lark(
        grammar, parser="earley", ambiguity="forest", propagate_positions=True
    )
    forest = forest_p.parse("a")
    callbacks = stock.parser.parser.callbacks
    tree = _fast_forest_to_parse_tree(
        forest, Tree, callbacks, resolve_ambiguity=True, lazy_priorities=True
    )
    assert tree == stock.parse("a")
