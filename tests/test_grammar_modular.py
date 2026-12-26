"""Tests for modular .lark grammar split and Lark 1.3.x Earley optimizer resilience."""

from __future__ import annotations

from pathlib import Path

import pytest

import asciidoctrine.earley_optimizer as earley_opt
from asciidoctrine import parse_to_ast
from asciidoctrine.grammar import (
    get_grammar_mtime,
    load_block_grammar,
    load_inline_grammar,
)
from asciidoctrine.lark_parser import get_inline_parser

pytestmark = pytest.mark.unit


def test_inline_parser_excludes_block_only_terminals() -> None:
    inline_parser = get_inline_parser()
    term_names = {t.name for t in inline_parser.terminals}
    for forbidden_prefix in ("TABLE_", "LISTING_", "OUTER_", "DLIST_MARKER_"):
        leaked = [n for n in term_names if n.startswith(forbidden_prefix)]
        assert not leaked, f"Block-only terminals leaked into inline parser: {leaked}"


def test_earley_optimizer_falls_back_cleanly_when_item_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from asciidoctrine.lark_parser import clear_parser_cache

    clear_parser_cache()
    monkeypatch.setattr(earley_opt, "Item", None)
    try:
        with pytest.warns(RuntimeWarning, match="Earley optimizer disabled"):
            doc = parse_to_ast("= Hello\n\n*Bold* paragraph.\n")
        assert doc.header is not None
        assert "Bold" in doc.plain_text
    finally:
        clear_parser_cache()


def test_earley_optimizer_respects_no_opt_env_var(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from asciidoctrine.lark_parser import clear_parser_cache

    clear_parser_cache()
    monkeypatch.setenv("ASCIIDOCTRINE_NO_EARLEY_OPT", "1")
    try:
        doc = parse_to_ast("Hello *world*.\n")
        assert "Hello world." in doc.plain_text
    finally:
        clear_parser_cache()


def test_custom_single_file_grammar_fallbacks(tmp_path: Path) -> None:
    """Single-file `grammar_file=` fallbacks work for mtime and block/inline loaders."""
    missing = tmp_path / "nonexistent.lark"
    assert get_grammar_mtime(str(missing)) == 0.0

    custom_block = tmp_path / "custom_block.lark"
    custom_block.write_text('start: "block"\n', encoding="utf-8")
    assert get_grammar_mtime(str(custom_block)) == custom_block.stat().st_mtime
    assert load_block_grammar(str(custom_block)) == 'start: "block"\n'

    custom_inline = tmp_path / "custom_inline.lark"
    custom_inline.write_text('start: "inline"\n', encoding="utf-8")
    assert load_inline_grammar(str(custom_inline)) == 'start: "inline"\n'
