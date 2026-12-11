"""
Lossless Earley parser optimization for Lark's Earley engine.

Provides prediction memoization, originator indexing, precomputed Earley states,
static FIRST1 lookahead pruning, and thread-local per-parse state isolation.
"""

from __future__ import annotations

import inspect
import os
import re
import threading
import warnings
from collections import defaultdict, deque
from typing import Any

from lark import Lark
from lark.parsers.earley_common import Item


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


class _FastItem(Item):
    """Lightweight Earley Item using precomputed state and an integer identity key."""

    __slots__ = ("_state", "_key")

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


def optimize_earley_parser(lark_parser: Lark) -> None:
    """
    Apply lossless prediction memoization, originator indexing, and precomputed states.

    Per-parse mutable state (`waiting_cache`, `last_columns_id`, `current_text`) is
    stored on `threading.local()` so cached `Lark` parsers can be shared safely
    across concurrent threads.

    *Parameters:*

    `lark_parser`:: The `Lark` Earley parser instance to optimize in place.
    """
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
    if getattr(parser_impl, "_asciidoctrine_optimized", False):
        return
    incompat = _check_earley_capabilities(parser_impl)
    if incompat is not None:
        warnings.warn(
            f"Disabling AsciiDoctrine Earley optimization due to Lark incompatibility: {incompat}",
            RuntimeWarning,
            stacklevel=2,
        )
        return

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

    # Precompute conservative static FIRST1 sets for terminals and non-terminals
    term_first: dict[str, frozenset[str] | None] = {}
    for tdef in getattr(lark_parser, "terminals", ()):
        pat = tdef.pattern.to_regexp()
        fl = 0
        for f in tdef.pattern.flags:
            fl |= getattr(re, f.upper(), 0)
        term_first[tdef.name] = regex_first_chars(pat, fl)

    nullable: dict[Any, bool] = {nt: False for nt in predictions}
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

    nt_first: dict[Any, frozenset[str] | None] = {nt: frozenset() for nt in predictions}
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
        if not rule.expansion:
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
    ) -> None:
        waiting_cache: dict[int, dict[int, list[Any]]] | None = getattr(
            local_state, "waiting_cache", None
        )
        if waiting_cache is None:
            waiting_cache = {}
            local_state.waiting_cache = waiting_cache
            local_state.last_columns_id = 0
            local_state.current_text = None

        cols_id = id(columns)
        if i == 0 or cols_id != local_state.last_columns_id:
            waiting_cache.clear()
            local_state.last_columns_id = cols_id

        column = columns[i]
        if not column:
            return

        txt: str | None = getattr(local_state, "current_text", None)
        if txt is not None:
            lookahead: str | None = txt[i] if i < len(txt) else ""
        else:
            lookahead = None

        held_completions: dict[int, Any] = {}
        predicted: set[int] = set()
        col_waiting: dict[int, list[Any]] = defaultdict(list)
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
        waiting_get = waiting_cache.get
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
                st = it._state
                col_seen_add(it._key)
            else:
                st = get_state_fn(it.rule, it.ptr)
                col_seen_add(st.sid_shifted | it.start)
            if st.expect_sid >= 0:
                col_waiting[st.expect_sid].append(it)
        waiting_cache[i] = col_waiting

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

                start_tr = transitives[item.start]
                if item.rule.origin in start_tr:
                    transitive = start_tr[item.s]
                    tr_col = transitives[transitive.column]
                    root_transitive = (
                        tr_col[transitive.previous]
                        if transitive.previous in tr_col
                        else transitive
                    )

                    st = get_state_fn(transitive.rule, transitive.ptr)
                    tr_start = transitive.start
                    label = (root_transitive.s, root_transitive.start, i)
                    node = node_cache_get(label)
                    if node is None:
                        node = sym_node(*label)
                        node_cache[label] = node
                    node.add_path(root_transitive, item_node)
                    key = st.sid_shifted | tr_start
                    if st.is_term:
                        if key not in scan_seen:
                            scan_seen_add(key)
                            scan_add(make_item_fn(st, tr_start, key, node))
                    elif key not in col_seen:
                        col_seen_add(key)
                        ni = make_item_fn(st, tr_start, key, node)
                        col_add(ni)
                        if st.expect_sid >= 0:
                            col_waiting[st.expect_sid].append(ni)
                        items_append(ni)
                else:
                    is_empty_item = item.start == i
                    if is_empty_item:
                        orig_sid = (
                            item._state.origin_sid
                            if type(item) is fast_item_type
                            else get_sym_id_fn(item.rule.origin)
                        )
                        held_completions[orig_sid] = item_node

                    start_waiting = waiting_get(item.start)
                    if start_waiting is not None:
                        s_sid = (
                            item._state.s_sid
                            if type(item) is fast_item_type
                            else get_sym_id_fn(item.s)
                        )
                        originators = start_waiting.get(s_sid)
                        if originators:
                            if is_empty_item:
                                originators = list(originators)
                            for originator in originators:
                                if type(originator) is fast_item_type:
                                    next_st = originator._state.next_state
                                    if next_st is None:
                                        continue
                                    st = next_st
                                else:
                                    st = get_state_fn(
                                        originator.rule, originator.ptr + 1
                                    )
                                orig_start = originator.start
                                label = (st.s, orig_start, i)
                                node = node_cache_get(label)
                                if node is None:
                                    node = sym_node(*label)
                                    node_cache[label] = node
                                node.add_family(
                                    st.s, st.rule, i, originator.node, item_node
                                )
                                key = st.sid_shifted | orig_start
                                if st.is_term:
                                    if key not in scan_seen:
                                        scan_seen_add(key)
                                        scan_add(
                                            make_item_fn(st, orig_start, key, node)
                                        )
                                elif key not in col_seen:
                                    col_seen_add(key)
                                    ni = make_item_fn(st, orig_start, key, node)
                                    col_add(ni)
                                    if st.expect_sid >= 0:
                                        col_waiting[st.expect_sid].append(ni)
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
                if exp_sid not in predicted:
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
                                    if st.expect_sid >= 0:
                                        col_waiting[st.expect_sid].append(ni)
                                    items_append(ni)
                            nt_extra = nt_by_char.get(lookahead)
                            if nt_extra is not None:
                                for st in nt_extra:
                                    key = st.sid_shifted | i
                                    if key not in col_seen:
                                        col_seen_add(key)
                                        ni = make_item_fn(st, i, key)
                                        col_add(ni)
                                        if st.expect_sid >= 0:
                                            col_waiting[st.expect_sid].append(ni)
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
                                    if st.expect_sid >= 0:
                                        col_waiting[st.expect_sid].append(ni)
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
                        if st.expect_sid >= 0:
                            col_waiting[st.expect_sid].append(ni)
                        items_append(ni)

    orig_parse = getattr(parser_impl, "_parse", None)
    if orig_parse is not None:

        def _parse_with_lookahead(lexer: Any, *args: Any, **kwargs: Any) -> Any:
            prev_txt: str | None = getattr(local_state, "current_text", None)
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
                local_state.current_text = prev_txt

        parser_impl._parse = _parse_with_lookahead

    parser_impl.predict_and_complete = fast_predict_and_complete
    parser_impl._asciidoctrine_optimized = True
    parser_impl._asciidoctrine_lookahead_hits = 0
