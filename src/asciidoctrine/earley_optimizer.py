"""
Lossless Earley parser optimization for Lark's Earley engine.

Provides prediction memoization, originator indexing, precomputed Earley states,
static FIRST1 lookahead pruning, thread-local per-parse state isolation, and
iterative SPPF-to-CST priority/tree transformation (``_fast_compute_priorities``
and ``_fast_forest_to_parse_tree``).
"""

from __future__ import annotations

import inspect
import os
import re
import threading
import warnings
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Iterator
from typing import TYPE_CHECKING, Any

from lark import Lark
from lark.exceptions import UnexpectedCharacters, UnexpectedEOF
from lark.grammar import NonTerminal
from lark.lexer import Token
from lark.utils import OrderedSet, dedup_list
from lark.visitors import Discard

__all__ = ["optimize_earley_parser", "regex_first_chars"]

if TYPE_CHECKING:
    from lark.parsers.earley_common import Item as _ItemBase

    Item: Any = _ItemBase
else:
    try:
        from lark.parsers.earley_common import Item

        _ItemBase = Item
    except ImportError:  # pragma: no cover - Lark internal fallback
        Item = None
        _ItemBase = object

try:
    from lark.parsers.earley_forest import (
        ForestSumVisitor,
        ForestToParseTree,
        PackedNode,
        StableSymbolNode,
        SymbolNode,
        TokenNode,
    )
except ImportError:  # pragma: no cover - Lark internal fallback
    ForestSumVisitor = None  # type: ignore[assignment, misc]
    ForestToParseTree = None  # type: ignore[assignment, misc]
    PackedNode = None  # type: ignore[assignment, misc]
    StableSymbolNode = None  # type: ignore[assignment, misc]
    SymbolNode = None  # type: ignore[assignment, misc]
    TokenNode = None  # type: ignore[assignment, misc]


_EMPTY: tuple[Any, ...] = ()


class _FastOrderedSet:
    """Slotted drop-in for ``lark.utils.OrderedSet`` with sentinel empty default (PR 1)."""

    __slots__ = ("d",)

    def __init__(self, items: Iterable[Any] = _EMPTY) -> None:
        self.d: dict[Any, None] = {} if items is _EMPTY else dict.fromkeys(items)

    def __contains__(self, item: Any) -> bool:
        return item in self.d

    def add(self, item: Any) -> None:
        self.d[item] = None

    def __iter__(self) -> Iterator[Any]:
        return iter(self.d)

    def remove(self, item: Any) -> None:
        del self.d[item]

    def __bool__(self) -> bool:
        return bool(self.d)

    def __len__(self) -> int:
        return len(self.d)

    def __repr__(self) -> str:
        return f"OrderedSet({', '.join(map(repr, self))})"


if StableSymbolNode is not None:

    class _FastStableSymbolNode(StableSymbolNode):
        """``StableSymbolNode`` with slotted ``_FastOrderedSet`` and lazy ``paths`` (PR 1)."""

        __slots__ = ()
        Set: Any = _FastOrderedSet

        def __init__(self, s: Any, start: int, end: int) -> None:
            self.s = s
            self.start = start
            self.end = end
            self._children: Any = _FastOrderedSet()
            self.paths: Any = None
            self.paths_loaded = True
            self.priority = float("-inf")
            self.is_intermediate = type(s) is tuple

        def add_path(self, transitive: Any, node: Any) -> None:
            if self.paths is None:
                self.paths = _FastOrderedSet()
            self.paths.add((transitive, node))
            self.paths_loaded = False

        def load_paths(self) -> None:
            if self.paths:
                super().load_paths()  # type: ignore[no-untyped-call]
            else:
                self.paths_loaded = True
else:  # pragma: no cover - Lark internal fallback
    _FastStableSymbolNode = None  # type: ignore[assignment, misc]


def _lark_has_pr1_ordered_set_and_lazy_paths() -> bool:
    """Return True if stock Lark already provides slotted OrderedSet and lazy SymbolNode.paths."""
    if SymbolNode is None:
        return False
    has_slots = "__slots__" in vars(OrderedSet)
    if not has_slots:
        return False
    try:
        sym_cls: Any = SymbolNode
        probe = sym_cls(NonTerminal("_probe"), 0, 0)
        return probe.paths is None
    except Exception:  # pragma: no cover
        return False


def _lark_has_pr2_iterative_sum_visitor() -> bool:
    """Return True if stock Lark's ForestSumVisitor computes priorities iteratively without ForestVisitor reflection."""
    if ForestSumVisitor is None or SymbolNode is None or PackedNode is None:
        return False
    try:
        sym_cls: Any = SymbolNode
        packed_cls: Any = PackedNode
        fsv_cls: Any = ForestSumVisitor
        probe = sym_cls(NonTerminal("_probe"), 0, 1)
        rule = type(
            "_Rule", (), {"options": type("_Opt", (), {"priority": 1})(), "order": 0}
        )()
        probe._children.add(
            packed_cls(probe, NonTerminal("_probe"), rule, 0, None, None)
        )
        fsv = fsv_cls()
        visited_reflectively: list[bool] = []
        fsv.visit_symbol_node_in = lambda _n: visited_reflectively.append(True)
        fsv.visit(probe)
        return bool(probe.priority == 1 and not visited_reflectively)
    except Exception:  # pragma: no cover
        return False


def _lark_has_pr3_iterative_forest_to_parse_tree() -> bool:
    """Return True if stock Lark's ForestToParseTree transforms acyclic SPPFs without ForestVisitor reflection."""
    if ForestToParseTree is None or SymbolNode is None or PackedNode is None:
        return False
    try:
        from lark import Tree

        sym_cls: Any = SymbolNode
        packed_cls: Any = PackedNode
        fpt_cls: Any = ForestToParseTree
        probe = sym_cls(NonTerminal("_probe"), 0, 1)
        rule = object()
        probe._children.add(
            packed_cls(probe, NonTerminal("_probe"), rule, 0, None, None)
        )
        ft = fpt_cls(Tree, {rule: list}, None, True, False)
        visited_reflectively: list[bool] = []
        ft.visit_symbol_node_in = lambda _n: visited_reflectively.append(True)
        res = ft.transform(probe)
        return bool(res == [] and not visited_reflectively)
    except Exception:  # pragma: no cover
        return False


def _lark_has_pr4_earley_chart_optimizations(parser_impl: Any = None) -> bool:
    """Return True if stock Lark provides precomputed Earley item states or prediction/originator caches."""
    if Item is None:
        return False
    item_slots = getattr(Item, "__slots__", ())
    if "_state" in item_slots or hasattr(Item, "from_state"):
        return True
    if parser_impl is not None and (
        hasattr(parser_impl, "_predicted_states")
        or hasattr(parser_impl, "_waiting_by_col")
    ):
        return True
    try:
        from lark.parsers.earley import Parser as EarleyParser

        init_code = getattr(EarleyParser.__init__, "__code__", None)
        if init_code is not None and "_predicted_states" in init_code.co_names:
            return True
    except Exception:  # pragma: no cover
        pass
    return False


class _EarleyState:
    """Precomputed Earley item state shared across chart columns."""

    __slots__ = (
        "sid_shifted",
        "rule",
        "ptr",
        "is_complete",
        "s",
        "s_sid",
        "expect",
        "expect_sid",
        "origin",
        "origin_sid",
        "previous",
        "is_term",
        "is_nt",
        "next_state",
    )

    def __init__(
        self,
        sid: int,
        rule: Any,
        ptr: int,
        terminals: Any,
        non_terminals: Any,
        sym_to_id: dict[Any, int],
        next_sym_id: list[int],
    ) -> None:
        exp_len = len(rule.expansion)
        self.sid_shifted = sid << 30
        self.rule = rule
        self.ptr = ptr
        self.is_complete = exp_len == ptr
        if self.is_complete:
            self.s = rule.origin
            self.expect = None
            self.expect_sid = -1
        else:
            self.s = (rule, ptr)
            exp = rule.expansion[ptr]
            self.expect = exp
            exp_id = sym_to_id.get(exp)
            if exp_id is None:
                exp_id = next_sym_id[0]
                next_sym_id[0] += 1
                sym_to_id[exp] = exp_id
            self.expect_sid = exp_id

        s_id = sym_to_id.get(self.s)
        if s_id is None:
            s_id = next_sym_id[0]
            next_sym_id[0] += 1
            sym_to_id[self.s] = s_id
        self.s_sid = s_id

        orig = rule.origin
        self.origin = orig
        orig_id = sym_to_id.get(orig)
        if orig_id is None:
            orig_id = next_sym_id[0]
            next_sym_id[0] += 1
            sym_to_id[orig] = orig_id
        self.origin_sid = orig_id

        self.previous = rule.expansion[ptr - 1] if ptr > 0 and exp_len else None
        self.is_term = self.expect in terminals
        self.is_nt = self.expect in non_terminals
        self.next_state: _EarleyState | None = None


_FAST_ITEM_EXTRA_SLOTS: tuple[str, ...] = tuple(
    s for s in ("_state", "_key") if s not in getattr(_ItemBase, "__slots__", ())
)


class _FastItem(_ItemBase):
    """Lightweight Earley Item using precomputed state and an integer identity key."""

    __slots__ = _FAST_ITEM_EXTRA_SLOTS

    _state: _EarleyState
    _key: int

    def advance(self) -> _FastItem:
        ns = self._state.next_state
        assert ns is not None
        start = self.start
        it = object.__new__(_FastItem)
        it._state = ns
        it.rule = ns.rule
        it.ptr = ns.ptr
        it.start = start
        it.is_complete = ns.is_complete
        it.s = ns.s
        it.expect = ns.expect
        it.previous = ns.previous
        it.node = None
        k = ns.sid_shifted | start
        it._key = k
        it._hash = k
        return it

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if type(other) is _FastItem:
            return self._key == other._key
        if isinstance(other, Item):
            return bool(
                self.s == other.s
                and self.start == other.start
                and self.rule == other.rule
            )
        return False

    def __hash__(self) -> int:
        return self._hash


def regex_first_chars(pattern: str, flags: int = 0) -> frozenset[str] | None:
    """
    Compute a conservative FIRST1 character set for a regular expression pattern.

    *Parameters:*

    `pattern`:: Regular expression pattern string.
    `flags`:: Optional `re` flag bitmask (e.g. `re.IGNORECASE`).

    *Returns:*

    A `frozenset` of possible leading characters, or `None` if any character may match.
    """
    try:
        import re._parser as sre_parse
    except ImportError:
        try:
            import sre_parse
        except ImportError:
            return None

    try:
        parsed = sre_parse.parse(pattern, flags)
    except Exception:
        return None

    ignorecase = bool(flags & re.IGNORECASE)

    def _expand_char(code: int) -> set[str]:
        ch = chr(code)
        if ignorecase:
            return {ch.lower(), ch.upper()}
        return {ch}

    def _from_seq(seq: Any) -> tuple[set[str] | None, bool]:
        acc: set[str] | None = set()
        for op, av in seq:
            if op is sre_parse.LITERAL:
                if acc is not None:
                    acc.update(_expand_char(av))
                return acc, False
            elif op is sre_parse.IN:
                if av and av[0][0] is sre_parse.NEGATE:
                    return None, False
                chars: set[str] = set()
                for sub_op, sub_av in av:
                    if sub_op is sre_parse.LITERAL:
                        chars.update(_expand_char(sub_av))
                    elif sub_op is sre_parse.RANGE:
                        lo, hi = sub_av
                        if hi - lo > 128:
                            return None, False
                        for c in range(lo, hi + 1):
                            chars.update(_expand_char(c))
                    elif sub_op is sre_parse.CATEGORY:
                        if sub_av is sre_parse.CATEGORY_DIGIT:
                            chars.update("0123456789")
                        elif sub_av is sre_parse.CATEGORY_SPACE:
                            chars.update(" \t\n\r\f\v")
                        else:
                            return None, False
                    else:
                        return None, False
                if acc is not None:
                    acc.update(chars)
                return acc, False
            elif op is sre_parse.BRANCH:
                branch_chars: set[str] | None = set()
                any_empty = False
                for branch in av[1]:
                    b_chars, b_empty = _from_seq(branch)
                    if b_chars is None:
                        branch_chars = None
                    elif branch_chars is not None:
                        branch_chars.update(b_chars)
                    if b_empty:
                        any_empty = True
                if branch_chars is None:
                    acc = None
                elif acc is not None:
                    acc.update(branch_chars)
                if not any_empty:
                    return acc, False
            elif op is sre_parse.SUBPATTERN:
                sub_chars, sub_empty = _from_seq(av[3])
                if sub_chars is None:
                    acc = None
                elif acc is not None:
                    acc.update(sub_chars)
                if not sub_empty:
                    return acc, False
            elif op in (sre_parse.MAX_REPEAT, sre_parse.MIN_REPEAT):
                min_r, _max_r, sub = av
                sub_chars, sub_empty = _from_seq(sub)
                if sub_chars is None:
                    acc = None
                elif acc is not None:
                    acc.update(sub_chars)
                if min_r > 0 and not sub_empty:
                    return acc, False
            elif op in (sre_parse.AT, sre_parse.ASSERT, sre_parse.ASSERT_NOT):
                continue
            else:
                return None, False
        return acc, True

    chars, can_empty = _from_seq(parsed)
    if can_empty or chars is None:
        return None
    return frozenset(chars)


def _check_earley_capabilities(parser_impl: Any) -> str | None:
    """Verify private Lark Earley internals match expected contracts."""
    for attr in (
        "predict_and_complete",
        "_parse",
        "predictions",
        "TERMINALS",
        "NON_TERMINALS",
        "SymbolNode",
    ):
        if not hasattr(parser_impl, attr):
            return f"missing {attr!r} on Earley parser"
    try:
        params = list(
            inspect.signature(parser_impl.predict_and_complete).parameters.values()
        )
    except (TypeError, ValueError) as exc:
        return f"cannot inspect predict_and_complete signature: {exc}"
    if len(params) != 5:
        return f"expected 5 parameters on predict_and_complete, found {len(params)}"
    sym_node = parser_impl.SymbolNode
    if not hasattr(sym_node, "add_family") or not hasattr(sym_node, "add_path"):
        return "SymbolNode missing add_family or add_path"
    return None


_NO_DATA = object()


def _packed_sort_key(pn: Any) -> tuple[bool, float, int]:
    """Sort key matching Lark's ``PackedNode.sort_key`` without property overhead."""
    return (pn.left is None and pn.right is None, -pn.priority, pn.rule.order)


def _check_sppf_capabilities(parser_impl: Any) -> str | None:
    """Verify private Lark SPPF internals match expected contracts."""
    if (
        ForestToParseTree is None
        or ForestSumVisitor is None
        or PackedNode is None
        or SymbolNode is None
        or TokenNode is None
    ):
        return "lark.parsers.earley_forest internals unavailable"
    for attr in (
        "parse",
        "Set",
        "Tree",
        "callbacks",
        "resolve_ambiguity",
        "forest_sum_visitor",
        "debug",
    ):
        if not hasattr(parser_impl, attr):
            return f"missing {attr!r} on Earley parser"
    for attr in (
        "_children",
        "paths_loaded",
        "load_paths",
        "is_intermediate",
        "priority",
    ):
        if not hasattr(SymbolNode, attr):
            return f"SymbolNode missing {attr!r}"
    for attr in ("left", "right", "parent", "rule", "priority"):
        if not hasattr(PackedNode, attr):
            return f"PackedNode missing {attr!r}"
    for attr in ("token", "priority"):
        if not hasattr(TokenNode, attr):
            return f"TokenNode missing {attr!r}"
    return None


_NEG_INF = float("-inf")


def _is_env_flag_set(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


def _fast_compute_priorities(root: Any) -> None:
    """Iterative equivalent of ``ForestSumVisitor().visit(root)`` using ``node.priority`` slot memoization."""
    neg_inf = _NEG_INF
    if root.priority != neg_inf:
        return
    visiting: set[int] = set()
    cycle_seen: set[int] | None = None
    stack: list[tuple[Any, bool]] = [(root, False)]
    stack_append = stack.append
    stack_pop = stack.pop
    visiting_add = visiting.add
    visiting_discard = visiting.discard
    packed_node_cls = PackedNode
    token_node_cls = TokenNode

    while stack:
        node, is_exit = stack_pop()
        if is_exit:
            visiting_discard(id(node))
            if type(node) is packed_node_cls:
                rule_opts = node.rule.options
                p = (
                    rule_opts.priority
                    if (not node.parent.is_intermediate and rule_opts.priority)
                    else 0
                )
                right = node.right
                if right is not None:
                    p += right.priority
                left = node.left
                if left is not None:
                    p += left.priority
                node.priority = p
            else:
                children = node._children
                if len(children) == 1:
                    node.priority = next(iter(children)).priority
                else:
                    best = neg_inf
                    for c in children:
                        cp = c.priority
                        if cp > best:
                            best = cp
                    node.priority = best
            if cycle_seen is not None and node.priority == neg_inf:
                cycle_seen.add(id(node))
            continue

        if node.priority != neg_inf:
            continue
        nid = id(node)
        if nid in visiting:
            if cycle_seen is None:
                cycle_seen = set()
            continue
        if cycle_seen is not None and nid in cycle_seen:
            continue
        if type(node) is token_node_cls:
            continue
        visiting_add(nid)
        stack_append((node, True))
        if type(node) is packed_node_cls:
            right = node.right
            if right is not None and right.priority == neg_inf:
                stack_append((right, False))
            left = node.left
            if left is not None and left.priority == neg_inf:
                stack_append((left, False))
        else:
            if not node.paths_loaded:
                node.load_paths()
            for child in node._children:
                if child.priority == neg_inf:
                    stack_append((child, False))


def _score_ambiguous_subtrees(root: Any) -> None:
    """Run ``_fast_compute_priorities`` only on subtrees rooted at ambiguous ``SymbolNode``s (PR 2)."""
    neg_inf = _NEG_INF
    seen: set[int] = set()
    stack: list[Any] = [root]
    token_node_cls = TokenNode
    symbol_node_cls: Any = SymbolNode
    while stack:
        node = stack.pop()
        nid = id(node)
        if nid in seen or type(node) is token_node_cls:
            continue
        seen.add(nid)
        if isinstance(node, symbol_node_cls):
            sym_node: Any = node
            if not sym_node.paths_loaded:
                sym_node.load_paths()
            children = sym_node._children
            if len(children) > 1:
                if sym_node.priority == neg_inf:
                    _fast_compute_priorities(sym_node)
                continue
            for child in children:
                stack.append(child)
        else:
            if node.right is not None:
                stack.append(node.right)
            if node.left is not None:
                stack.append(node.left)


def _fast_forest_to_parse_tree(
    root: Any,
    tree_class: Any,
    callbacks: dict[Any, Any],
    resolve_ambiguity: bool,
    *,
    lazy_priorities: bool = False,
) -> Any:
    """Iterative post-order SPPF-to-CST transform aligned with upstream PR 3 (``#1789``).

    Handles acyclic ``resolve_ambiguity=True`` SPPFs directly via parallel stacks,
    delegating ``resolve_ambiguity=False`` and cyclic SPPFs to Lark's
    ``ForestToParseTree`` for exact stock semantics (scoring once before cycle
    fallback when ``lazy_priorities=True``).
    """
    if not resolve_ambiguity:
        fpt_cls: Any = ForestToParseTree
        return fpt_cls(tree_class, callbacks, None, False, True).transform(root)

    neg_inf = _NEG_INF
    token_node_cls = TokenNode
    symbol_node_cls: Any = SymbolNode
    no_data = _NO_DATA
    nodes: list[Any] = [root]
    expanded: list[bool] = [False]
    results: list[Any] = []
    in_progress: set[int] = set()
    nodes_append = nodes.append
    nodes_pop = nodes.pop
    exp_append = expanded.append
    exp_pop = expanded.pop
    res_append = results.append
    res_pop = results.pop
    in_progress_add = in_progress.add
    in_progress_discard = in_progress.discard

    while nodes:
        node = nodes_pop()
        if type(node) is token_node_cls:
            exp_pop()
            res_append(node.token)
            continue

        if not exp_pop():
            if isinstance(node, symbol_node_cls):
                nid = id(node)
                if nid in in_progress:
                    if lazy_priorities:
                        _fast_compute_priorities(root)
                    fpt_cls = ForestToParseTree
                    return fpt_cls(tree_class, callbacks, None, True, False).transform(
                        root
                    )
                if not node.paths_loaded:
                    node.load_paths()
                raw = node._children
                if not raw:
                    res_append(Discard)
                    continue
                in_progress_add(nid)
                if len(raw) == 1:
                    packed = next(iter(raw))
                else:
                    if lazy_priorities and node.priority == neg_inf:
                        _fast_compute_priorities(node)
                    packed = min(raw, key=_packed_sort_key)
                nodes_append(node)
                exp_append(True)
                nodes_append(packed)
                exp_append(False)
            else:
                nodes_append(node)
                exp_append(True)
                right = node.right
                if right is not None:
                    nodes_append(right)
                    exp_append(False)
                left = node.left
                if left is not None:
                    nodes_append(left)
                    exp_append(False)
        elif isinstance(node, symbol_node_cls):
            in_progress_discard(id(node))
            val = res_pop()
            if val is Discard or node.is_intermediate:
                res_append(val)
            else:
                if getattr(val, "data", None) == "_ambig":
                    collapsed: list[Any] = list(val.children)
                    val = (
                        tree_class("_ambig", collapsed)
                        if len(collapsed) > 1
                        else (collapsed[0] if collapsed else Discard)
                    )
                res_append(val)
        else:
            rval = res_pop() if node.right is not None else no_data
            lval = res_pop() if node.left is not None else no_data
            children_out: list[Any] = []
            if lval is not no_data and lval is not Discard:
                if node.left.is_intermediate and isinstance(lval, list):
                    children_out.extend(lval)
                else:
                    children_out.append(lval)
            if rval is not no_data and rval is not Discard:
                children_out.append(rval)
            transformed = (
                children_out
                if node.parent.is_intermediate
                else callbacks[node.rule](children_out)
            )
            res_append(transformed)

    res = results[0] if results else Discard
    return None if res is Discard else res


def _apply_pr4_chart_optimizations(
    lark_parser: Lark,
    parser_impl: Any,
    *,
    enable_first1: bool = True,
) -> Callable[[Any, Any, Any, Any], None]:
    """Install precomputed Earley states, lazy originator indexing, and optional FIRST1 lookahead (PR 4)."""

    terminals = parser_impl.TERMINALS
    non_terminals = parser_impl.NON_TERMINALS
    predictions = parser_impl.predictions
    symbol_node = parser_impl.SymbolNode

    state_map: dict[tuple[int, int], _EarleyState] = {}
    sym_to_id: dict[Any, int] = {}
    next_sid = [1]
    next_sym_id = [0]

    def get_sym_id(sym: Any) -> int:
        sid_val = sym_to_id.get(sym)
        if sid_val is None:
            sid_val = next_sym_id[0]
            next_sym_id[0] += 1
            sym_to_id[sym] = sid_val
        return sid_val

    def get_state(rule: Any, ptr: int) -> _EarleyState:
        k = (id(rule), ptr)
        st = state_map.get(k)
        if st is not None:
            return st
        exp_len = len(rule.expansion)
        prev_st: _EarleyState | None = None
        for p_idx in range(exp_len, -1, -1):
            pk = (id(rule), p_idx)
            cur = state_map.get(pk)
            if cur is None:
                cur = _EarleyState(
                    next_sid[0],
                    rule,
                    p_idx,
                    terminals,
                    non_terminals,
                    sym_to_id,
                    next_sym_id,
                )
                next_sid[0] += 1
                cur.next_state = prev_st
                state_map[pk] = cur
            prev_st = cur
        return state_map[k]

    # Precompute conservative static FIRST1 sets only when FIRST1 lookahead is enabled.
    term_first: dict[str, frozenset[str] | None] = {}
    nullable: dict[Any, bool] = {}
    nt_first: dict[Any, frozenset[str] | None] = {}
    if enable_first1:
        for tdef in getattr(lark_parser, "terminals", ()):
            pat = tdef.pattern.to_regexp()
            fl = 0
            for f in tdef.pattern.flags:
                fl |= getattr(re, f.upper(), 0)
            term_first[tdef.name] = regex_first_chars(pat, fl)

        nullable = {nt: False for nt in predictions}
        changed = True
        while changed:
            changed = False
            for nt, rules in predictions.items():
                if nullable[nt]:
                    continue
                for r in rules:
                    if all((s in nullable and nullable[s]) for s in r.expansion):
                        nullable[nt] = True
                        changed = True
                        break

        nt_first = {nt: frozenset() for nt in predictions}
        changed = True
        while changed:
            changed = False
            for nt, rules in predictions.items():
                if nt_first[nt] is None:
                    continue
                cur = set(nt_first[nt])  # type: ignore[arg-type]
                became_any = False
                for r in rules:
                    if not r.expansion:
                        became_any = True
                        break
                    all_null = True
                    for s in r.expansion:
                        if s in predictions:
                            sf = nt_first[s]
                            if sf is None:
                                became_any = True
                                break
                            cur.update(sf)
                            if not nullable[s]:
                                all_null = False
                                break
                        else:
                            tf = term_first.get(s.name, None)
                            if tf is None:
                                became_any = True
                                break
                            cur.update(tf)
                            all_null = False
                            break
                    if became_any or all_null:
                        became_any = True
                        break
                if became_any:
                    nt_first[nt] = None
                    changed = True
                else:
                    new_fs = frozenset(cur)
                    if new_fs != nt_first[nt]:
                        nt_first[nt] = new_fs
                        changed = True

    def _rule_first(rule: Any) -> frozenset[str] | None:
        if not enable_first1 or not rule.expansion:
            return None
        acc: set[str] = set()
        for s in rule.expansion:
            if s in predictions:
                sf = nt_first[s]
                if sf is None:
                    return None
                acc.update(sf)
                if not nullable[s]:
                    return frozenset(acc)
            else:
                tf = term_first.get(s.name, None)
                if tf is None:
                    return None
                acc.update(tf)
                return frozenset(acc)
        return None

    # pred_cache[sid] = (t_all, nt_all, e_states, t_always, t_by_char, nt_always, nt_by_char)
    pred_cache: dict[
        int,
        tuple[
            tuple[_EarleyState, ...],
            tuple[_EarleyState, ...],
            tuple[_EarleyState, ...],
            tuple[_EarleyState, ...],
            dict[str, tuple[_EarleyState, ...]],
            tuple[_EarleyState, ...],
            dict[str, tuple[_EarleyState, ...]],
        ],
    ] = {}
    for nt, rules in predictions.items():
        t_list: list[_EarleyState] = []
        nt_list: list[_EarleyState] = []
        e_list: list[_EarleyState] = []
        t_always_list: list[_EarleyState] = []
        t_char_map: dict[str, list[_EarleyState]] = defaultdict(list)
        nt_always_list: list[_EarleyState] = []
        nt_char_map: dict[str, list[_EarleyState]] = defaultdict(list)
        for r in rules:
            st = get_state(r, 0)
            rf = _rule_first(r)
            if st.is_term:
                t_list.append(st)
                if rf is None:
                    t_always_list.append(st)
                else:
                    for ch in rf:
                        t_char_map[ch].append(st)
            elif st.is_complete:
                e_list.append(st)
            else:
                nt_list.append(st)
                if rf is None:
                    nt_always_list.append(st)
                else:
                    for ch in rf:
                        nt_char_map[ch].append(st)
        pred_cache[get_sym_id(nt)] = (
            tuple(t_list),
            tuple(nt_list),
            tuple(e_list),
            tuple(t_always_list),
            {ch: tuple(sts) for ch, sts in t_char_map.items()},
            tuple(nt_always_list),
            {ch: tuple(sts) for ch, sts in nt_char_map.items()},
        )

    new_fast_item = object.__new__

    def make_item(
        st: _EarleyState, start: int, key: int, node: Any = None
    ) -> _FastItem:
        it = new_fast_item(_FastItem)
        it._state = st
        it.rule = st.rule
        it.ptr = st.ptr
        it.start = start
        it.is_complete = st.is_complete
        it.s = st.s
        it.expect = st.expect
        it.previous = st.previous
        it.node = node
        it._key = key
        it._hash = key
        return it

    local_state = threading.local()

    def fast_predict_and_complete(
        i: int,
        to_scan: Any,
        columns: list[Any],
        transitives: list[Any],
        node_cache: dict[Any, Any],
        waiting_by_col: dict[int, dict[int, list[Any]]] | None = None,
    ) -> None:
        column = columns[i]
        if not column:
            return

        if waiting_by_col is None:
            waiting_by_col = getattr(local_state, "waiting_by_col", None)

        if enable_first1:
            txt: str | None = getattr(local_state, "current_text", None)
            lookahead: str | None = (
                (txt[i] if i < len(txt) else "") if txt is not None else None
            )
        else:
            lookahead = None

        held_completions: dict[int, Any] = {}
        predicted: set[int] = set()
        col_seen: set[int] = set()
        scan_seen: set[int] = set()

        # Pre-bind hot-loop variables to function locals before iterating
        fast_item_type = _FastItem
        get_state_fn = get_state
        get_sym_id_fn = get_sym_id
        make_item_fn = make_item
        sym_node = symbol_node
        non_terms = non_terminals
        node_cache_get = node_cache.get
        pred_cache_get = pred_cache.get
        col_seen_add = col_seen.add
        scan_seen_add = scan_seen.add
        predicted_add = predicted.add
        col_add = column.add
        scan_add = to_scan.add

        for it in to_scan:
            if type(it) is fast_item_type:
                scan_seen_add(it._key)
            else:
                scan_seen_add(get_state_fn(it.rule, it.ptr).sid_shifted | it.start)

        for it in column:
            if type(it) is fast_item_type:
                col_seen_add(it._key)
            else:
                col_seen_add(get_state_fn(it.rule, it.ptr).sid_shifted | it.start)

        items = deque(column)
        items_pop = items.pop
        items_append = items.append

        while items:
            item = items_pop()

            if item.is_complete:
                item_node = item.node
                if item_node is None:
                    label = (item.s, item.start, i)
                    item_node = node_cache_get(label)
                    if item_node is None:
                        item_node = sym_node(*label)
                        node_cache[label] = item_node
                    item.node = item_node
                    item_node.add_family(item.s, item.rule, item.start, None, None)

                # Joop Leo right-recursion completer guard (matches upstream PR 4)
                if (
                    transitives[item.start]
                    and item.rule.origin in transitives[item.start]
                ):
                    transitive = transitives[item.start][item.s]
                    if transitive.previous in transitives[transitive.column]:
                        root_transitive = transitives[transitive.column][
                            transitive.previous
                        ]
                    else:
                        root_transitive = transitive
                    new_item = Item(transitive.rule, transitive.ptr, transitive.start)
                    label = (root_transitive.s, root_transitive.start, i)
                    new_item.node = node_cache_get(label)
                    if new_item.node is None:
                        new_item.node = sym_node(*label)
                        node_cache[label] = new_item.node
                    new_item.node.add_path(root_transitive, item_node)
                    if new_item.expect in terminals:
                        scan_add(new_item)
                    elif new_item not in column:
                        col_add(new_item)
                        items_append(new_item)
                    continue

                is_empty_item = item.start == i
                if is_empty_item:
                    orig_sid = (
                        item._state.origin_sid
                        if type(item) is fast_item_type
                        else get_sym_id_fn(item.rule.origin)
                    )
                    held_completions[orig_sid] = item_node

                s_sid = (
                    item._state.s_sid
                    if type(item) is fast_item_type
                    else get_sym_id_fn(item.s)
                )
                start_col = columns[item.start]
                # Align with PR 4: lazily index completed columns >= 64 items.
                if (
                    waiting_by_col is not None
                    and not is_empty_item
                    and len(start_col) >= 64
                ):
                    start_waiting = waiting_by_col.get(item.start)
                    if start_waiting is None:
                        start_waiting = {}
                        for orig in start_col:
                            exp_id = (
                                orig._state.expect_sid
                                if type(orig) is fast_item_type
                                else (
                                    get_sym_id_fn(orig.expect)
                                    if orig.expect is not None
                                    else -1
                                )
                            )
                            if exp_id >= 0:
                                bucket = start_waiting.get(exp_id)
                                if bucket is None:
                                    start_waiting[exp_id] = [orig]
                                else:
                                    bucket.append(orig)
                        waiting_by_col[item.start] = start_waiting
                    originators: Any = start_waiting.get(s_sid, ())
                else:
                    originators = [
                        orig
                        for orig in start_col
                        if (
                            orig._state.expect_sid == s_sid
                            if type(orig) is fast_item_type
                            else (
                                orig.expect is not None
                                and get_sym_id_fn(orig.expect) == s_sid
                            )
                        )
                    ]

                for originator in originators:
                    if type(originator) is fast_item_type:
                        next_st = originator._state.next_state
                        if next_st is None:
                            continue
                        st = next_st
                    else:
                        st = get_state_fn(originator.rule, originator.ptr + 1)
                    orig_start = originator.start
                    label = (st.s, orig_start, i)
                    node = node_cache_get(label)
                    if node is None:
                        node = sym_node(*label)
                        node_cache[label] = node
                    node.add_family(st.s, st.rule, i, originator.node, item_node)
                    key = st.sid_shifted | orig_start
                    if st.is_term:
                        if key not in scan_seen:
                            scan_seen_add(key)
                            scan_add(make_item_fn(st, orig_start, key, node))
                    elif key not in col_seen:
                        col_seen_add(key)
                        ni = make_item_fn(st, orig_start, key, node)
                        col_add(ni)
                        items_append(ni)

            elif (
                item._state.is_nt
                if type(item) is fast_item_type
                else item.expect in non_terms
            ):
                exp_sid = (
                    item._state.expect_sid
                    if type(item) is fast_item_type
                    else get_sym_id_fn(item.expect)
                )
                # Align with PR 4: ptr == 0 items entered via full prediction closure.
                if item.ptr and exp_sid not in predicted:
                    predicted_add(exp_sid)
                    cached_pred = pred_cache_get(exp_sid)
                    if cached_pred is not None:
                        (
                            t_all,
                            nt_all,
                            e_states,
                            t_always,
                            t_by_char,
                            nt_always,
                            nt_by_char,
                        ) = cached_pred
                        if lookahead is not None:
                            for st in t_always:
                                key = st.sid_shifted | i
                                if key not in scan_seen:
                                    scan_seen_add(key)
                                    scan_add(make_item_fn(st, i, key))
                            t_extra = t_by_char.get(lookahead)
                            if t_extra is not None:
                                for st in t_extra:
                                    key = st.sid_shifted | i
                                    if key not in scan_seen:
                                        scan_seen_add(key)
                                        scan_add(make_item_fn(st, i, key))
                            for st in nt_always:
                                key = st.sid_shifted | i
                                if key not in col_seen:
                                    col_seen_add(key)
                                    ni = make_item_fn(st, i, key)
                                    col_add(ni)
                                    items_append(ni)
                            nt_extra = nt_by_char.get(lookahead)
                            if nt_extra is not None:
                                for st in nt_extra:
                                    key = st.sid_shifted | i
                                    if key not in col_seen:
                                        col_seen_add(key)
                                        ni = make_item_fn(st, i, key)
                                        col_add(ni)
                                        items_append(ni)
                        else:
                            for st in t_all:
                                key = st.sid_shifted | i
                                if key not in scan_seen:
                                    scan_seen_add(key)
                                    scan_add(make_item_fn(st, i, key))
                            for st in nt_all:
                                key = st.sid_shifted | i
                                if key not in col_seen:
                                    col_seen_add(key)
                                    ni = make_item_fn(st, i, key)
                                    col_add(ni)
                                    items_append(ni)
                        for st in e_states:
                            key = st.sid_shifted | i
                            if key not in col_seen:
                                col_seen_add(key)
                                ni = make_item_fn(st, i, key)
                                col_add(ni)
                                items_append(ni)

                if exp_sid in held_completions:
                    if type(item) is fast_item_type:
                        next_st = item._state.next_state
                        if next_st is None:
                            continue
                        st = next_st
                    else:
                        st = get_state_fn(item.rule, item.ptr + 1)
                    it_start = item.start
                    label = (st.s, it_start, i)
                    node = node_cache_get(label)
                    if node is None:
                        node = sym_node(*label)
                        node_cache[label] = node
                    node.add_family(
                        st.s, st.rule, it_start, item.node, held_completions[exp_sid]
                    )
                    key = st.sid_shifted | it_start
                    if st.is_term:
                        if key not in scan_seen:
                            scan_seen_add(key)
                            scan_add(make_item_fn(st, it_start, key, node))
                    elif key not in col_seen:
                        col_seen_add(key)
                        ni = make_item_fn(st, it_start, key, node)
                        col_add(ni)
                        items_append(ni)

    orig_parse = getattr(parser_impl, "_parse", None)
    has_xearley = (
        TokenNode is not None
        and hasattr(parser_impl, "lexer_conf")
        and hasattr(parser_impl, "term_matcher")
        and hasattr(parser_impl, "ignore")
        and hasattr(parser_impl, "complete_lex")
        and hasattr(parser_impl, "Set")
    )
    if has_xearley:
        match_fn = parser_impl.term_matcher
        terminals_by_name = parser_impl.lexer_conf.terminals_by_name
        ignore_tokens = parser_impl.ignore
        complete_lex = parser_impl.complete_lex
        set_cls = parser_impl.Set
        tok_node_cls: Any = TokenNode
        fast_item_cls = _FastItem
        sym_node_cls = symbol_node
        terms_set = terminals
        token_cls = Token
        make_item_fn = make_item
        get_state_fn = get_state

        def _xearley_parse(
            stream: Any, columns: Any, to_scan: Any, start_symbol: Any = None
        ) -> Any:
            """Aligned ``xearley.Parser._parse`` with PR 4 scan/match_cache/waiting_by_col."""
            prev_txt: str | None = None
            if enable_first1:
                prev_txt = getattr(local_state, "current_text", None)
                if isinstance(stream, str):
                    local_state.current_text = stream
                    parser_impl._asciidoctrine_lookahead_hits = (
                        getattr(parser_impl, "_asciidoctrine_lookahead_hits", 0) + 1
                    )
                else:
                    local_state.current_text = None

            delayed_matches: dict[int, list[Any]] = defaultdict(list)
            transitives: list[dict[Any, Any]] = [{}]
            waiting_by_col: dict[int, dict[int, list[Any]]] = {}
            text_line = 1
            text_column = 1
            i = 0
            node_cache: dict[Any, Any] = {}
            pac_fn = parser_impl.predict_and_complete
            dm_pop = delayed_matches.pop

            try:
                for token in stream:
                    pac_fn(i, to_scan, columns, transitives, node_cache, waiting_by_col)

                    node_cache = {}
                    # 1) Match expected terminals without copying to_scan; memoize per-offset regex calls.
                    match_cache: dict[int, Any] | None = (
                        {} if len(to_scan) > 1 else None
                    )
                    for item in to_scan:
                        exp = item.expect
                        if match_cache is None:
                            m = match_fn(exp, stream, i)
                        else:
                            exp_id = id(exp)
                            if exp_id in match_cache:
                                m = match_cache[exp_id]
                            else:
                                m = match_cache[exp_id] = match_fn(exp, stream, i)
                        if m:
                            t = token_cls(
                                exp.name, m.group(0), i, text_line, text_column
                            )
                            delayed_matches[m.end()].append((item, i, t))
                            if complete_lex:
                                s = m.group(0)
                                for j in range(1, len(s)):
                                    m2 = match_fn(exp, s[:-j])
                                    if m2:
                                        t2 = token_cls(
                                            exp.name,
                                            m2.group(0),
                                            i,
                                            text_line,
                                            text_column,
                                        )
                                        delayed_matches[i + m2.end()].append(
                                            (item, i, t2)
                                        )

                    # 2) Carry over ignored tokens if configured.
                    if ignore_tokens:
                        for x in ignore_tokens:
                            m = match_fn(x, stream, i)
                            if m:
                                end = m.end()
                                bucket = delayed_matches[end]
                                bucket.extend((item, i, None) for item in to_scan)
                                bucket.extend(
                                    (item, i, None)
                                    for item in columns[i]
                                    if item.is_complete and item.s == start_symbol
                                )

                    next_to_scan = set_cls()
                    next_set = set_cls()
                    columns.append(next_set)
                    transitives.append({})
                    nc_get = node_cache.get

                    # 3) Pop delayed matches for i+1 without allocating/deleting empty buckets.
                    for item, _start, tok in dm_pop(i + 1, ()):
                        if tok is not None:
                            tok.end_line = text_line
                            tok.end_column = text_column + 1
                            tok.end_pos = i + 1
                            new_item = item.advance()
                            label = (new_item.s, new_item.start, i + 1)
                            tok_node = tok_node_cls(tok, terminals_by_name[tok.type])
                            node = nc_get(label)
                            if node is None:
                                node = sym_node_cls(*label)
                                node_cache[label] = node
                            new_item.node = node
                            node.add_family(
                                new_item.s,
                                item.rule,
                                new_item.start,
                                item.node,
                                tok_node,
                            )
                        else:
                            if item.node is not None:
                                if type(item) is fast_item_cls:
                                    new_item = make_item_fn(
                                        item._state, item.start, item._key
                                    )
                                else:
                                    st_cp = get_state_fn(item.rule, item.ptr)
                                    new_item = make_item_fn(
                                        st_cp,
                                        item.start,
                                        st_cp.sid_shifted | item.start,
                                    )
                                label = (new_item.s, new_item.start, i + 1)
                                node = nc_get(label)
                                if node is None:
                                    node = sym_node_cls(*label)
                                    node_cache[label] = node
                                new_item.node = node
                                for child in item.node.children:
                                    node.add_family(
                                        new_item.s,
                                        child.rule,
                                        new_item.start,
                                        child.left,
                                        child.right,
                                    )
                            else:
                                new_item = item

                        if (
                            new_item._state.is_term
                            if type(new_item) is fast_item_cls
                            else new_item.expect in terms_set
                        ):
                            next_to_scan.add(new_item)
                        else:
                            next_set.add(new_item)

                    if not next_set and not delayed_matches and not next_to_scan:
                        considered_rules = sorted(
                            to_scan, key=lambda key: key.rule.origin.name
                        )
                        raise UnexpectedCharacters(  # type: ignore[no-untyped-call]
                            stream,
                            i,
                            text_line,
                            text_column,
                            {item.expect.name for item in to_scan},
                            set(to_scan),
                            state=frozenset(it.s for it in to_scan),
                            considered_rules=considered_rules,
                        )

                    to_scan = next_to_scan
                    if token == "\n":
                        text_line += 1
                        text_column = 1
                    else:
                        text_column += 1
                    i += 1

                pac_fn(i, to_scan, columns, transitives, node_cache, waiting_by_col)
                assert i == len(columns) - 1
                return to_scan
            finally:
                if enable_first1:
                    local_state.current_text = prev_txt

        parser_impl._parse = _xearley_parse
        parser_impl._asciidoctrine_xearley_optimized = True
    elif orig_parse is not None:

        def _parse_wrapper(lexer: Any, *args: Any, **kwargs: Any) -> Any:
            prev_waiting = getattr(local_state, "waiting_by_col", None)
            local_state.waiting_by_col = {}
            prev_txt: str | None = None
            if enable_first1:
                prev_txt = getattr(local_state, "current_text", None)
                if isinstance(lexer, str):
                    local_state.current_text = lexer
                    parser_impl._asciidoctrine_lookahead_hits = (
                        getattr(parser_impl, "_asciidoctrine_lookahead_hits", 0) + 1
                    )
                else:
                    st_obj = getattr(lexer, "state", None)
                    t_val = (
                        getattr(st_obj, "text", None)
                        if st_obj is not None
                        else getattr(lexer, "text", None)
                    )
                    if isinstance(t_val, str):
                        local_state.current_text = t_val
                        parser_impl._asciidoctrine_lookahead_hits = (
                            getattr(parser_impl, "_asciidoctrine_lookahead_hits", 0) + 1
                        )
                    else:
                        local_state.current_text = None
            try:
                return orig_parse(lexer, *args, **kwargs)
            finally:
                local_state.waiting_by_col = prev_waiting
                if enable_first1:
                    local_state.current_text = prev_txt

        parser_impl._parse = _parse_wrapper
        parser_impl._asciidoctrine_xearley_optimized = False

    def _seed_start_symbol(
        start_symbol: Any, col0: Any, to_scan: Any, lexer: Any
    ) -> None:
        p_pair = pred_cache.get(get_sym_id(start_symbol))
        if p_pair is None:
            for rule in predictions[start_symbol]:
                item = Item(rule, 0, 0)
                if item.expect in terminals:
                    to_scan.add(item)
                else:
                    col0.add(item)
            return
        t_all, nt_all, e_states, t_always, t_by_char, nt_always, nt_by_char = p_pair
        # Seed start_symbol using precomputed states (matches PR 4).
        if enable_first1:
            if isinstance(lexer, str):
                ch: str | None = lexer[0] if lexer else ""
            else:
                st_obj = getattr(lexer, "state", None)
                t_val = (
                    getattr(st_obj, "text", None)
                    if st_obj is not None
                    else getattr(lexer, "text", None)
                )
                ch = (t_val[0] if t_val else "") if isinstance(t_val, str) else None
        else:
            ch = None
        if ch is not None:
            for st in t_always:
                to_scan.add(make_item(st, 0, st.sid_shifted))
            t_extra = t_by_char.get(ch)
            if t_extra is not None:
                for st in t_extra:
                    to_scan.add(make_item(st, 0, st.sid_shifted))
            for st in nt_always:
                col0.add(make_item(st, 0, st.sid_shifted))
            nt_extra = nt_by_char.get(ch)
            if nt_extra is not None:
                for st in nt_extra:
                    col0.add(make_item(st, 0, st.sid_shifted))
        else:
            for st in t_all:
                to_scan.add(make_item(st, 0, st.sid_shifted))
            for st in nt_all:
                col0.add(make_item(st, 0, st.sid_shifted))
        for st in e_states:
            col0.add(make_item(st, 0, st.sid_shifted))

    parser_impl.predict_and_complete = fast_predict_and_complete
    parser_impl._asciidoctrine_optimized = True
    parser_impl._asciidoctrine_lookahead_hits = 0
    return _seed_start_symbol


def optimize_earley_parser(lark_parser: Lark) -> None:
    """
    Apply lossless prediction memoization, originator indexing, and precomputed states.

    Per-parse mutable state (`waiting_by_col`, `current_text`) is stored on
    `threading.local()` so cached `Lark` parsers can be shared safely across
    concurrent threads (`predict_and_complete()` also accepts an explicit
    6th `waiting_by_col` argument matching upstream PR 4).

    *Parameters:*

    `lark_parser`:: The `Lark` Earley parser instance to optimize in place.
    """
    if Item is None:
        warnings.warn(
            "Earley optimizer disabled: lark.parsers.earley_common.Item unavailable; "
            "falling back to unoptimized Lark.",
            RuntimeWarning,
            stacklevel=2,
        )
        return
    if os.environ.get("ASCIIDOCTRINE_NO_EARLEY_OPT", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return
    parser_impl = getattr(getattr(lark_parser, "parser", None), "parser", None)
    if parser_impl is None:
        return
    if getattr(parser_impl, "_asciidoctrine_configured", False) or getattr(
        parser_impl, "_asciidoctrine_optimized", False
    ):
        return

    has_pr4 = _lark_has_pr4_earley_chart_optimizations(parser_impl)
    pr4_enabled = not _is_env_flag_set("ASCIIDOCTRINE_NO_PR4_OPT") and not has_pr4
    parser_impl._asciidoctrine_pr4_native = has_pr4
    if pr4_enabled:
        incompat = _check_earley_capabilities(parser_impl)
        if incompat is not None:
            warnings.warn(
                f"Disabling AsciiDoctrine Earley optimization due to Lark incompatibility: {incompat}",
                RuntimeWarning,
                stacklevel=2,
            )
            parser_impl._asciidoctrine_pr4_optimized = False
            return
    parser_impl._asciidoctrine_configured = True

    has_pr1 = _lark_has_pr1_ordered_set_and_lazy_paths()
    pr1_enabled = (
        not _is_env_flag_set("ASCIIDOCTRINE_NO_PR1_OPT")
        and _FastStableSymbolNode is not None
        and parser_impl.SymbolNode is StableSymbolNode
        and parser_impl.Set is OrderedSet
        and not has_pr1
    )
    if pr1_enabled:
        parser_impl.Set = _FastOrderedSet
        parser_impl.SymbolNode = _FastStableSymbolNode
    parser_impl._asciidoctrine_pr1_native = has_pr1
    parser_impl._asciidoctrine_pr1_optimized = pr1_enabled

    first1_enabled = (
        pr4_enabled
        and not _is_env_flag_set("ASCIIDOCTRINE_NO_FIRST1_OPT")
        and not getattr(parser_impl, "ignore", ())
    )
    seed_start_symbol = None
    if pr4_enabled:
        seed_start_symbol = _apply_pr4_chart_optimizations(
            lark_parser, parser_impl, enable_first1=first1_enabled
        )
        parser_impl._asciidoctrine_pr4_optimized = True
        parser_impl._asciidoctrine_first1_optimized = first1_enabled
    else:
        parser_impl._asciidoctrine_optimized = False
        parser_impl._asciidoctrine_pr4_optimized = False
        parser_impl._asciidoctrine_first1_optimized = False
        parser_impl._asciidoctrine_lookahead_hits = 0

    sppf_incompat = _check_sppf_capabilities(parser_impl)
    if sppf_incompat is not None:
        warnings.warn(
            f"Disabling AsciiDoctrine SPPF optimization due to Lark incompatibility: {sppf_incompat}",
            RuntimeWarning,
            stacklevel=2,
        )
        parser_impl._asciidoctrine_sppf_optimized = False
        return

    has_pr2 = _lark_has_pr2_iterative_sum_visitor()
    has_pr3 = _lark_has_pr3_iterative_forest_to_parse_tree()
    pr2_enabled = not _is_env_flag_set("ASCIIDOCTRINE_NO_PR2_OPT") and not has_pr2
    pr3_enabled = not _is_env_flag_set("ASCIIDOCTRINE_NO_PR3_OPT") and not has_pr3
    parser_impl._asciidoctrine_pr2_native = has_pr2
    parser_impl._asciidoctrine_pr3_native = has_pr3
    parser_impl._asciidoctrine_pr2_optimized = pr2_enabled
    parser_impl._asciidoctrine_pr3_optimized = pr3_enabled

    if not pr3_enabled and (
        not pr2_enabled or parser_impl.forest_sum_visitor is not ForestSumVisitor
    ):
        parser_impl._asciidoctrine_sppf_optimized = False
        return

    orig_parse_method = parser_impl.parse
    predictions = parser_impl.predictions
    terminals = parser_impl.TERMINALS

    def fast_parse(lexer: Any, start: str) -> Any:
        if parser_impl.debug or parser_impl.Tree is None:
            return orig_parse_method(lexer, start)
        assert start, start
        start_symbol = NonTerminal(start)
        columns = [parser_impl.Set()]
        to_scan = parser_impl.Set()
        if seed_start_symbol is not None:
            seed_start_symbol(start_symbol, columns[0], to_scan, lexer)
        else:
            for rule in predictions[start_symbol]:
                item = Item(rule, 0, 0)
                if item.expect in terminals:
                    to_scan.add(item)
                else:
                    columns[0].add(item)
        to_scan = parser_impl._parse(lexer, columns, to_scan, start_symbol)
        solutions = dedup_list(
            n.node
            for n in columns[-1]
            if n.is_complete
            and n.node is not None
            and n.s == start_symbol
            and n.start == 0
        )
        if not solutions:
            expected_terminals = [t.expect.name for t in to_scan]
            raise UnexpectedEOF(  # type: ignore[no-untyped-call]
                expected_terminals, state=frozenset(i.s for i in to_scan)
            )
        if len(solutions) > 1:
            raise RuntimeError(
                "Earley should not generate multiple start symbol items! Please report this bug."
            )
        (solution,) = solutions
        fsv = parser_impl.forest_sum_visitor
        if not pr3_enabled:
            if fsv is ForestSumVisitor:
                _score_ambiguous_subtrees(solution)
            elif fsv is not None:
                fsv().visit(solution)
            use_cache = not parser_impl.resolve_ambiguity
            fpt_cls: Any = ForestToParseTree
            return fpt_cls(
                parser_impl.Tree,
                parser_impl.callbacks,
                None,
                parser_impl.resolve_ambiguity,
                use_cache,
            ).transform(solution)

        use_lazy = fsv is ForestSumVisitor and pr2_enabled
        if fsv is ForestSumVisitor:
            if has_pr2:
                fsv_cls: Any = fsv
                fsv_cls().visit(solution)
            elif not use_lazy:
                _fast_compute_priorities(solution)
        elif fsv is not None:
            fsv().visit(solution)
        return _fast_forest_to_parse_tree(
            solution,
            parser_impl.Tree,
            parser_impl.callbacks,
            parser_impl.resolve_ambiguity,
            lazy_priorities=use_lazy,
        )

    parser_impl.parse = fast_parse
    parser_impl._asciidoctrine_sppf_optimized = True
