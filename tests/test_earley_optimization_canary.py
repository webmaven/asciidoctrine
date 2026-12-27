"""Tripwire and safeguard tests for _optimize_earley_parser."""

from __future__ import annotations

import warnings
from concurrent.futures import ThreadPoolExecutor

import pytest

from asciidoctrine import serialize_to_asg
from asciidoctrine.earley_optimizer import (
    _lark_has_pr1_ordered_set_and_lazy_paths,
    _lark_has_pr2_ambiguity_gated_sum_visitor,
    _lark_has_pr3_iterative_forest_to_parse_tree,
    _lark_has_pr4_earley_chart_optimizations,
    optimize_earley_parser,
    regex_first_chars,
)
from asciidoctrine.lark_parser import (
    _get_document_parser,
    _get_inline_parser,
    clear_caches,
    parse_ast,
)

pytestmark = pytest.mark.unit


def test_earley_optimization_tripwire_active_and_no_fallback_warnings() -> None:
    """Tripwire: fail CI if Lark/Python changes silently disable Earley optimization or FIRST1."""
    clear_caches()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        doc_parser = _get_document_parser()
        inline_parser = _get_inline_parser()

    runtime_warnings = [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert not runtime_warnings, (
        f"Unexpected Earley fallback warning(s): {[str(w.message) for w in runtime_warnings]}"
    )

    doc_impl = doc_parser.parser.parser
    inline_impl = inline_parser.parser.parser

    assert getattr(doc_impl, "_asciidoctrine_optimized", False) is True
    assert getattr(inline_impl, "_asciidoctrine_optimized", False) is True

    ast = parse_ast("= Title\n\nA paragraph with *bold* and `code`.\n")
    assert ast is not None
    assert getattr(doc_impl, "_asciidoctrine_lookahead_hits", 0) > 0
    assert getattr(inline_impl, "_asciidoctrine_lookahead_hits", 0) > 0


def test_regex_first_chars_tripwire() -> None:
    """Tripwire: ensure CPython regex parser still resolves static FIRST1 sets."""
    assert regex_first_chars(r"https?://") == {"h"}
    assert regex_first_chars(r"[*_`]") == {"*", "_", "`"}
    assert regex_first_chars(r"foo|bar") == {"f", "b"}


def test_upstream_lark_incorporation_canary_tripwires() -> None:
    """Canary: alert CI when installed Lark incorporates upstream PRs #1787-#1790 (#200-#204)."""
    assert _lark_has_pr1_ordered_set_and_lazy_paths() is False, (
        "Installed Lark incorporates PR 1 (lark#1787 / asciidoctrine#200): "
        "verify benchmarks, retire _FastOrderedSet/_FastStableSymbolNode in earley_optimizer.py, "
        "and update this canary."
    )
    assert _lark_has_pr2_ambiguity_gated_sum_visitor() is False, (
        "Installed Lark incorporates PR 2 (lark#1788 / asciidoctrine#201): "
        "verify benchmarks, retire _fast_compute_priorities in earley_optimizer.py, "
        "and update this canary."
    )
    assert _lark_has_pr3_iterative_forest_to_parse_tree() is False, (
        "Installed Lark incorporates PR 3 (lark#1789 / asciidoctrine#202): "
        "verify benchmarks, retire _fast_forest_to_parse_tree in earley_optimizer.py, "
        "and update this canary."
    )
    assert _lark_has_pr4_earley_chart_optimizations() is False, (
        "Installed Lark incorporates PR 4 (lark#1790 / asciidoctrine#203): "
        "verify ChartBounds & bin/bench.py parity, retire generic chart monkeypatching in "
        "earley_optimizer.py, and update this canary."
    )


def test_earley_optimization_env_kill_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    """ASCIIDOCTRINE_NO_EARLEY_OPT=1 disables optimization cleanly while preserving AST parity."""
    sample = "= Title\n\nHello *world* and `code`.\n"

    clear_caches()
    ast_opt = parse_ast(sample)

    monkeypatch.setenv("ASCIIDOCTRINE_NO_EARLEY_OPT", "1")
    clear_caches()
    try:
        doc_parser = _get_document_parser()
        inline_parser = _get_inline_parser()
        assert (
            getattr(doc_parser.parser.parser, "_asciidoctrine_optimized", False)
            is False
        )
        assert (
            getattr(inline_parser.parser.parser, "_asciidoctrine_optimized", False)
            is False
        )

        ast_stock = parse_ast(sample)
        assert serialize_to_asg(ast_stock) == serialize_to_asg(ast_opt)
    finally:
        monkeypatch.delenv("ASCIIDOCTRINE_NO_EARLEY_OPT", raising=False)
        clear_caches()


def test_earley_capability_mismatch_warns_and_falls_back() -> None:
    """Incompatible predict_and_complete signature emits RuntimeWarning and skips patching."""

    class _FakeSymbolNode:
        def add_family(self, *args, **kwargs):
            pass

        def add_path(self, *args, **kwargs):
            pass

    class _FakeParserImpl:
        predictions = {}
        TERMINALS = {}
        NON_TERMINALS = {}
        SymbolNode = _FakeSymbolNode

        def _parse(self, *args, **kwargs):
            return None

        # Wrong arity (2 instead of 5)
        def predict_and_complete(self, i, to_scan):
            return None

    class _FakeFrontend:
        parser = _FakeParserImpl()

    class _FakeLark:
        parser = _FakeFrontend()

    fake = _FakeLark()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        optimize_earley_parser(fake)  # type: ignore[arg-type]

    assert getattr(fake.parser.parser, "_asciidoctrine_optimized", False) is False
    assert any(
        issubclass(w.category, RuntimeWarning)
        and "Lark incompatibility" in str(w.message)
        for w in caught
    )


def test_earley_optimization_concurrent_threads() -> None:
    """Thread-safety: concurrent parses sharing cached Earley parsers produce identical ASTs."""
    clear_caches()
    samples = [
        "= Doc A\n\n* item 1\n* item 2\n\nParagraph with *bold* and `code`.\n",
        "= Doc B\n\n== Section\n\n[source,python]\n----\ndef f(): pass\n----\n",
        "|===\n| A | B\n| 1 | 2\n|===\n",
        "Term:: Definition with _italic_ and https://example.com[link].\n",
    ]
    expected = [serialize_to_asg(parse_ast(s)) for s in samples]

    def _worker(idx: int) -> tuple[int, dict]:
        s = samples[idx % len(samples)]
        return idx % len(samples), serialize_to_asg(parse_ast(s))

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_worker, range(32)))

    for sample_idx, ast_dict in results:
        assert ast_dict == expected[sample_idx]


def test_earley_optimization_held_completions() -> None:
    """Cover held-completion branches with shared empty non-terminals."""
    from lark import Lark

    held_grammar = r"""
        start: a "x" | b c
        a: opt
        b: opt
        c: "z"
        opt:
    """
    p_held = Lark(held_grammar, start="start", parser="earley", ambiguity="resolve")
    optimize_earley_parser(p_held)
    assert p_held.parse("x") is not None
    assert p_held.parse("z") is not None


def test_earley_optimization_lookahead_lexer_variants() -> None:
    """Cover non-str lexer variants (.state.text, .text, and None fallback) in _parse."""
    from types import SimpleNamespace

    from lark import Lark

    p = Lark('start: "a" "b"', start="start", parser="earley", ambiguity="resolve")
    optimize_earley_parser(p)
    impl = p.parser.parser  # type: ignore[union-attr]

    seen_args: list[object] = []

    def _fake_orig(lexer: object, *args: object, **kwargs: object) -> str:
        seen_args.append(lexer)
        return "ok"

    # Patch the wrapped _parse by testing the real wrapper on a fresh parser
    class _StubImpl:
        TERMINALS = set()
        NON_TERMINALS = set()
        predictions: dict[object, object] = {}

        class SymbolNode:
            def add_family(self, *a: object, **kw: object) -> None:
                pass

            def add_path(self, *a: object, **kw: object) -> None:
                pass

        def predict_and_complete(
            self,
            i: int,
            to_scan: object,
            columns: object,
            transitives: object,
            nc: object,
        ) -> None:
            pass

        def _parse(self, lexer: object, *args: object, **kwargs: object) -> object:
            seen_args.append(lexer)
            return None

    stub = _StubImpl()
    fake_lark = SimpleNamespace(parser=SimpleNamespace(parser=stub), terminals=())
    optimize_earley_parser(fake_lark)  # type: ignore[arg-type]

    stub._parse(SimpleNamespace(state=SimpleNamespace(text="ab")))
    stub._parse(SimpleNamespace(text="ab"))
    stub._parse(object())
    assert len(seen_args) == 3
    assert impl._asciidoctrine_optimized is True
