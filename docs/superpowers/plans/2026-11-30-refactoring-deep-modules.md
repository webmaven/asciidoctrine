# Refactoring Prioritization, Deep Module Extraction, Cross-Repo DX & AST Cache Invalidation Plan

> **For agentic workers:** Execute tasks sequentially under strict Red/Green TDD. After each task diff, dispatch an independent context-free reviewer subagent; resolve all findings before committing. Pause for Owner evaluation at **PAUSE #1–#4**.

**Goal:** Refactor `asciidoctrine` toward Ousterhout-style deep modules with strong locality while taking advantage of pre-1.0 alpha freedom to eliminate all backward-compatibility shims, pass-through facades, aliases, and duck-typed fallbacks; fix active downstream bugs and `xfail` tripwires across the five sibling/dependent packages (`golem`, `asciidoctype`, `asciidoctest`, `asciidocstring`, `sphinx-asciidoctrine`) on coordinated `refactor/asciidoctrine-next` branches; deliver Issue #140 Option A (`MemoryASTCache` + invalidation + `parse_to_asg()`); and prove both correctness and end-to-end performance across **Gates I–V**.

**Architecture (Actual Compilation Pipeline):**
`raw source` -> `Preprocessor` (`preprocessor.py`: includes, conditionals, outer verbatim shielding, `line_map`) -> Pass-1 Block Earley Parser (`grammar.lark` + `earley_optimizer.py`) -> `AsciiDocTransformer` + Pass-2 Inline Earley Parser (`transformers/`) -> post-parse list-continuation resolution + strict/permissive syntax auditors (`auditor.py`) -> syntax-level AST (`nodes.py`) -> `ASGResolver` / `WorkspaceCatalog` / `WorkspaceBuilder` (`resolver.py`, `workspace.py`, `docinfo.py`, `footnotes.py`) -> `AsciiDocSerializerVisitor` (`serializer.py` + `serializer_metadata.py`) / `DocutilsRenderer` (`docutils_backend.py` + `sphinx_ext.py`).

**Tech Stack:** Python 3.10+ (CI matrix 3.10–3.14), Lark 1.3.1 (Earley), platformdirs, pytest, pytest-cov, mypy (`--strict`), ruff, docutils/sphinx (`sphinx-autodoc2` + `sphinx-asciidoctrine`).

---

## Global Constraints & Guardrails

1. **Line Endings (Critical Correctness Constraint):**
   - `.gitattributes` pins all text files to Unix LF (`\n`), and CI (`test-windows`) fails immediately if any tracked text file has CRLF (`w/crlf`). Every edited or created file **must** use `\n` line endings.
2. **Cross-Platform Tooling:**
   - POSIX venv interpreter: `venv/bin/python3`.
   - Windows venv interpreter: `venv\Scripts\python.exe` (or `.\bin\dev.ps1 test|lint|verify|doctest|tck`). Commands below use `$PY -m ...` shorthand.
3. **Zero-Shim Alpha API Policy (Resolved 2026-12-08):**
   - All AsciiDoc\* packages and Golem are pre-1.0 alphas with **no** backward-compatibility guarantees yet.
   - **Remove** all backward-compatibility shims, pass-through facades (`loads()`, `dumps()`), duplicate aliases (`TableCell.align`, `Listing.listing_title`, `Literal.literal_title`, `quote_author`, `quote_title`, `absolute_level` attr, unreachable `visit_*` aliases), duck-typed non-`Node` fallbacks, and submodule re-export shims (`AsciiDocSyntaxError` in `lark_parser.py`, `WorkspaceCatalog`/`WorkspaceBuilder` in `resolver.py`, cache wrappers in `lark_parser.py`).
   - **Preserve** AsciiDoc markup `--` legacy open-block `DeprecationWarning` behavior in both strict and permissive modes (per `AGENTS.md` Learning #10 — this is real-world AsciiDoc document markup, not a Python API shim).
   - **Coordinate** complementary updates across all five local dependents (`asciidocstring`, `asciidoctest`, `asciidoctype`, `sphinx-asciidoctrine`, `golem`) on `refactor/asciidoctrine-next` branches in Gate IV & Gate V.
4. **Coverage Gate (`>= 95%` Per Target Module):**
   - After Phase 0 prunes dead residue and fixes pre-existing bugs, no Phase 2 structural refactor may touch a module below **95% statement coverage** until Phase 1 brings that module to `>= 95%`.
5. **AsciiDoc Docstrings & Sphinx `autodoc2`:**
   - Every public module, class, method, and function touched or introduced uses pure AsciiDoc docstrings (`*Parameters:*`, `*Attributes:*`, `*Returns:*`, `*Notes:*`, `*Example:*` with `` `name`:: description ``).
   - Install `.[test,docs]` in Pre-Phase-0 so `$PY -m sphinx -W -b html docs/ docs/_build/html` regenerates `docs/apidocs/` and validates docstrings at every structural task.
   - Configure `autodoc2_skip_module_regexes = [r"^asciidoctrine\.transformers\..*"]` in `docs/conf.py` so internal CST rule callbacks do not pollute public API reference pages, while still normalizing legacy `transformers/*.py` docstrings for Python 3.14 `asciidocstring` CI.
6. **Linters, Typing & Benchmarks:**
   - Every task must pass `$PY -m ruff format --check .`, `$PY -m ruff check .`, and `$PY -m mypy src/asciidoctrine` with 0 errors.
   - Run `bin/bench.py --quick --compare` immediately after hot-path refactors (Task 2.1 `earley_optimizer.py` and Task 2.4 `inline_transformer.py`), and full comparisons at Gates II, III, IV, V, and Phase 4.
7. **Verification Chain (Gates I–V) & Owner Evaluation Pauses:**
   - **Gate I & II (Pre-Phase-0 -> PAUSE #1):** Stabilize Golem's `apidoc` Griffe `max_depth`/loader runaway on `reconstruction-plan` with PyPI `asciidoctrine==0.2.0a8`; measure `0.2.0a8` baseline; swap in `be1163f` (post-PR #139) for Gate I smoke test + Gate II Golem benchmark comparison; capture `asciidoctrine` `be1163f` baseline; pause for Owner evaluation and merging `reconstruction-plan` -> `main` in Golem.
   - **Phase 0 & Phase 1 -> PAUSE #2:** Report Phase 0 benchmark comparison and Phase 1 `>= 95%` per-module coverage table before Phase 2 structural splits.
   - **Gate III & IV (Post-Phase-2 -> PAUSE #3):** Run `asciidoctrine` Gate III benchmark, update all 5 dependents on `refactor/asciidoctrine-next` branches, run every dependent's test suite + Gate IV Golem smoke test & re-benchmark; pause for Owner evaluation before Phase 3.
   - **Gate V (Post-Phase-3 -> PAUSE #4):** Implement `cache.py` (`MemoryASTCache`, 256 KB, `invalidate_ast`, `invalidate_ast_by_path`, `parse_to_asg`), wire caching/invalidation into Golem & `asciidocstring`, run cold + warm/incremental benchmarks & invalidation smoke tests across `asciidoctrine` and `golem`; pause for Owner evaluation before Phase 4 final conformance sweep.

---

## Verified Baseline & Downstream Ecosystem Audit (2026-12-08)

### Module Inventory & Baseline Coverage (`HEAD` `be1163f`)

| Module | Actual Lines | Stmts | Baseline Cov | Assessment & Action |
| :--- | ---: | ---: | ---: | :--- |
| `src/asciidoctrine/lark_parser.py` | **2,981** | 1,610 | **87%** | **P0 God module + God functions** (`_optimize_earley_parser` 511L, `AsciiDocTransformer` 886L, `attributed_block` 269L, `_parse_raw_inline_token` 134L, `_parse_to_ast_impl` 152L, `ASTSyntaxAuditor` 199L) |
| `src/asciidoctrine/nodes.py` | **2,084** | 866 | 98% | Cohesive AST/ASG model; Task 2.0 adds universal `attributes=`/`name=` (#136), `.plain_text`, `.title_text`, `.roles`/`.options`, `__repr__` (#99), and renames `TableCell.align` -> `halign` |
| `src/asciidoctrine/serializer.py` | **1,479** | 730 | **83%** | **P1 God visitor + God method** (`write_block_metadata` 204L, 4 round-trip bugs, 7 dead `visit_*` aliases, 35L duck-typed `IndexTerm` fallback); extract stateless `serializer_metadata.py` |
| `src/asciidoctrine/transformers/block_transformer.py` | **1,216** | 737 | **91%** | **P0 God mixin** (multi-line/verbatim `indented_literal` bug, Issue #141, duplicated list/table grid machinery, 5 dead CST methods) |
| `src/asciidoctrine/docutils_backend.py` | **922** | 543 | 97% | **P1 God renderer** (duplicate footnote state with forward-ref bug, private `ASGResolver._resolve_docinfo_files` call, inline `sphinx.addnodes`); extract `sphinx_ext.py`, reuse `FootnoteRegistry` & `resolve_docinfo` -> ~580L |
| `src/asciidoctrine/transformers/inline_transformer.py` | **907** | 514 | 97% | **P0 God method** (`text_content` **309L** index-mutating loop -> `collections.deque` worklist preserving nested unescaping) |
| `src/asciidoctrine/preprocessor.py` | **861** | 483 | 99% | **P2 Deferred (untouched in this branch)** |
| `src/asciidoctrine/resolver.py` | **787** | 381 | 95% | **P0 Mixed concerns** -> split `docinfo.py`, `footnotes.py`, `workspace.py`; clean `ASGResolver(catalog, current_file_id)`, fix pre-`deepcopy` mutation, add warning coords & table alignment propagation |
| `src/asciidoctrine/loader.py` | **297** | 128 | 96% | Cohesive `FileProvider` hierarchy (retain) |
| `src/asciidoctrine/columns.py` | **179** | 59 | **88%** | Cohesive `cols` DSL parser (raise to `>= 95%` in Phase 1; export `parse_cols` in `__all__`; reuse in `table_layout.py`) |
| `src/asciidoctrine/__init__.py` | **138** | 12 | 100% | Public facade (drop `loads()`/`dumps()` in Task 2.2; export `parse_cols`, `resolve_docinfo`, `FootnoteRegistry`, `invalidate_ast`, `invalidate_ast_by_path`, `parse_to_asg`) |
| `src/asciidoctrine/transformers/base_transformer.py` | **62** | 37 | 100% | Cohesive base utility + shared `consolidate_adjacent_text_nodes` |
| `src/asciidoctrine/attributes.py` | **34** | 22 | 100% | Cohesive attribute string helpers (retain) |

### Downstream Workarounds & Open Issues Resolved by This Plan

- **D1 (Issue #141):** Multi-line paragraph after `Listing` splits into separate `Paragraph`s -> fixed in Task 0.3 (`paragraph.-2`, `indented_literal.-1`).
- **D2 (Golem Tripwire #1):** `[sidebar]` on `====` stays `Example` -> fixed in Task 0.2 (`Sidebar` promotion + serialization).
- **D3 (Issue #136 & Golem Tripwire #3):** `Node` constructors reject `attributes=` / custom `name=` -> fixed in Task 2.0.
- **D4 (`asciidoctype` bug & Issue #140):** `ASGResolver(catalog, "test.adoc")` positional inversion + boilerplate 3-step ASG parse -> fixed in Task 2.5 (`ASGResolver(catalog=None, current_file_id="root")`) & Task 3.1 (`parse_to_asg()`).
- **D5 (Issue #99 & `golem`/`asciidoctest`/`asciidocstring`):** Copy-pasted broken title/inline extractors (`Span` -> `<Span object at 0x...>`, `Callout(1)` `TypeError`) & 5-way role checks -> fixed in Task 2.0 (`Node.plain_text`, `Node.title_text`, `.roles`/`.has_role()`, `.options`/`.has_option()`, `Node.__repr__`).
- **D6 (`golem/diagnostics.py`):** `filepath == "<root>"` sentinel & raw-text line scanning for `ASGResolver.warnings` -> fixed in Task 2.2 (`errors.py`) & Task 2.5 (`resolver.py`).
- **D7 (`golem` & `asciidoctype` tables, `sphinx-asciidoctrine`):** `TableCell.align` vs `halign` mismatch, missing column alignment propagation, private `parse_cols`, `safe_mode=False` bool typing -> fixed in Tasks 2.0, 2.2, 2.5.

---

## Detailed Task-by-Task Implementation Plan

### Pre-Phase-0 — Environment Prep + Golem `apidoc` Stabilization + Gates I & II

- [x] **Step 0.1 (AsciiDoctrine Prep):** Stash uncommitted CRLF edits in `tests/test_serializer.py` (`stash@{0}`), clean stat drift in `vendor/asciidoc-tck`, and install `.[test,docs]` in `venv`:
  `$PY -m pip install -e ".[test,docs]"`
- [x] **Step 0.2 (Golem `apidoc` Stabilization on `reconstruction-plan` — Isolated Subagent):**
  - In `c:\Users\Owner\Documents\GitHub\golem` (`reconstruction-plan`, merged -> `main` in PR #42 `3b6afa0`):
    1. Fix the missing `if max_depth is not None and depth >= max_depth:` guard in `ApidocMacroTransformer._python_module_files()` (`src/golem/plugins/apidoc/__init__.py:188–255`), forward `config.max_resolve_depth` in `_expand_macro_node()` (`L301`) and `apidoc_command()` (`L448`), and share one `AsciiDocApi` / `GriffeLoader` instance per build instead of re-instantiating per macro.
    2. Add `benchmarks/bench_golem.py` measuring cold clean build, warm/incremental in-process rebuilds, and `pytest` wall-clock.
- [x] **Step 0.3 (Gate II `0.2.0a8` Baseline):** Run Golem `pytest`, `ruff`, `golem build --clean`, and `benchmarks/bench_golem.py --json-out tmp/golem_bench_0_2_0a8.json` on `asciidoctrine==0.2.0a8`.
- [x] **Step 0.4 (Gate I Smoke Test & Gate II `be1163f` Comparison):** Install `-e ../asciidoctrine` (`be1163f`) into `golem/.venv`, re-run Golem `pytest` + `golem build --clean` (**Gate I**) and `benchmarks/bench_golem.py` (**Gate II**), then restore `asciidoctrine==0.2.0a8` in `golem/.venv`.
- [x] **Step 0.5 (AsciiDoctrine `be1163f` Baseline):** Run `$PY bin/bench.py --json-out tmp/bench_be1163f_baseline.json`.
- [x] **Step 0.6 — PAUSE #1:** Completed and approved; `reconstruction-plan` merged -> `main` (`3b6afa0`) in Golem.

---

### Phase 0 — Dead-Code Pruning, Serializer/`[sidebar]` Fixes, `indented_literal` & Issue #141

#### Task 0.1: Prune Confirmed CST Residue, Unreachable Visitor Aliases & Legacy Duck-Typed Fallbacks (`b252256`)
- [x] **Step 1:** Remove CST residue (`basic_block`, `admonition_content`, `sidebar_content`, `example_content`, `table_row`, `_INLINE_FAST_PATH_STOP_CHARS`, `_EarleyState.is_nonterm`, `_set_location_from_meta`, `block`, `block_metadata`, `attribute_content`, `expand_joint_paragraphs` -> `split_continuation_paragraphs`), 8 unreachable `visit_*` aliases, identical `AsciiDocSerializerVisitor.generic_visit`, duck-typed `IndexTerm` fallback in `serializer.py:1347–1379`, unreferenced `quote_author`/`quote_title`/`absolute_level` attribute aliases in `lark_parser.py`, and stale `test_floating_title_not_exported` in `tests/test_nodes_unit.py`.
- [x] **Step 2:** Regenerate `docs/apidocs/` via `$PY -m sphinx -W -b html docs/ docs/_build/html`.
- [x] **Step 3:** Run full local pytest suite, `ruff`, and `mypy`; dispatch independent reviewer subagent (`APPROVE`); resolve findings and commit (`b252256`).

#### Task 0.2: Fix Serializer & Inline Anchor/Bibref Round-Trip Bugs, Normalize `Node.title` & Promote `[sidebar]` (`D2`) (`9e9acf9`)
- [x] **Step 1:** Restore and normalize `tests/test_serializer.py` to LF (`\n`); write failing RED tests for: `Section` without duplicate `.Title`, `visit_attributes` dict unwrap, `[[id, Custom Label]]` / `[[[pp, Pragmatic Programmer]]]` / `anchor:id[]` / `anchor:id[Custom, Label]`, header `Author`/`Revision` delegation, `Node.title` normalization (`str | Sequence[Node] | Title | None -> Title | None`), and `[sidebar]` promotion on `====` (`Example`), `Open`, and `Paragraph` with round-trip serialization.
- [x] **Step 2:** Implement fixes in `nodes.py`, `lark_parser.py`, `inline_transformer.py`, and `serializer.py`.
- [x] **Step 3:** Verify LF cleanliness, full pytest suite, `ruff`, `mypy`, and `sphinx -W`; independent reviewer subagent (`APPROVE`); commit (`9e9acf9`).

#### Task 0.3: Fix Multi-Line/Verbatim `indented_literal` & Issue #141 Paragraph Split (`D1`) (`403f15f`)
- [x] **Step 1:** Write failing RED tests in `tests/test_blocks_parsing.py`, `tests/test_serializer.py`, and `tests/tck_harness/tests/block/literal/` for Issue #141 (multi-line paragraph after `Listing`), 2-line & relative-indentation `indented_literal`, verbatim `*bold*`, `"  indented\nNormal\n"` split, whitespace-only blank lines, and multi-line `Text.location` bounds.
- [x] **Step 2:** Update `grammar.lark` & `_build_block_grammar`:
  ```lark
  blank_line: [INDENTED_LITERAL_LEAD] _NEWLINE
  paragraph.-2: paragraph_first_line _NEWLINE (text_content _NEWLINE)*
  paragraph_first_line: text_content
  indented_literal.-1: (INDENTED_LITERAL_LEAD INDENTED_LITERAL_LINE _NEWLINE)+
  INDENTED_LITERAL_LINE.-10: /[^ \t\n][^\n]*/
  ```
  with Pass-1 `PARA_FIRST_RAW_LINE.-10: /[^ \t\n][^\n]*/` registered in `InlineTransformer._RAW_INLINE_TOKEN_TYPES` and `_TERMINAL_NAMES`. Update `BlockTransformer.indented_literal` (`min_indent` stripping, tab handling, `_build_verbatim_inlines`, exact multi-line `Text.location`), and retire `_merge_indented_literals` & `literal_content` stubs.
- [x] **Step 3:** Record Grammar Learning #31 in `AGENTS.md`, run full pytest suite + `ChartBounds` + `$PY bin/bench.py --compare tmp/bench_be1163f_baseline.json --json-out tmp/bench_post_phase0.json`, `ruff`, `mypy`, `sphinx -b html`; independent reviewer subagent (`APPROVE`); commit (`403f15f`).
  - **Phase 0 Benchmark Summary (`be1163f` -> `403f15f`):** Clean A/B `--tier quick` showed **Parse speedup `1.04x` | End-to-end speedup `1.07x`**. Full 34-case `bin/bench.py` (`tmp/bench_post_phase0.json` vs `tmp/bench_be1163f_baseline.json`) showed Earley `ItemsDelta` down `-28.5%` to `-34.5%` on `long_dlist`, `-4.6%` to `-7.3%` on real docs, `-0.7%` on `prose_*`, `+0.1%..+0.7%` on paragraphs/lists/tables, and `0.0%` on `inline_*`.

---

### Phase 1 — Coverage Hardening Gate (`>= 95%` Per Target Module)

- [x] **Task 1.1:** Raise `src/asciidoctrine/serializer.py` to `>= 95%` coverage (**98.30%**); subagent review (`APPROVE`) & commit (`6e268f5`).
- [x] **Task 1.2:** Raise `src/asciidoctrine/lark_parser.py` to `>= 95%` coverage (**95.03%**); subagent review (`APPROVE`) & commit (`528a121`).
- [x] **Task 1.3:** Raise `src/asciidoctrine/transformers/block_transformer.py` to `>= 95%` coverage (**99.59%**); subagent review (`APPROVE`) & commit (`5f8133f`).
- [x] **Task 1.4:** Raise `src/asciidoctrine/columns.py` to `>= 95%` coverage (**100%**); verify `resolver.py` (**98.16%**), `inline_transformer.py` (**96.42%**), `docutils_backend.py` (**96.49%**), and `nodes.py` (**97.69%**) are `>= 96%` (total **97.23%** across 6,105 stmts); subagent review (`APPROVE`) & commit (`a3ab689`).
- [x] **PAUSE #2:** Reported Phase 0 benchmark delta and Phase 1 coverage table (`1098 passed`, `244` doctests, `ruff`/`mypy` clean).

### Side-Quest (2026-12-10) — Local TCK Gap Audit & Block-Variant Fixes (`#142`–`#145`)

- [x] Audited the 30 non-upstreamed fixtures in `tests/tck_harness/tests/` against `vendor/asciidoc-lang/asg/schema.json` and AsciiDoctor behavior, added 9 new block-variant/metadata TCK pairs, and filed GitHub issues `#142`–`#148`.
- [x] **Fixes #143 (`b09d6d0`):** Set `Quote.form = "paragraph"` when `delimiter=None` and preserve `title`/`attributes`/`location` on promoted paragraph-form quotes + `block/quote/*` TCK fixtures.
- [x] **Fixes #144 (`38af0a6`):** Recurse into `(list, tuple)` in `BaseTransformer._set_location_from_children` so `Section` and `DiscreteHeading` span through the heading title line + `block/heading/discrete-with-metadata` TCK fixture.
- [x] **Fixes #145 (`7ebce26`):** Added `BlockTransformer._set_outer_verbatim_location` so outer verbatim blocks report real delimiter end columns + `block/listing/source` TCK fixture.
- [x] **Fixes #142 (`b19fbe7`):** Implemented `Author.to_asg_dict()`, `Revision.parse_attributes()`, `Header.get_implicit_attributes()`, ASG-conformant `Header.to_dict()`, multi-author trimming, and `AUTHOR_REGEX` support for `.`, `-`, `'` + `block/header/authors-and-revision` TCK fixture.
- [x] **Refs #146, #147, #148 (`03801ba`):** Committed remaining 4 local TCK fixture pairs (`block/sidebar/paragraph-form`, `block/verse/attributed`, `block/paragraph/{metadata-and-title,anchor}`) as current-behavior regression baselines; breaking ASG schema alignment (`#146`–`#148`) deferred to a dedicated post-refactoring PR.

---

### Phase 2 — Zero-Shim Alpha APIs, Thread-Safe Earley Opt, Deep Modules & Gates III–IV

- [x] **Task 2.0 (`nodes.py` & `AGENTS.md` — `D3`, `D5`, `D7`, Issues #136 & #99) (`643f95d`):**
  - Accept optional `attributes: dict[str, Any] | None = None` across `Node` and all subclasses + optional `name: str | None = None` on container nodes (`Open`, `Listing`, `Sidebar`, `Section`, `Admonition`, `Example`).
  - Add `Node.plain_text -> str`, `Node.title_text -> str | None`, `Node.roles` / `has_role()`, `Node.options` / `has_option()`, and concise `Node.__repr__`; delete `Listing.listing_title`, `Literal.literal_title`, and legacy `hasattr(child, "text")` checks (update `AGENTS.md` Learning #4).
  - Rename `TableCell.align` -> `TableCell.halign` outright (`to_dict()` emits `"halign"`, updating `block_transformer.py`, `serializer.py`, `docutils_backend.py`, and tests).
  - Tests, `ruff`, `mypy`, `sphinx -W`, subagent review & commit (`1114 passed`, `ruff`/`mypy` clean).
- [x] **Task 2.1 (`earley_optimizer.py`) (`f35f5a5`, `0858e56`):**
  - Extract `optimize_earley_parser` & `regex_first_chars`, storing per-parse mutable state (`waiting_cache`, `last_columns_id`, `current_text`) on `threading.local()` and pre-binding all hot-loop variables to function locals before `while items:`.
  - Removed dead Leo `transitives` branch (`0858e56`) and added held-completion/lookahead/concurrency tests (`96.06%` coverage on `earley_optimizer.py`).
  - Run `$PY bin/bench.py --quick --compare tmp/bench_post_phase0.json` (`ItemsDelta +0.0%`), tests, `ruff`, `mypy`, `sphinx -W`, subagent review & commit (`1117 passed`).
- [x] **Task 2.2 (`errors.py`, `grammar.py`, `auditor.py`, `list_continuations.py`, `transformers/__init__.py`, `transformers/document_transformer.py`, slim `lark_parser.py`, `__init__.py`, `docs/conf.py`) (`f2e5169`):**
  - Delete `loads()` and `dumps()` from `src/asciidoctrine/__init__.py` & `__all__`.
  - Slim `lark_parser.py` (`RLock`-guarded `_DOCUMENT_PARSERS`/`_INLINE_PARSERS`, `safe_mode: int | bool = 0`, zero re-export shims); normalize `"<root>"` -> `None` on `AsciiDocSyntaxError.filepath` in `errors.py` (`D6`); break `lark_parser <-> document_transformer` cycle via lazy/injected `get_inline_parser`.
  - Add `autodoc2_skip_module_regexes = [r"^asciidoctrine\.transformers\..*"]` in `docs/conf.py` and normalize legacy docstrings in `transformers/*.py`.
  - Tests, `ruff`, `mypy`, `sphinx -W`, subagent review & commit (`1118 passed`, 20 source files `mypy` clean).
- [x] **Task 2.3 (`transformers/table_layout.py`, `transformers/block_promotions.py`, pure list helpers) (`f61b4f1`):**
  - Shared `consolidate_adjacent_text_nodes` (`base_transformer.py`), `build_table_rows` + `infer_table_column_count` (`table_layout.py` via `columns.parse_cols`), pure `block_promotions.py`, unified pure list-building/merging helpers with `list_continuations.py` (no extra MRO mixin, `100%` coverage), deduplicated verbatim builders in `block_transformer.py`.
  - Tests, `ruff`, `mypy`, `sphinx -W`, subagent review & commit (`1119 passed`).
- [x] **Task 2.4 (`inline_transformer.py`) (`8cc2574`):**
  - Refactor 309L `InlineTransformer.text_content` around a `collections.deque` worklist preserving nested span/macro/autolink unescaping + `_parse_csv_terms`.
  - Run `$PY bin/bench.py --tier quick --compare tmp/bench_post_phase0.json` (**Parse speedup `1.30x` | End-to-end speedup `1.31x`**, `ItemsDelta +0.0%`), tests (`1121 passed`, **98.15%** total coverage, every module `>= 96%`), `ruff`, `mypy`, `sphinx -W`, subagent review & commit.
- [x] **Task 2.5 (`docinfo.py`, `footnotes.py`, `workspace.py`, slim `resolver.py`, `__init__.py` — `D4`, `D6`, `D7`):**
  - Extract `resolve_docinfo`, `FootnoteRegistry`, and `WorkspaceCatalog`/`WorkspaceBuilder` (no shims in `resolver.py`).
  - Clean `ASGResolver.__init__(self, catalog: WorkspaceCatalog | None = None, current_file_id: str = "root") -> None` and unify `resolve(node)` to delegate to `self.resolve_to_ast(copy.deepcopy(node)).to_dict()`.
  - Attach `location`, `line`, and `column` to `ASGResolver.warnings` (`D6`); propagate `columns` `halign`/`valign` onto `TableCell.halign`/`valign` in `ASGResolver.visit_table` (`D7`); export `parse_cols`, `resolve_docinfo`, `FootnoteRegistry` in `__all__`.
  - Run `$PY bin/bench.py --tier quick --compare tmp/bench_post_phase0.json` (**Parse speedup `1.17x` | End-to-end speedup `1.19x`**, `ItemsDelta +0.0%`), tests (`1122 passed`, **98.13%** total coverage; `docinfo.py` 96%, `footnotes.py` 100%, `workspace.py` 100%, `resolver.py` 97%), `ruff`, `mypy`, `sphinx -W`, subagent review & commit.
- [x] **Task 2.6 (`serializer_metadata.py` + cohesive `serializer.py`):**
  - Extract pure stateless `format_block_metadata(node)` and `format_macro_attributes(node, ...)` into `serializer_metadata.py`; add `_render_inlines_to_str` and `_write_delimited_container` in `serializer.py`.
  - Run `$PY bin/bench.py --tier quick --compare tmp/bench_post_phase0.json` (**Parse speedup `1.13x` | End-to-end speedup `1.15x`**, `ItemsDelta +0.0%`), tests (`1123 passed`, **98.05%** total coverage; `serializer_metadata.py` 96%, `serializer.py` 98%), `ruff`, `mypy`, `sphinx -W`, fresh subagent review (fixed duplicate `alt`, paragraph-form `[quote]`, and single sub-visitor preserving `line_ending`) & commit.
- [x] **Task 2.7 (`sphinx_ext.py` + cohesive `docutils_backend.py`):**
  - Extract optional `sphinx.addnodes` `[toctree]` & `indexterm` builders into `sphinx_ext.py`; wire `FootnoteRegistry`, `resolve_docinfo(ast)`, and `_push_parent(node)` into `DocutilsRenderer`.
  - Tests (`1124 passed`, **98.03%** total coverage; `docutils_backend.py` 96%, `sphinx_ext.py` 100%), `ruff`, `mypy`, `sphinx -W`, fresh subagent review (fixed forward-reference `footnoteref` backfill and invalid `maxdepth` fallback) & commit.
- [x] **Task 2.8 — Gates III & IV Execution (By Isolated Subagents -> PAUSE #3):**
  1. **Gate III (`asciidoctrine`):** Run `$PY bin/bench.py --compare tmp/bench_be1163f_baseline.json --json-out tmp/bench_post_phase2.json` + `ChartBounds`.
  2. **Gate IV (Update All 5 Dependents on `refactor/asciidoctrine-next` Branches):**
     - `asciidocstring`: top-level `parse_to_ast`, `node.stripped_code`, `node.plain_text`; run `pytest` + `ruff` + `mypy`.
     - `asciidoctest`: top-level `parse_to_ast`, `node.title_text`, `node.has_role(...)`; run `pytest` + `ruff` + `mypy`.
     - `asciidoctype`: top-level `parse_to_ast`, `ASGResolver`, `WorkspaceCatalog`, `parse_cols` (deleting 70L `_RE_COLS_*`), fix `listing.html` `role` class; run `pytest` + `ruff` + `mypy`.
     - `sphinx-asciidoctrine`: top-level `parse_to_ast`; run `pytest` + self-hosting Sphinx docs build.
     - `golem`: install all 4 updated siblings + `asciidoctrine` editable into `golem/.venv`; update `ASGResolver()`, `parse_to_ast`, `attributes=`/`name=`, `.plain_text`; delete all 3 `xfail` tripwires in `test_upstream_tripwires.py`, `_propagate_table_alignments`, `_patch_asciidocstring_callout_bug`, and diagnostics shims; run Golem `pytest` + clean `docs/` build (**Gate IV Smoke**) and `benchmarks/bench_golem.py --compare` against `0.2.0a8` and `be1163f` (**Gate IV Benchmark**).
  3. **PAUSE #3:** Present Gate III (`asciidoctrine`) & Gate IV (5 dependents + Golem smoke/benchmark) results for Owner evaluation and optional replication before Phase 3.

---

### Phase 3 — Issue #140 Option A & Gate V (Pre/Post Cache Smoke & Benchmarks)

- [ ] **Task 3.1 (`cache.py`, `lark_parser.py`, `__init__.py` — `D4`):**
  - Implement thread-safe `MemoryASTCache` (`maxsize=256`, `max_source_len=262_144` / 256 KB), `get_default_cache_dir()`, `copy.deepcopy` on `put` & `get`, normalized `base_dir` + `grammar_mtime`, `(st_mtime_ns, st_size)` `included_files` validation, and warning replay on hit.
  - Export `clear_ast_cache()`, `invalidate_ast(source, ...) -> bool`, `invalidate_ast_by_path(path) -> int` (canonical home `asciidoctrine.cache`), and `parse_to_asg(source, ...) -> dict[str, Any]` in `asciidoctrine.__all__` (zero wrappers in `lark_parser.py`).
  - Tests (including concurrent cache-miss parsing across threads), `ruff`, `mypy`, `sphinx -W`, subagent review & commit.
- [ ] **Task 3.2 — Gate V Execution (By Isolated Subagent -> PAUSE #4):**
  1. Benchmark `asciidoctrine`: cold `$PY bin/bench.py --compare tmp/bench_post_phase2.json --json-out tmp/bench_post_phase3.json` (0% regression) + warm `use_cache=True` hit/invalidation benchmark.
  2. Wire `use_cache=True` + `invalidate_ast_by_path` into `golem` (and `asciidocstring`); verify multi-step partial/file-edit invalidation tests + full `pytest` pass with zero stale AST leakage.
  3. Run `benchmarks/bench_golem.py --compare` against Post-Phase-2 to measure cold parity and warm/incremental in-process speedup.
  4. **PAUSE #4:** Present Gate V results for Owner evaluation before Phase 4.

---

### Phase 4 — Final Conformance Gate Before Merge

- [ ] **Step 1:** Verify zero CRLF (`w/crlf`) files across `asciidoctrine` and sibling branches.
- [ ] **Step 2:** Core unit + local TCK + coverage (`>= 95%` overall and on every refactored module).
- [ ] **Step 3:** 244 real-world doctests (`.\bin\dev.ps1 doctest`).
- [ ] **Step 4:** Official upstream Node.js TCK (`.\bin\dev.ps1 tck` — 100% conformance).
- [ ] **Step 5:** Static linters & strict mypy (`.\bin\dev.ps1 lint` — 0 errors).
- [ ] **Step 6:** Strict Sphinx docs build (`$PY -m sphinx -W -b html docs/ docs/_build/html` — 0 warnings).
- [ ] **Step 7:** Final benchmark summary (`$PY bin/bench.py --compare tmp/bench_be1163f_baseline.json --json-out tmp/bench_post_phase4.json`).

---

## Out of Scope (Next Wave After This Branch)

- Issue #140 Option B (`lodum`-backed persistent sharded on-disk AST/ASG cache) and `preprocessor.py` P2 refactor.
- ASG 1.0 schema conformance follow-up PR (`#146` block `id` + `metadata`, `#147` `Verse` as `leafBlock`, `#148` `attribution`/`citetitle`/`style` in `metadata.attributes`).
- Coordinated alpha releases across all 6 packages, Golem UI refresh, deferred AsciiDoc features + TCK expansion, coordinated branding, migrating `asciidoctrine`/`asciidocstring`/`asciidoctest`/`asciidoctype` docs to Golem (`sphinx-asciidoctrine` remaining self-hosted on Sphinx), and onboarding additional projects to Golem.
