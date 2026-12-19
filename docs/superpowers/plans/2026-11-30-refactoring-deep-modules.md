# Refactoring Prioritization, Deep Module Extraction, Ecosystem Seam Remediation & ASTCache Plan

> **For agentic workers:** Execute tasks sequentially under strict Red/Green TDD. After each task diff, dispatch an independent context-free reviewer subagent; resolve all findings before committing. Pause for Owner evaluation at **PAUSE #1–#6**.

**Goal:** Refactor `asciidoctrine` and its six sibling repositories (`asciimath2mathml`, `asciidocstring`, `asciidoctest`, `asciidoctype`, `sphinx-asciidoctrine`, `golem`) toward Ousterhout-style deep modules with strong locality and strict cross-repo contracts; eliminate all pre-1.0 backward-compatibility shims, cross-repo monkeypatches, pass-through facades, and typing blind spots; achieve 100% renderer neutrality in `asciidoctrine` and `asciidocstring` by consolidating Docutils/Sphinx/reST rendering into `sphinx-asciidoctrine`; modularize `asciidoctrine`'s two-pass grammar; deliver an instantiable/subclassable `ASTCache` (`MemoryASTCache` + preset factories + `parse_to_asg()`); and prove both correctness and end-to-end performance across **Gates I–VIII**.

**Architecture (Target Post-Remediation Pipeline):**
`raw source` -> `Preprocessor` (`preprocessor.py`: includes, conditionals, outer verbatim shielding, `line_map`) -> Pass-1 Block Earley Parser (`grammars/{blocks,shared,pass1_bindings}.lark` + `earley_optimizer.py`) -> `AsciiDocTransformer` + Pass-2 Inline Earley Parser (`grammars/{inlines,shared}.lark` + `transformers/`) -> post-parse list-continuation resolution + strict/permissive syntax auditors (`auditor.py`) -> format-neutral syntax AST (`nodes.py`, optionally cached via explicit `ASTCache`) -> `ASGResolver` / `WorkspaceCatalog` / `WorkspaceBuilder` (`resolver.py`, `workspace.py`, `docinfo.py`, `footnotes.py`) -> `AsciiDocSerializerVisitor` (`serializer.py` + `serializer_metadata.py`) | downstream renderers (`asciidoctype` for HTML5/XHTML + MathML; `sphinx-asciidoctrine` owning `DocutilsRenderer`, `sphinx_ext`, and `ReSTSerializerVisitor`).

**Tech Stack:** Python 3.11+ (CI matrix 3.11–3.14 across all 7 repos, dropping EOL Python 3.10), Lark `>=1.3.1,<1.4` (Earley), platformdirs, pytest, pytest-cov, mypy (`--strict`, zero `ignore_missing_imports` on siblings), ruff (`target-version = "py311"`), docutils/sphinx (`sphinx-autodoc2` + `sphinx-asciidoctrine`).

---

## Global Constraints & Guardrails

1. **Line Endings (Critical Correctness Constraint):**
   - `.gitattributes` pins all text files to Unix LF (`\n`), and CI (`test-windows`) fails immediately if any tracked text file has CRLF (`w/crlf`). Every edited or created file **must** use `\n` line endings.
2. **Cross-Platform Tooling & Python `>=3.11` Ecosystem Floor:**
   - **Python Floor:** Python 3.10 has reached End-of-Life. Standardize `requires-python = ">=3.11"`, `ruff` `target-version = "py311"`, PyPI classifiers, and CI test matrices (`3.11`–`3.14`) across all seven ecosystem repos (`asciidoctrine`, `asciimath2mathml`, `asciidocstring`, `asciidoctest`, `asciidoctype`, `sphinx-asciidoctrine`, `golem`; Phase 8 Task 8.7 aligns `golem` to `>=3.11`). Stdlib `tomllib`, `typing.Self`, `StrEnum`, and `ExceptionGroup` are unconditionally available ecosystem-wide.
   - POSIX venv interpreter: `venv/bin/python3`.
   - Windows venv interpreter: `venv\Scripts\python.exe` (or `.\bin\dev.ps1 test|lint|verify|doctest|tck`). Commands below use `$PY -m ...` shorthand.
3. **Zero-Shim Alpha API Policy (Resolved 2026-12-08, Extended 2026-12-13):**
   - All seven ecosystem packages (`asciidoctrine`, `asciimath2mathml`, `asciidocstring`, `asciidoctest`, `asciidoctype`, `sphinx-asciidoctrine`, `golem`) are pre-1.0 alphas/betas with **no** backward-compatibility guarantees yet.
   - **Remove** all backward-compatibility shims, pass-through facades (`loads()`, `dumps()`, 3-tier `extract_plain_text`/`get_document_title`/`partition_table_rows` re-exports), duplicate aliases, duck-typed non-`Node` fallbacks, dual `dict`/`Node` branches in `golem`, multi-key template probing in `asciidoctype`, cross-repo runtime monkeypatches, and process-global `use_cache: bool` / `clear_ast_cache()` singletons.
   - **Relocate without shims:** Move `docutils_backend.py` + `sphinx_ext.py` (from `asciidoctrine`) and `ReSTSerializerVisitor` / `.to_rest()` (from `asciidocstring`) outright into `sphinx-asciidoctrine` so both `asciidoctrine` and `asciidocstring` are 100% output-renderer neutral.
   - **Preserve** AsciiDoc markup `--` legacy open-block `DeprecationWarning` behavior in both strict and permissive modes (per `AGENTS.md` Learning #10 — this is real-world AsciiDoc document markup, not a Python API shim).
   - **Coordinate** complementary updates across all six sibling repos (`asciimath2mathml`, `asciidocstring`, `asciidoctest`, `asciidoctype`, `sphinx-asciidoctrine`, `golem`) on `refactor/asciidoctrine-next` branches across Gates IV–VIII.
4. **Coverage Gate (`>= 95%` Per Target Module):**
   - After Phase 0 prunes dead residue and fixes pre-existing bugs, no structural refactor may touch a module below **95% statement coverage** without keeping/bringing that module to `>= 95%`.
5. **AsciiDoc Docstrings & Sphinx `autodoc2`:**
   - Every public module, class, method, and function touched or introduced uses pure AsciiDoc docstrings (`*Parameters:*`, `*Attributes:*`, `*Returns:*`, `*Notes:*`, `*Example:*` with `` `name`:: description ``).
   - Install `.[test,docs]` (with editable `-e ../sphinx-asciidoctrine` once `DocutilsRenderer` relocates in Phase 5) so `$PY -m sphinx -W -b html docs/ docs/_build/html` regenerates `docs/apidocs/` and validates docstrings at every structural gate.
   - Configure `autodoc2_skip_module_regexes = [r"^asciidoctrine\.transformers\..*"]` in `docs/conf.py` so internal CST rule callbacks do not pollute public API reference pages, while still normalizing legacy `transformers/*.py` docstrings for Python 3.14 `asciidocstring` CI.
6. **Linters, Typing & Benchmarks:**
   - Every task must pass `$PY -m ruff format --check .`, `$PY -m ruff check .`, and `$PY -m mypy` with 0 errors (and zero `ignore_missing_imports` hiding sibling package drift after Phase 3).
   - Run `bin/bench.py --tier quick --compare` immediately after hot-path or grammar refactors, and full comparisons at Gates II, III, IV, VI, VII, VIII, and Phase 7.
7. **Verification Chain (Gates I–VIII) & Owner Evaluation Pauses:**
   - **Gate I & II (Pre-Phase-0 -> PAUSE #1):** Stabilize Golem's `apidoc` Griffe `max_depth`/loader runaway on `reconstruction-plan` with PyPI `asciidoctrine==0.2.0a8`; measure `0.2.0a8` baseline; swap in `be1163f` (post-PR #139) for Gate I smoke test + Gate II Golem benchmark comparison; capture `asciidoctrine` `be1163f` baseline; pause for Owner evaluation and merging `reconstruction-plan` -> `main` in Golem.
   - **Phase 0 & Phase 1 -> PAUSE #2:** Report Phase 0 benchmark comparison and Phase 1 `>= 95%` per-module coverage table before Phase 2 structural splits.
   - **Gate III & IV (Post-Phase-2 -> PAUSE #3):** Run `asciidoctrine` Gate III benchmark, update all 5 dependents on `refactor/asciidoctrine-next` branches, run every dependent's test suite + Gate IV Golem smoke test & re-benchmark; pause for Owner evaluation.
   - **Gate V (Post-Phase-3 / Remediation P0):** Branch `asciimath2mathml` onto `refactor/asciidoctrine-next`; land live bug fixes (`bin/tck-adapter.py`, `_asg_cache` include invalidation, broken `BuildEngine.check()` hook call sites), `py.typed`, Python `>=3.11` floor alignment, exception-narrowing, and packaging hygiene across all 7 repos; verify 7-repo `pytest` + `ruff` + unmasked strict `mypy` + Node.js TCK + Sphinx `-W` + Golem clean build smoke gate.
   - **Gate VI (Post-Phase-4 / Remediation P1 -> PAUSE #4):** Ship high-leverage upstream contracts & extension hooks (`Listing.code_line`, `parse_header`, `ExtensionBlock`, `ASGResolver(macro_handlers=...)`, `SECTION_ALIASES`, `ExecutableBlock` + `fast_check` + `language_runners` + `context_factory`, callout-safe `highlight_code` + `render_math` + `@trusted_markup` + layered `search_paths` + `view_providers`), overhaul `GolemSpecs` (`remove on_pre_parse`, parameterize `on_ast_created` & `on_post_render`, add `golem_template_dirs`, `golem_static_dirs`, `golem_watch_dirs`, `golem_external_inputs`), and delete downstream monkeypatches/workarounds; run `asciidoctrine` + `golem` benchmarks and 7-repo test suites; pause for Owner evaluation.
   - **Gate VII (Post-Phase-5 / Remediation P2 -> PAUSE #5):** Relocate `docutils_backend.py` + `sphinx_ext.py` + `ReSTSerializerVisitor` into `sphinx-asciidoctrine` (with `asciidoc-ast-parsed` / `asciidoc-asg-resolved` Sphinx events & `asciidoc_macro_handlers`), normalize `Node`-only Golem (with shared `WorkspaceCatalog` + `on_workspace_indexed`, `golem_discover_virtual_pages`, `on_navigation_built`, and `on_check_document`) & `[xhtml, html5]` `asciidoctype` templates, and split `grammar.lark` into modular `.lark` sources + `lark>=1.3.1,<1.4` canary; run Earley `ChartBounds`, `bin/bench.py`, Sphinx `-W`, TCK, `bench_golem.py`, and pre-Phase-6 ecosystem CPU/memory/parse-duplication profiling; pause for Owner evaluation to confirm whether `ASTCache` is the highest-impact next optimization.
   - **Gate VIII (Post-Phase-6 / `ASTCache` -> PAUSE #6):** Ship `ASTCache` + `MemoryASTCache` (with preset factories `.for_snippets()`, `.for_batch_build()`, `.for_watch_mode()` and `FileProvider.fingerprint`) + `parse_to_asg()`; wire selectively into `asciidocstring`, `sphinx-asciidoctrine`, `golem/views.py`, `bin/tck-adapter.py`, and `asciidoctype`; run cold/warm cache & Golem benchmarks; pause for Owner evaluation before Phase 7 final conformance sweep.

---

## Verified Baseline & Downstream Ecosystem Audit (2026-12-08)

### Module Inventory & Baseline Coverage (`HEAD` `be1163f`)

| Module | Actual Lines | Stmts | Baseline Cov | Assessment & Action |
| :--- | ---: | ---: | ---: | :--- |
| `src/asciidoctrine/lark_parser.py` | **2,981** | 1,610 | **87%** | **P0 God module + God functions** (`_optimize_earley_parser` 511L, `AsciiDocTransformer` 886L, `attributed_block` 269L, `_parse_raw_inline_token` 134L, `_parse_to_ast_impl` 152L, `ASTSyntaxAuditor` 199L) |
| `src/asciidoctrine/nodes.py` | **2,084** | 866 | 98% | Cohesive AST/ASG model; Task 2.0 adds universal `attributes=` (#136), `.plain_text`, `.title_text`, `.roles`/`.options`, `__repr__` (#99), and `TableCell.halign`; Task 4.1 replaces custom container `name=` overrides with canonical `ExtensionBlock` + `Listing.code_line` |
| `src/asciidoctrine/serializer.py` | **1,479** | 730 | **83%** | **P1 God visitor + God method** (`write_block_metadata` 204L, 4 round-trip bugs, 7 dead `visit_*` aliases, 35L duck-typed `IndexTerm` fallback); extract stateless `serializer_metadata.py` |
| `src/asciidoctrine/transformers/block_transformer.py` | **1,216** | 737 | **91%** | **P0 God mixin** (multi-line/verbatim `indented_literal` bug, Issue #141, duplicated list/table grid machinery, 5 dead CST methods) |
| `src/asciidoctrine/docutils_backend.py` | **922** | 543 | 97% | **P1 God renderer -> Relocate in Phase 5:** extract `sphinx_ext.py`, reuse `FootnoteRegistry` & `resolve_docinfo` in Task 2.7, then relocate both outright into `sphinx-asciidoctrine` in Task 5.1 |
| `src/asciidoctrine/transformers/inline_transformer.py` | **907** | 514 | 97% | **P0 God method** (`text_content` **309L** index-mutating loop -> `collections.deque` worklist preserving nested unescaping) |
| `src/asciidoctrine/preprocessor.py` | **861** | 483 | 99% | **P2 Deferred (untouched in this branch)** |
| `src/asciidoctrine/resolver.py` | **787** | 381 | 95% | **P0 Mixed concerns** -> split `docinfo.py`, `footnotes.py`, `workspace.py`; clean `ASGResolver(catalog, current_file_id, macro_handlers)` (Task 4.1), fix pre-`deepcopy` mutation, add warning coords & table alignment propagation |
| `src/asciidoctrine/loader.py` | **297** | 128 | 96% | Cohesive `FileProvider` hierarchy (add hermetic `fingerprint()` in Task 6.1) |
| `src/asciidoctrine/columns.py` | **179** | 59 | **88%** | Cohesive `cols` DSL parser (raise to `>= 95%` in Phase 1; export `parse_cols` in `__all__`; reuse in `table_layout.py`) |
| `src/asciidoctrine/__init__.py` | **138** | 12 | 100% | Public facade (drop `loads()`/`dumps()` in Task 2.2; export `parse_cols`, `resolve_docinfo`, `FootnoteRegistry`, `ExtensionBlock`, `MacroHandler`, `parse_header`, `ASTCache`, `MemoryASTCache`, `parse_to_asg`; drop `clear_ast_cache` in Task 6.1) |
| `src/asciidoctrine/transformers/base_transformer.py` | **62** | 37 | 100% | Cohesive base utility + shared `consolidate_adjacent_text_nodes` |
| `src/asciidoctrine/attributes.py` | **34** | 22 | 100% | Cohesive attribute string helpers (retain) |

### Downstream Workarounds & Open Issues Resolved by This Plan

- **D1 (Issue #141):** Multi-line paragraph after `Listing` splits into separate `Paragraph`s -> fixed in Task 0.3 (`paragraph.-2`, `indented_literal.-1`).
- **D2 (Golem Tripwire #1):** `[sidebar]` on `====` stays `Example` -> fixed in Task 0.2 (`Sidebar` promotion + serialization).
- **D3 (Issue #136 & Golem Tripwire #3):** `Node` constructors reject `attributes=` / custom plugin blocks -> `attributes=` added in Task 2.0; temporary container `name=` superseded by canonical `ExtensionBlock` in Task 4.1 so `NodeVisitor` dispatch stays intact.
- **D4 (`asciidoctype` bug & Issue #140):** `ASGResolver(catalog, "test.adoc")` positional inversion + boilerplate 3-step ASG parse -> fixed in Task 2.5 (`ASGResolver(catalog=None, current_file_id="root")`) & Task 6.1 (`ASTCache` / `MemoryASTCache` + `parse_to_asg()`).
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
- [x] **Step 0.3 (Gate II `0.2.0a8` Baseline):** Run Golem `pytest`, `ruff`, `golem build --clean`, and `benchmarks/bench_golem.py --json-out tmp/golem_bench_0_2_0a8_full.json` on `asciidoctrine==0.2.0a8` (`golem 3b6afa0`, 3 runs, 69 pages): Cold Full-Site **`903.035s`** (`872.2s`–`934.7s`, 15m 03s), Warm No-Op **`1.366s`**, Warm Template-Only **`37.040s`**, Warm Single-Doc Edit **`7.459s`**, Peak RSS **`693.93 MiB`**.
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

### Post-Phase-2 Incremental Additions & 7-Repo Architecture Review (2026-12-11..13)

- [x] **Follow-up Feature & Helper Commits Landed Post-Gate-IV:**
  - `asciidoctrine`: `c55f0df` (`Example -> Admonition` promotion metadata preservation), `2ba29f3` (multiline attribute continuations, `Node.markers`, `[STYLE.role]` shorthand — `#174`, `#175`, `#176`), `6346e5f` (headless `asg_helpers.py`: `extract_plain_text`, `get_document_title`, `partition_table_rows` — `#180`, `#181`).
  - Sibling adoptions on `refactor/asciidoctrine-next`: `asciidocstring` (`e3a7d77`, `baf5393`), `asciidoctest` (`5233f48`), `asciidoctype` (`2cd53c5`), `sphinx-asciidoctrine` (`5a5af4a`), `golem` (`34f06f9`, `cf34c42`, plus active `xfail` tripwires `5eccc3d` for `asciidoctype#9` & `#10`).
- [x] **Stage 1 & Stage 2 Ecosystem Architecture Review (2026-12-13):**
  - Audited all 7 repos (`asciidoctrine`, `asciimath2mathml`, `asciidocstring`, `asciidoctest`, `asciidoctype`, `sphinx-asciidoctrine`, `golem`) as a single system, establishing Phases 3–5 below prior to AST caching (Phase 6) and final conformance (Phase 7).

---

### Phase 3 — Ecosystem Remediation P0: Live Bug Fixes, Typing Blind Spots & Packaging Hygiene (+ Gate V Smoke)

#### Task 3.1: `asciimath2mathml` P0 Correctness, Exception Narrowing & Python `>=3.11` Floor (`refactor/asciidoctrine-next`, `asciimath2mathml#5`)
- [x] **Step 1:** Create branch `refactor/asciidoctrine-next` off `main` (`3448e68`) in `c:\Users\Owner\Documents\GitHub\asciimath2mathml`; write failing RED tests for:
  - Internal non-parse exceptions propagating instead of being swallowed into `<mtext>` (`strict=False`) or mislabeled `AsciiMathSyntaxError` (`strict=True`).
  - Large operators with subscript-only (`sum_i`, `prod_i`, `int_0`, `oint_C`, `iint_D`, `iiint_V`) emitting `<munder>` consistently with `sub_sup` (`<munderover>`).
  - Compound `text(...)` expressions (e.g., `text(a+b)` or `text(x^2)`) constructing a valid `<mtext>` without mutating child `ET.Element.tag` in place.
  - 1-row vs. multi-row `[...]` `matrix` parity with `_build_matrix`.
- [x] **Step 2:** Narrow `except (ParseError, Exception)` to `except UnexpectedInput` in `src/asciimath2mathml/core.py:73`; unify `under_ops` across `sub` and `sub_sup` (`src/asciimath2mathml/transformer.py:75,113`); construct a fresh `ET.Element("mtext")` in `unary("text", ...)` (`transformer.py:376-379`); deduplicate `matrix` / `matrix_rows` / `matrix_row` onto `_build_matrix` (`transformer.py:297-359`); replace private `functools._CacheInfo` import (`core.py:7`) with a public `Protocol` / `NamedTuple` type alias; bump `requires-python = ">=3.11"`, `ruff` `target-version = "py311"`, and CI/classifiers to drop EOL Python 3.10.
- [x] **Step 3:** Run `pytest --cov=asciimath2mathml`, `ruff format --check .`, `ruff check .`, and `mypy src`; independent reviewer subagent & commit.

#### Task 3.2: `asciidoctrine` P0 — TCK Adapter Fix, Explicit `nodes.__all__`, Python `>=3.11` Floor & Dependency Hygiene (`asciidoctrine#184`)
- [x] **Step 1:** Write failing RED tests in `tests/test_resolver.py` and `tests/test_public_api.py` covering `ASGResolver.resolve(..., include_locations=False)` / TCK canonicalization (verifying `bin/tck-adapter.py` invokes `ASGResolver()` without passing `Document` as `catalog: WorkspaceCatalog | None`) and verifying `asciidoctrine.nodes.__all__` exports every concrete AST `Node` class.
- [x] **Step 2:** Fix `bin/tck-adapter.py:39` (`ASGResolver()` instead of `ASGResolver(ast)`) and move `clean_asg_for_tck` logic into `src/asciidoctrine/resolver.py` (`include_locations: bool = True` / TCK output helper); define complete `__all__` in `src/asciidoctrine/nodes.py`; bump `requires-python = ">=3.11"` and `ruff` `target-version = "py311"` in `pyproject.toml` and drop `3.10` from `.github/workflows/ci.yml`; remove unused `asciidoctest` and `asciidocstring` pins from `[project.optional-dependencies].test` (`pyproject.toml:35`); include `bin/tck-adapter.py` in `mypy` checks.
- [x] **Step 3:** Run `pytest -k "not functional" -q`, `ruff`, `mypy src/asciidoctrine bin/tck-adapter.py`, and `./run-tck.sh`; independent reviewer subagent & commit.

#### Task 3.3: `sphinx-asciidoctrine` P0 — Python `>=3.11` Floor, Hatchling, Strict Mypy & Sphinx Logging (`sphinx-asciidoctrine#16`; refs `sphinx-asciidoctrine#5`, `sphinx-asciidoctrine#6`)
- [x] **Step 1:** Write failing RED tests in `c:\Users\Owner\Documents\GitHub\sphinx-asciidoctrine\tests` asserting that malformed `.adoc` pages and malformed docstrings emit structured Sphinx warnings via `sphinx.util.logging` (causing `sphinx-build -W` to fail non-zero rather than silently exiting `0` with inline `.. error::` directives).
- [x] **Step 2:** Update `pyproject.toml`: switch `[build-system]` from `setuptools` to `hatchling`, lower `requires-python` from `">=3.14"` to `">=3.11"` with `ruff` `target-version = "py311"` (matching the ecosystem floor and `sphinx>=7.0`, unblocking `asciidoctrine[docs]` resolution on Python 3.11–3.13), and remove global `ignore_missing_imports = true` (scoping any override strictly to untyped third-party packages if needed, never `asciidoctrine` or `asciidocstring`).
- [x] **Step 3:** Deduplicate docstring parsing glue across `src/sphinx_asciidoctrine/__init__.py` and `parser.py`, delete dead `except ImportError` branches on mandatory `asciidocstring`, log parse errors via `sphinx.util.logging.getLogger(__name__).warning(..., location=...)`, define `__all__`, and delete the unused `rootdir` fixture in `tests/conftest.py`.
- [x] **Step 4:** Run `pytest`, `ruff`, `mypy src`, and self-hosting `sphinx -W -b html docs docs/_build/html`; independent reviewer subagent & commit.

#### Task 3.4: `asciidoctype`, `asciidocstring`, `asciidoctest` & `golem` P0 — `py.typed`, Python `>=3.11` Floor, Block MathML, Discovery & `_asg_cache` Fix
- [x] **Step 1 (`asciidoctype` — `asciidoctype#11`):** Add `src/asciidoctype/py.typed`; bump `requires-python = ">=3.11"`, `ruff` `target-version = "py311"`, `mypy` `python_version = "3.11"`, and drop EOL `3.10` from classifiers/CI; write RED/GREEN tests in `tests/test_stem_math.py` asserting `<math ... display="block">` on block `[asciimath]` and `[stem]` nodes across both `html5` and `xhtml` (`core_templates/{html5,xhtml}/{stem,passthrough}.html`); refresh `pylock.toml`; run `pytest`, `ruff`, `mypy src/asciidoctype` & commit.
- [x] **Step 2 (`asciidocstring` — `asciidocstring#16` & `asciidoctest` — `asciidoctest#23`):** Bump `requires-python = ">=3.11"`, `ruff` `target-version = "py311"`, and drop EOL `3.10` from classifiers/CI in both repos; delete redundant transitive `lark` pins (`asciidocstring/pyproject.toml:26`, `asciidoctest/pyproject.toml:23`); align `asciidoctest/docs/conf.py:10` version dynamically via `importlib.metadata.version("asciidoctest")`; write RED/GREEN tests in `asciidoctest` fixing `pytest_collect_file` (`pytest_plugin.py:58`) so `.py` docstrings using `[source]` (default Python), `[listing]`, or `>>>` are collected instead of skipped by `r"\[source[^\n\]]*?python"`, and surface parse/collection errors instead of bare `except Exception: pass`; run `pytest`, `ruff`, `mypy` in both repos & commit.
- [x] **Step 3 (`golem` — `golem#44`):** Remove `module = "asciidoctype.*"` `ignore_missing_imports = true` (`pyproject.toml:138-140`) and `# type: ignore[import-untyped]` (`src/golem/renderer.py:37`); delete dead `tomli; python_version < '3.11'` (`pyproject.toml:31`); stop mutating input `node["_golem_uid"]` in-place in `GolemRenderer.get_listing_uid()` (`renderer.py:94-120`); write RED/GREEN tests in `tests/test_engine.py` fixing:
  1. `BuildEngine._asg_cache` (`src/golem/engine.py:380-385,445-447,550-556`) so editing an `include::` partial invalidates/evicts cached parent ASGs instead of returning stale output when the parent's own `source_sha` is unchanged; and
  2. `BuildEngine.check()` (`src/golem/engine.py:812-903`) broken hook call sites so `check()` invokes `on_build_start(config=self.config)` (initializing `apidoc`'s `_configured_max_resolve_depth` and running pre-flight checks), passes `strict=getattr(self.config, "strict", False)` to `on_asg_created`, and converts `GolemBuildAbortError` / `on_ast_created` / `on_asg_created` exceptions into structured error `Diagnostic`s instead of bare `logging.warning` calls so `golem check --strict` fails non-zero when plugin checks fail.
  Run `pytest`, `ruff`, `mypy src/golem` & commit.

#### Task 3.5: Gate V Execution — 7-Repo Post-P0 Smoke, Typecheck & Conformance Gate
- [x] **Step 1:** Install all 7 local branches (`asciidoctrine` `refactor/maintainability` + 6 siblings on `refactor/asciidoctrine-next`) editable into verification environments; verify zero CRLF (`w/crlf`) across all 7 repos.
- [x] **Step 2:** Run `pytest`, `ruff check`, `ruff format --check`, and unmasked `mypy` across all 7 repos (0 errors).
- [x] **Step 3:** Run `./run-tck.sh` (verifying repaired `bin/tck-adapter.py`), `$PY -m sphinx -W -b html docs/ docs/_build/html` in `asciidoctrine` and `sphinx-asciidoctrine`, and `golem build --clean` (**Gate V Smoke**).

---

### Phase 4 — Ecosystem Remediation P1: High-Leverage Upstream Contracts, Extension Hooks & Monkeypatch Elimination (+ Gate VI -> PAUSE #4)

#### Task 4.1: `asciidoctrine` P1 Contracts — `Listing.code_line`, `parse_header()`, `ExtensionBlock`, `macro_handlers` & `extract_plain_text` `dlist` Support (`asciidoctrine#185`; refs `asciidoctrine#132`, `asciidoctrine#136`, `asciidoctrine#180`)
- [x] **Step 1:** Write failing RED tests in `tests/test_nodes_unit.py`, `tests/test_blocks_parsing.py`, `tests/test_asg_helpers.py`, `tests/test_resolver.py`, and `tests/test_header_fast_parse.py` for:
  - `Listing.code_line -> int`: exact 1-based line number of the first content line (accounting for attributes, titles, delimiters, leading blank lines if stripped, and `Preprocessor.line_map` offsets).
  - `ExtensionBlock(kind: str, blocks=..., inlines=..., attributes=...)` (`name == "extension"`, `to_dict()` emitting `"name": "extension", "kind": kind`), while removing custom `name=` overrides from `Open`, `Listing`, `Sidebar`, `Section`, `Admonition`, and `Example` so `node.name` is strictly canonical and `NodeVisitor` dispatch (`visit_open`, `visit_listing`, etc.) is never bypassed.
  - `MacroHandler` protocol & `ASGResolver(..., macro_handlers: Mapping[str, MacroHandler] | None = None)` hook expanding custom block/inline macros (`name::target[attrs]`, `name:target[attrs]`) into `Node | Sequence[Node]` during semantic resolution so domain macros run identically in Golem, Sphinx, and standalone callers.
  - `parse_header(source: str) -> DocumentHeaderInfo` (`title`, `attributes`, `has_content_body`) scanning only through the document header without running two-pass body Earley parsing, matching full-parse header semantics.
  - `extract_plain_text` extracting `DescriptionList` / `dlist` `terms` + `blocks` without downstream duck-typed wrappers.
- [x] **Step 2:** Implement `Listing.code_line`, `ExtensionBlock`, `MacroHandler` / `ASGResolver(macro_handlers=...)`, `parse_header()`, and `dlist` `terms` handling in `asg_helpers.py`; export `ExtensionBlock`, `MacroHandler`, `DocumentHeaderInfo`, and `parse_header` in `asciidoctrine.__all__`.
- [x] **Step 3:** Run `$PY bin/bench.py --tier quick --compare tmp/bench_post_phase2.json`, `pytest -k "not functional" -q`, `ruff`, `mypy`, `sphinx -W`; independent reviewer subagent & commit.

#### Task 4.2: `asciidocstring` P1 — `SECTION_ALIASES`, Role Deduplication, `from_sections()` Direct Build & Signature Cleanup (`asciidocstring#17`)
- [x] **Step 1:** Write failing RED tests in `c:\Users\Owner\Documents\GitHub\asciidocstring\tests` for public `SECTION_ALIASES` and `classify_section_title(title: str)` exports, `TypeError` when passing a `str` as `safe_mode` to `parse()` (removing legacy overloaded parameter shim), and `from_sections()` building semantic models directly without round-tripping through Lark.
- [x] **Step 2:** Export `SECTION_ALIASES` and `classify_section_title()` in `src/asciidocstring/__init__.py`; collapse the 5x copy-pasted `deprecated`/`versionadded`/`versionchanged` role blocks in `src/asciidocstring/semantics.py` into a single `_extract_lifecycle_role()` helper and deduplicate `_parse_return_term` / `_parse_yield_term`; type `_semantics_cache: DocstringSemantics | None = None` (`document.py:107,233`, removing `# type: ignore[no-any-return]`); delete `isinstance(safe_mode, str)` overload in `document.py:589-594`; construct `AsciiDocStringDocument` / `DocstringSemantics` directly from Griffe sections in `griffe_bridge.from_sections()`.
- [x] **Step 3:** Run `pytest --cov=asciidocstring --cov-fail-under=100`, `ruff`, `mypy`; independent reviewer subagent & commit.

#### Task 4.3: `asciidoctest` P1 — `ExecutableBlock`, Native `fast_check`, Package-Aware Loader, `language_runners` & `context_factory` Hooks (`asciidoctest#24`, `asciidoctest#19`, `asciidoctest#22`)
- [x] **Step 1:** Write failing RED tests in `c:\Users\Owner\Documents\GitHub\asciidoctest\tests` for:
  - Frozen `ExecutableBlock` extraction using `Listing.code_line` and `Node.markers` directly (zero `asciidocstring.visitors` subclassing, zero `# type: ignore[attr-defined]` monkeypatching, accurate line numbers under `preprocess_directives=True`).
  - `extract_test_blocks(..., fast_check=True)` / `extract_docstring_tests()` skipping Lark cleanly when no listing/doctest markers exist (`asciidoctest#19`).
  - `load_module_from_path(path)` resolving nested package `__init__.py` hierarchies cleanly without `ImportError` on relative imports (`asciidoctest#22`).
  - Populated `want`, `got`, and `lineno` fields in `TestFailureDetail` when doctests fail.
  - Pluggable `LanguageRunner` protocol (`language_runners` map on `run_test_blocks` / `run_adoc_tests` + `register_language_runner()` with built-in `"python"` default) and `context_factory: Callable[[ExecutableBlock], AbstractContextManager[dict[str, Any]]] | None = None` hook for seeding globals/fixtures and deterministic teardown around block execution.
- [x] **Step 2:** Implement `ExecutableBlock`, `extract_test_blocks()`, `load_module_from_path()`, `LanguageRunner` / `language_runners`, and `context_factory`; delete `SafeTestBlockExtractorVisitor`, `_get_title_text` / `_marker_present` multi-shape shims, `align_block_line_numbers()`, and the 3x duplicated `importlib` / module-walking loops across `docstring_extractor.py`, `pytest_plugin.py`, and `unittest_integration.py`; capture structured `(want, got, lineno)` in `CustomDocTestRunner`; migrate `asciidoctest` to standard `src/asciidoctest/` package layout matching the other 6 repos.
- [x] **Step 3:** Run `pytest`, `ruff`, `mypy`; independent reviewer subagent & commit.

#### Task 4.4: `asciidoctype` P1 — Callout-Safe `highlight_code`, `get_listing_uid`, Bound `render_math`, `@trusted_markup`, Layered `search_paths` & `view_providers` Hook (`asciidoctype#12`, `asciidoctype#9`, `asciidoctype#10`; refs `golem#41`)
- [x] **Step 1:** Write failing RED tests in `c:\Users\Owner\Documents\GitHub\asciidoctype\tests` for:
  - `AsciiDoctypeRenderer.highlight_code()` preserving `<i class="conum" data-value="N"><b>N</b></i>` badges when syntax-highlighting listings with callouts (`asciidoctype#9`).
  - `AsciiDoctypeRenderer.get_listing_uid(node, ctx)` generating deterministic per-render listing IDs cached in `ctx` without mutating `node` (`asciidoctype#10`).
  - `AsciiDoctypeRenderer.render_math(formula, variant, display)` replacing ZPT `__import__()` calls in `stem.html` & `passthrough.html` with consistent variant routing (`asciimath` -> `asciimath2mathml.convert(formula, display=display)`, `latexmath`/`latex`/`stem` -> `latex2mathml`).
  - `@trusted_markup` decorator recognized by `linter.py` (allowing removal of `"asciimath2mathml"`, `"latex2mathml"`, and `"passthrough.html"` special cases in `linter.py:22-27,88`, and ensuring `core_templates` pass `lint_template_source()` cleanly with zero warnings).
  - `AsciiDoctypeRenderer(search_paths=..., plugin_search_paths=..., view_providers=...)` where explicit user/theme `search_paths` override `plugin_search_paths` (removing global `_PLUGIN_TEMPLATE_DIRS` / `register_template_directory`), `ViewProvider` callables populate derived block views via `get_derived_views(node, ctx)` for headless HTML5 consumers, and the 3 pass-through `asciidoctrine` helper re-exports are removed from `asciidoctype.__all__` and `AsciiDoctypeRenderer` methods (retained in template `ctx`).
- [x] **Step 2:** Implement all 6 contracts in `src/asciidoctype/renderer.py`, `linter.py`, `__init__.py`, and `core_templates/`; audit recursive `**/*.html` globs with `(mtime_ns, size)` keys in `audit_search_paths()`.
- [x] **Step 3:** Run `pytest --cov=asciidoctype --cov-fail-under=95`, `ruff`, `mypy src/asciidoctype`; independent reviewer subagent & commit.

#### Task 4.5: `golem` P1 — `GolemSpecs` Hook Overhaul, Asset/Template/Watch Hooks & Workaround Deletion (`golem#46`; refs `golem#41`)
- [x] **Step 1 (Overhaul `GolemSpecs` & Call Sites in `plugins/__init__.py`, `engine.py`, `staleness.py`, `assets.py`, `cli.py`):** Write failing RED tests in `tests/test_plugins.py`, `tests/test_staleness.py`, `tests/test_assets.py`, and `tests/test_cli.py`, then implement:
  - **Remove `on_pre_parse(raw_content)`** outright under Zero-Shim Policy (`src/golem/plugins/__init__.py:188`, `engine.py:602-624, 836-850`).
  - **Re-parameterize `on_ast_created(ast: Document, doc_path: Path, config: GolemConfig, strict: bool = False) -> Document`** (`plugins/__init__.py:213`, `engine.py:390, 861`) and **`on_post_render(html_content: str, doc_path: Path, out_path: Path, config: GolemConfig) -> str`** (`plugins/__init__.py:299`, `engine.py:719`).
  - **Add `golem_template_dirs(config: GolemConfig) -> list[Path]`** wired into `StalenessTracker._get_template_search_paths()` (`staleness.py:253`) and `BuildEngine` `plugin_search_paths` (`engine.py:592`).
  - **Add `golem_static_dirs(config: GolemConfig) -> list[Path]`** wired as the plugin static layer (above default theme, below workspace/user themes so user themes can override plugin CSS/JS) in `sync_static_assets()` (`assets.py:70-95`) and tracked by `StalenessTracker`.
  - **Add `golem_watch_dirs(config: GolemConfig) -> list[Path]`** wired into `golem serve` `watch_directories` (`cli.py:1370-1374`, alongside `static_dir` and `plugins_dir`), with `apidoc` returning configured `api_packages` source roots.
  - **Add `golem_external_inputs(config: GolemConfig) -> list[Path]`** in `StalenessTracker._scan_changed_files()` (`staleness.py:459-495`) so non-`.adoc` external plugin inputs (`.yaml`, `.json`, `.bib`) are hashed from the very first build and reliably delivered in `changed_files` to `golem_mark_stale`.
  - **Update `golem new plugin` template (`cli.py:934-995`)** to scaffold `on_build_start`, `on_asg_created` (using `ExtensionBlock` + `TemplateContext`), and `on_check_document` instead of `on_post_render`.
- [x] **Step 2 (Adopt Sibling P1 Contracts & Delete Workarounds):**
  - Delete `_patch_asciidoctest_docstring_fastpath()` and `_resolve_package_module()` in `src/golem/plugins/doctest/runner.py:15-72`, calling `asciidoctest`'s native fast-path & `load_module_from_path()`.
  - Delete `GolemRenderer.highlight_code()` and `GolemRenderer.get_listing_uid()` overrides in `src/golem/renderer.py`, wire `golem/views.py` as an `asciidoctype` `ViewProvider` (retiring `golem/views_protocol.py`), mark Golem's custom HTML emitter methods with `@asciidoctype.trusted_markup` (cleaning `render_signature_html`), and convert the two `xfail` tripwires in `tests/test_upstream_tripwires.py` (`asciidoctype#9`, `asciidoctype#10`) into normal passing regression tests.
  - Switch `golem.plugins.apidoc` (`sources.py`, `docstrings.py`, `apidoc/__init__.py`) from `.name = ...` mutation and import-time `register_template_directory()` to `ExtensionBlock(kind=...)` and `@hookimpl def golem_template_dirs(config)`.
  - Import `SECTION_ALIASES` and `classify_section_title` from `asciidocstring` (deleting mirrored `_SECTION_ALIASES` / `_semantic_role` in `primitives.py:63-92,202-227` and deduplicating `_slugify`), and replace `extract_metadata_from_doc()` (`src/golem/metadata.py:99-150`) with `asciidoctrine.parse_header()`.
- [x] **Step 3:** Run `pytest`, `ruff`, `mypy src/golem`, and `golem build --clean`; independent reviewer subagent & commit.

#### Task 4.6: Gate VI Execution — Post-P1 Ecosystem Smoke & Benchmark (-> PAUSE #4)
- [x] **Step 1:** Run `$PY bin/bench.py --compare tmp/bench_post_phase2.json --json-out tmp/bench_post_phase4_p1.json` in `asciidoctrine`.
- [x] **Step 2:** Run full `pytest`, `ruff`, and `mypy` across all 7 repos (0 errors, 0 `xfail` upstream tripwires remaining in `golem`).
- [x] **Step 3:** Run `golem build --clean` (**Gate VI Smoke**) and `benchmarks/bench_golem.py --compare tmp/golem_bench_phase2_full.json --json-out tmp/golem_bench_phase4_p1.json` (**Gate VI Benchmark**, measuring cold/incremental impact of `parse_header()`, native `asciidoctest` fast-path, and lean `GolemRenderer`).
- [x] **Step 4 — PAUSE #4:** Present Gate VI results for Owner evaluation before Phase 5 structural consolidation.
  - **Gate VI Benchmark Summary (`tmp/bench_post_phase4_p1.json` & `golem/tmp/golem_bench_phase4_p1.json`):**
    - `asciidoctrine` (`--tier quick`, 9 matched docs):
      - vs. Phase 2 (`tmp/bench_post_phase2.json`): **Parse `0.96x` | End-to-End `1.04x`**, `ItemsDelta +0.0%` (`+0.1%` on `repo_readme`); standalone `parse_inlines` `1.66x` (`inline_plain_short`), `1.54x` (`inline_plain_long`).
      - vs. original `be1163f` baseline (`tmp/bench_be1163f_baseline.json`): **Parse `0.67x` | End-to-End `0.73x`** (`long_dlist_25K` `1.15x`, `single_paragraph_40L` `1.00x`, `repo_readme` `0.81x`, `large_table_50R` `0.47x`) — wall-clock run under active Windows load; deterministic Earley `ItemsDelta` remains `+0.0%` vs. Phase 2.
    - `golem` (`benchmarks/bench_golem.py`, 3 runs, full-site 69 pages, `e64db79` on `asciidoctrine 5b089fb`):
      - **Cold Full-Site (69 pages):** `105.285s` median (`103.387s`–`108.263s`, peak RSS `611.76 MiB`).
      - **Warm No-Op (0 pages):** `0.883s` median.
      - **Warm Template-Only (69 pages):** `12.551s` median.
      - **Warm Single-Doc Edit (1 page):** `1.304s` median.

---

### Phase 5 — Ecosystem Remediation P2: Full Renderer Neutrality, Canonical IR & Modular Grammar (+ Gate VII -> PAUSE #5)

#### Task 5.1: Full Renderer Neutrality — Relocate `DocutilsRenderer`, `sphinx_ext` & `ReSTSerializerVisitor` into `sphinx-asciidoctrine` (`asciidoctrine#186`, `asciidocstring#18`, `sphinx-asciidoctrine#17`)
- [x] **Step 1 (`asciidoctrine` — `asciidoctrine#186`):** Move `src/asciidoctrine/docutils_backend.py`, `src/asciidoctrine/sphinx_ext.py`, and `tests/test_docutils_backend.py` into `sphinx-asciidoctrine` (zero shim per Constraint #3). Rewrite the 3 inline/docinfo assertions in `asciidoctrine/tests/{test_docinfo.py,test_inlines_parsing.py}` to assert on `asciidoctrine` AST/ASG directly; remove `docutils` and `types-docutils` from `asciidoctrine/pyproject.toml` `[test]` dependencies (retaining `sphinx-asciidoctrine` in `[docs]`); verify `asciidoctrine` has zero `docutils` or `sphinx` imports anywhere in `src/` or `tests/`.
- [x] **Step 2 (`asciidocstring` — `asciidocstring#18`):** Move `ReSTSerializerVisitor` and `tests/test_renderer.py` from `asciidocstring` into `sphinx-asciidoctrine` (`src/sphinx_asciidoctrine/rest_serializer.py`, exposing `docstring_to_rest(doc: AsciiDocStringDocument) -> str`). Delete `AsciiDocStringDocument.to_rest()` and `src/asciidocstring/visitors.py` (`AsciiDocStringDocument.extract_tests()` returns `list(self.semantics.examples)` directly, eliminating duplicated `Listing` visitor logic); remove `docutils` from `asciidocstring/pyproject.toml` `[test]` dependencies; verify `asciidocstring` is 100% output-renderer neutral.
- [x] **Step 3 (`sphinx-asciidoctrine` — `sphinx-asciidoctrine#17`; refs `sphinx-asciidoctrine#4`, `#7`–`#12`):** Add `asciimath2mathml>=0.3.0b1` to `sphinx-asciidoctrine/pyproject.toml` dependencies; update `DocutilsRenderer.visit_stem` / `visit_inlinestem` to compile `variant == "asciimath"` formulas via `asciimath2mathml.convert(formula, display="block" | "inline")` into MathML (`nodes.raw(..., format="html")`); implement `render_docstring_to_docutils(doc, document)` using `DocutilsRenderer` + semantic `nodes.field_list` emitters and wire `sphinx_asciidoctrine.parser.Parser` (`sphinx-autodoc2`) directly to it while keeping `docstring_to_rest(doc)` for `sphinx.ext.autodoc`'s line-based `process_docstring` hook; register Sphinx events `app.add_event("asciidoc-ast-parsed")` `(app, ast, docname)` and `app.add_event("asciidoc-asg-resolved")` `(app, asg, docname)` plus config value `asciidoc_macro_handlers` (forwarded to `ASGResolver(macro_handlers=...)`) and emit both events in `AsciiDocParser.parse()` before `DocutilsRenderer.visit()`.
- [x] **Step 4:** Run `pytest --cov`, `ruff`, and `mypy` across `asciidoctrine`, `asciidocstring`, and `sphinx-asciidoctrine` (`>= 95%` coverage on all relocated modules in `sphinx-asciidoctrine`), plus `sphinx -W -b html docs/ docs/_build/html` in both `sphinx-asciidoctrine` and `asciidoctrine`; independent reviewer subagent & commit.

#### Task 5.2: Canonical IR Normalization, Multi-Document Hooks (`golem`) & Layered Templates (`asciidoctype`) (`asciidoctype#13`, `golem#47`)
- [x] **Step 1 (`asciidoctype` — `asciidoctype#13`):** Route `ExtensionBlock` dicts (`name == "extension"`, `kind == "<template>"`) in `AsciiDoctypeRenderer.render()` to `<kind>.html`; strip legacy multi-key/AST fallbacks from `core_templates/` (`hasattr(node, 'roles')`, 3-way `isinstance(title, list | dict | str)`, `index` vs `number`, `principal` vs `inlines`); configure `PageTemplateLoader` for `target_format="xhtml"` to search `[core_templates/xhtml, core_templates/html5]` and delete the 34 byte-identical duplicate templates from `core_templates/xhtml/` (retaining only true XHTML void-element/doctype overrides: `break.html`, `document.html`, `image.html`, `image_inline.html`, `thematic_break.html`, after reconciling `passthrough.html`).
- [x] **Step 2 (`golem` — `golem#47`):**
  - Standardize `golem`'s internal pipeline (`src/golem/renderer.py`, `plugins/index_glossary.py`, `diagnostics.py`) strictly on `asciidoctrine.nodes.Node` up to the single serialization boundary in `render_body(doc.to_dict())` (deleting all dual `isinstance(..., dict)` vs `Node` and dict-vs-object warning branches); declare `doc_path` and `strict` directly on `GolemSpecs.on_asg_created` (`src/golem/plugins/__init__.py`) and delete runtime `on_asg_created.spec.argnames` mutation (`src/golem/engine.py:202-206`).
  - Wire a build-scoped `asciidoctrine.WorkspaceCatalog` across `BuildEngine.build_site()` and `BuildEngine.check()` (replacing isolated per-page `ASGResolver()` calls at `engine.py:411, 876` so cross-document `xref:other.adoc#section[]` resolves titles and reports broken targets) and add `@hookspec def on_workspace_indexed(catalog: WorkspaceCatalog, config: GolemConfig) -> None` + `golem_macro_handlers(config: GolemConfig) -> dict[str, MacroHandler]`.
  - Add `@hookspec def golem_discover_virtual_pages(config: GolemConfig, cache: BuildCache) -> list[VirtualPage]` (`VirtualPage(rel_path, source_or_ast, metadata, dependencies)` wired into `BuildEngine` target discovery `engine.py:560-575` and `NavigationBuilder.discover_navigation()` `navigation.py:87`).
  - Add `@hookspec def on_navigation_built(nav_tree: list[dict[str, Any]], config: GolemConfig) -> list[dict[str, Any]]` invoked once per build in `_get_cached_nav_tree()` (`engine.py:642`), migrating `NavigationHelpersPlugin`'s site-wide flattening work out of per-page `on_template_context`.
  - Add `@hookspec def on_check_document(ast: Document, asg: Document, doc_path: Path, config: GolemConfig) -> list[Diagnostic]` invoked in both `build_site()` and `check()` so linter/auditor plugins return structured `Diagnostic` records.
- [x] **Step 3:** Write unit & integration tests covering virtual pages, cross-doc `WorkspaceCatalog` xrefs, `on_navigation_built`, and `on_check_document`; run `pytest`, `ruff`, and `mypy` in `asciidoctype` and `golem`, plus `golem build --clean` and `golem check --strict`; independent reviewer subagent & commit.

#### Task 5.3: `asciidoctrine` Modular `.lark` Grammar Split & Lark `1.3.x` Resilience (`asciidoctrine#187`)
- [x] **Step 1:** Write failing RED tests in `tests/test_grammar_modular.py` and `tests/test_earley_optimizer.py` verifying:
  - Pass-1 block grammar and Pass-2 inline grammar assemble via clean concatenation of `src/asciidoctrine/grammars/{blocks.lark, inlines.lark, shared.lark, pass1_bindings.lark}` with zero unused block terminals (`TABLE_CELL`, `LISTING_CONTENT`, `OUTER_*`, `DLIST_MARKER_*`) present in `get_inline_parser()`'s lexer, while custom single-file `grammar_file=` paths in tests continue to work.
  - Importing `asciidoctrine` and running `parse_to_ast()` succeeds cleanly with a `RuntimeWarning` (falling back to unoptimized Lark) when `lark.parsers.earley_common` or `predict_and_complete` internals are unavailable/mocked out, and when `ASCIIDOCTRINE_NO_EARLEY_OPT=1` is set.
- [x] **Step 2:** Split `src/asciidoctrine/grammar.lark` into `src/asciidoctrine/grammars/{blocks.lark, inlines.lark, shared.lark, pass1_bindings.lark}` (Python string concatenation in `src/asciidoctrine/grammar.py`, **no** Lark `%import`), deleting comment-string splitting, `_BLOCK_DROP_INLINE_TERMINALS`, duplicate `block_macro` string literals, and `re.sub` rule rewrites; update `AGENTS.md` key file paths and grammar learnings.
- [x] **Step 3:** Guard `lark.parsers.earley_common.Item` and `re._parser` imports inside `src/asciidoctrine/earley_optimizer.py`; relax `lark==1.3.1` -> `lark>=1.3.1,<1.4` in `asciidoctrine/pyproject.toml`; add a non-blocking/canary CI matrix entry in `.github/workflows/ci.yml` testing latest `lark` + `ASCIIDOCTRINE_NO_EARLEY_OPT=1`.
- [x] **Step 4:** Run `pytest -k "not functional" -q`, `ChartBounds`, `$PY bin/bench.py --tier quick --compare tmp/bench_post_phase4_p1.json` (confirming `ItemsDelta +0.0%` on Pass-1), `ruff`, `mypy`, `sphinx -W`; independent reviewer subagent & commit.

#### Task 5.4: Gate VII Execution — Post-P2 Structural Smoke, Benchmark & Ecosystem Profiling (-> PAUSE #5)
- [x] **Step 1:** Run full `$PY bin/bench.py --compare tmp/bench_post_phase4_p1.json --json-out tmp/bench_post_phase5_p2.json` + `ChartBounds` + `./run-tck.sh` in `asciidoctrine` (`ItemsDelta = +0.0%` across all 9 quick docs + 5 inline benchmarks).
- [x] **Step 2:** Run `pytest`, `ruff`, and `mypy` across all 7 repos, plus `$PY -m sphinx -W -b html docs/ docs/_build/html` in `asciidoctrine` and `sphinx-asciidoctrine` (0 errors, 0 warnings).
- [x] **Step 3:** Run `golem build --clean` (**Gate VII Smoke**) and `benchmarks/bench_golem.py --compare tmp/golem_bench_phase4_p1.json --json-out tmp/golem_bench_phase5_p2.json` (**Gate VII Benchmark**: Cold `110.824s`, Warm No-Op `0.701s` 1.26x, Warm Template-Only `11.796s` 1.06x, Warm Single-Doc Edit `0.908s` 1.44x).
- [x] **Step 4 (Pre-Phase-6 Ecosystem Profiling — Validate Highest-Impact Optimization):** Profiled Golem cold/warm builds, Sphinx `-E` builds, standalone `asciidoctrine` hot paths, and `tracemalloc` memory:
  - Fixed top-2 Golem cold-build bugs immediately (`152757e`: `_build_link_map` caching `-40.1s` + `extract_used_node_types` $O(2^d)$ traversal fix `-26.4s`, cutting profiled cold build by ~27%) and added `apidoc` mtime fast-path (`acb814d`) + filed `webmaven/golem#48`.
  - Measured `ASTCache` cold-build ceiling on Golem at `0.8%` (`0.90s` / `118.28s` parse time; Sphinx `-E` ceiling `18–21%`), while `earley_forest.visit` is `44–46%` of standalone parse time (`48.1s` in Golem), `griffe` `get_module` is `24.3s`, and `table_cell` recursive `parse_to_ast` is `7.6s` (322 calls).
- [x] **Step 5 — PAUSE #5:** Owner evaluated Gate VII profiling results and approved deferring `ASTCache` to the next wave in favor of Revised Phase 6 (`asciidoctrine` hot-path + `parse_to_asg()`) and Phase 6B (`golem` Griffe cache + `golem#48`).

---

### Phase 6 — `asciidoctrine` Hot-Path Optimization (`earley_forest.visit`, `table_cell` Pass-2), `parse_to_asg()` & Gate VIII (-> PAUSE #6)

- [x] **Task 6.1 (`asciidoctrine` — `table_cell` Pass-2 `parse_inlines()` & `parse_to_asg()` — `asciidoctrine#140`):**
  - Route non-`a`-style single-paragraph table cells in `BlockTransformer.table_cell` directly to Pass-2 `parse_inlines()` instead of recursive `parse_to_ast()` (preserving `a`-style block cells and multi-paragraph cells).
  - Add top-level `parse_to_asg(source, ..., catalog=None, current_file_id="root", macro_handlers=None, include_locations=True) -> dict[str, Any]` exported in `asciidoctrine.__all__` and replace `use_cache: bool` / `_cached_parse_to_ast` / `clear_ast_cache()` cleanly.
  - Unit tests, `dev.ps1 verify`, `sphinx -W`, independent reviewer subagent & commit.
- [x] **Task 6.2 (`asciidoctrine` — `earley_forest.visit` / SPPF Hot-Path Optimization):**
  - Profile and optimize the `lark.parsers.earley_forest.visit` SPPF-to-CST bottleneck (`44–46%` of standalone parse time, `48.1s` in Golem) while preserving 100% AST/TCK parity and `ItemsDelta <= +0.0%`.
  - Unit tests, `dev.ps1 verify`, `bin/bench.py --tier quick --compare tmp/bench_post_phase5_p2.json`, independent reviewer subagent & commit.
- [x] **Task 6.3 — Gate VIII Execution (Dependent Updates, Smoke & Benchmarks -> PAUSE #6):**
  - Adopt `parse_to_asg()` in `asciidoctrine/bin/tck-adapter.py` (`f2a4263`, 13/13 upstream Node.js TCK) & `docs/how-to-custom-renderer.adoc`, `asciidoctype` (`tests/` & `examples/gallery/generate_gallery.py`, `asciidoctype#14`), and `golem` (`src/golem/views.py` + `tests/test_renderer.py` & `tests/test_upstream_tripwires.py`); verified all 7 repos (`pytest`, `ruff`, `mypy`, `sphinx -W` in `asciidoctrine` and `sphinx-asciidoctrine`).
  - Run `asciidoctrine` `bin/bench.py --compare tmp/bench_post_phase5_p2.json --json-out tmp/bench_post_phase6_opt.json` (**2.33x** parse / **2.20x** end-to-end geometric mean across all 9 matched docs, `ItemsDelta = +0.0%`), `golem build --clean` (**Gate VIII Smoke**, 69 pages), and `benchmarks/bench_golem.py --compare tmp/golem_bench_phase4_p1.json --json-out tmp/golem_bench_phase6_opt.json` (**Gate VIII Benchmark**: Cold Full-Site **`83.846s`** median / `78.497s` min vs `110.824s` Gate VII [**1.32x**] & `105.285s` Gate VI [**1.26x**], Warm Template-Only **`5.797s`** vs `11.796s` Gate VII [**2.04x**] & `12.551s` Gate VI [**2.17x**], Warm Single-Doc Edit **`0.835s`** vs `0.908s` Gate VII [**1.09x**] & `1.304s` Gate VI [**1.56x**], Warm No-Op **`0.853s`**, Peak RSS **`587.75 MiB`**).
  - **PAUSE #6:** Present Gate VIII results for Owner evaluation before Phase 6B.

---

### Phase 6B — `golem` Performance & Simplification (`apidoc` Griffe Cache & `golem#48` Unified Single Scan) + Gate IX (-> PAUSE #7)

- [x] **Task 6B.1 (`golem` — `apidoc` Build-Scoped Griffe Module Cache):**
  - Eliminate redundant `griffe` `visitor.py:get_module` calls (2,739 calls / `24.3s` in cold build) by sharing a build-scoped module/object lookup cache across `apidoc` macro expansions.
  - Unit tests, `.\bin\verify.ps1`, independent reviewer subagent & commit.
- [x] **Task 6B.2 (`golem#48` — Unified Single `(mtime_ns, size)` Scan for `StalenessTracker` & `apidoc`):**
  - Store `(st_mtime_ns, st_size)` alongside `sha256` in `.golem/cache.json` to skip reading/hashing unchanged files.
  - Unify `apidoc`'s `.py` scanning with `StalenessTracker` via `golem_external_inputs` / `golem_discover_virtual_pages`, removing `_apidoc_stubs_up_to_date()` and the duplicate pre-build directory walk.
  - Unit tests, `.\bin\verify.ps1`, independent reviewer subagent & commit.
- [x] **Task 6B.3 — Gate IX Execution (Golem Smoke & Cold/Warm/Cold-No-Op Benchmark -> PAUSE #7):**
  - Run `golem build --clean` (**Gate IX Smoke**, 69 pages), `golem check --strict` (exit 0), 3x cold-process CLI no-op (`2.124s` median: `2.080s`–`2.158s`), and `benchmarks/bench_golem.py --compare tmp/golem_bench_phase6_opt.json --json-out tmp/golem_bench_phase6b_golem.json` (**Gate IX Benchmark** — `golem d41b22e` + `asciidoctrine 4a6c119`):
    - **Cold Full-Site (69 pages):** **`37.399s`** (`36.65s`–`44.74s`) vs `83.846s` Gate VIII (**2.24x / `-46.45s`**) and `110.824s` Gate VII (**2.96x**).
    - **Peak RSS (Cold):** **`151.89 MiB`** vs `587.75 MiB` (**`-435.86 MiB` / 3.87x less RAM**).
    - **Warm No-Op (0 pages):** **`0.260s`** vs `0.853s` (**3.28x / `-69.5%`**).
    - **Warm Single-Doc Edit (1 page):** **`0.334s`** vs `0.835s` (**2.50x / `-60.0%`**).
    - **Warm Template-Only (69 pages):** **`5.350s`** vs `5.797s` (**1.08x**; **2.35x** vs Gate VI `12.551s`).
  - **PAUSE #7:** Present Gate IX results for Owner evaluation before Phase 7 final conformance sweep.

---

### Phase 7 — Final 7-Repo Conformance Gate Before Merge

- [x] **Step 1:** Verify zero CRLF (`w/crlf`) files across `asciidoctrine` and all 6 sibling `refactor/asciidoctrine-next` branches.
- [x] **Step 2:** Core unit + local TCK + coverage (`>= 95%` overall and on every refactored/relocated module across `asciidoctrine` and siblings).
- [x] **Step 3:** 244 real-world doctests (`.\bin\dev.ps1 doctest`).
- [x] **Step 4:** Official upstream Node.js TCK (`.\bin\dev.ps1 tck` — 100% conformance).
- [x] **Step 5:** Static linters & unmasked strict `mypy` across all 7 repos (`.\bin\dev.ps1 lint` + sibling suites — 0 errors).
- [x] **Step 6:** Strict Sphinx docs builds in `asciidoctrine` and `sphinx-asciidoctrine` (`$PY -m sphinx -W -b html docs/ docs/_build/html` — 0 warnings) + clean self-hosted `golem build --clean` in `golem`.
- [x] **Step 7:** Final benchmark summary (`$PY bin/bench.py --compare tmp/bench_be1163f_baseline.json --json-out tmp/bench_post_phase7_final.json` and `benchmarks/bench_golem.py --compare tmp/golem_bench_0_2_0a8_full.json --json-out tmp/golem_bench_phase7_final.json`).

---

### Phase 8 — Unified `Node` Architecture (Design 1), Pre-Release Public API Stabilization & Gate X (-> PAUSE #8)

Ordered along the release dependency chain (`asciidoctrine` -> `asciidocstring` / `asciidoctest` / `asciidoctype` -> `golem` / `sphinx-asciidoctrine`) to permanently eliminate the `Node` vs. ASG `dict` split, lock long-lived 1.0+ public contracts, and preserve `ASTCache` forward-compatibility before cutting coordinated releases. **Branch workflow (Owner decision):** Phases 0–7 are merged on `main`; execute Phase 8 on fresh feature branches off `main` across all 7 repositories (preserving any in-flight `docs/golem-migration` or `bugfixes` branches).

> **Core Architectural Invariant (Design 1 — Locked):**
> - Across all 7 Python packages, **typed `Node` instances (`Document`, `BlockNode`, `InlineNode`) are the sole in-memory tree representation** for *both* unresolved syntax (AST) and resolved semantics (ASG), with zero untyped dict islands (`SourceSpan`, `ColumnSpec`, `FootnoteEntry`, `AsciiDocDiagnostic`) and truthful `isinstance` inheritance (`Image` vs. `InlineImage`, metadata `Header`/`Author`/`Revision` on `Node`, no vestigial `Node.children`).
> - `asciidoctrine`'s public API is **100% parser-engine agnostic** (no `lark.Lark` factories or `grammar_file` parameters in public signatures) and **self-contained** (`Document.diagnostics` carries both permissive syntax degradations and semantic resolver warnings, backed by a root `AsciiDocError` exception hierarchy).
> - Untyped ASG dictionaries (`dict[str, Any]`) exist **strictly as an output serialization format** in `src/asciidoctrine/asg_serializer.py` (`serialize_to_asg(node)`), symmetric with `serialize_to_asciidoc(node)` and quarantined at the Eclipse TCK / JSON-export boundary (`bin/tck-adapter.py`, `golem` `views="asg"` JSON preview).
> - `Node.to_dict()` / `Title.to_list()` and `src/asciidoctrine/asg_helpers.py` (`extract_plain_text`, `get_document_title`, `partition_table_rows`) are **removed completely** (Zero-Shim Policy).

#### Tier 1 — `asciidoctrine` Core `Node` Unification, `asg_serializer` Extraction & Public API Lock

- [x] **Task 8.1 (`asciidoctrine` — Pure Typed `Node` Hierarchy, `SourceSpan`, `ColumnSpec`, `FootnoteEntry` & `asg_serializer` Extraction):**
  - **Eliminate remaining dict islands inside `Node` (`SourceSpan` & `ColumnSpec`):**
    - Introduce `@dataclass(frozen=True, slots=True) class SourceSpan` (`start_line: int`, `start_col: int`, `end_line: int`, `end_col: int`, `file: str | None = None`; exported in `asciidoctrine.__all__`) and migrate `Node.location: SourceSpan | None` across `nodes.py`, `transformers/`, `auditor.py`, and `resolver.py`.
    - Introduce `@dataclass(frozen=True, slots=True) class ColumnSpec` (`index: int`, `width: str`, `halign: str = "left"`, `valign: str = "top"`, `style: str = "default"`; exported in `asciidoctrine.__all__`) in `src/asciidoctrine/columns.py`, updating `parse_cols() -> list[ColumnSpec]`, `Table.columns: list[ColumnSpec] | None`, and `transformers/table_layout.py`.
  - **Truthful `Node` subclass inheritance & retire vestigial `Node.children`:**
    - Separate inline images (`image:target[]`, `icon:name[]`) into `InlineImage(InlineNode)` (`name="image"`, `type="inline"`, symmetric with `Stem`/`InlineStem` and `Passthrough`/`InlinePassthrough`; export `InlineImage` in `asciidoctrine.__all__`) while keeping `Image(BlockNode)` strictly block-level (`type="block"`, removing the runtime `type=` parameter on `Image.__init__`).
    - Change `Author` and `Revision` to subclass `Node` directly (`type="metadata"`, matching `Header` and `Docinfo`) rather than `InlineNode` / `BlockNode`.
    - Remove the unused `self.children: list[Node]` list on base `Node` so child nodes live exclusively in typed subclass collections (`blocks`, `inlines`, `items`, `rows`, `cells`, `terms`).
  - **Typed `FootnoteEntry`:** Replace untyped `dict[str, Any]` entries in `FootnoteRegistry` (`src/asciidoctrine/footnotes.py`) and `Document.footnotes` with `@dataclass(slots=True) class FootnoteEntry` (`id: str | None`, `index: int`, `inlines: list[Node]`, `@property def text(self) -> str`), eliminating internal `n.to_dict()` calls during semantic resolution. Export `FootnoteEntry` in `asciidoctrine.__all__`.
  - **Extract `asg_serializer.py` & remove `Node.to_dict()` / `asg_helpers.py`:**
    - Create `src/asciidoctrine/asg_serializer.py` (`ASGSerializerVisitor(NodeVisitor)` + `serialize_to_asg(node: Node, *, strict_tck: bool = False, include_locations: bool = True) -> dict[str, Any] | list[dict[str, Any]]`), converting `SourceSpan`, `ColumnSpec`, and `FootnoteEntry` at the JSON edge and absorbing all `.to_dict()` / `.to_list()` logic from `nodes.py` plus `_strip_locations()` and `clean_asg_for_tck()` from `resolver.py` (deleting the duplicate `clean_asg_for_tck` in `tests/test_local_tck.py`). Remove `.to_dict()`, `.to_list()`, and `_should_serialize_attributes` from `nodes.py`; export `serialize_to_asg` in `asciidoctrine.__all__`.
    - Fold the remaining domain logic from `src/asciidoctrine/asg_helpers.py` onto typed `Node` classes (`Document.document_title: str | None`, `Table.partition_rows() -> tuple[list[TableRow], list[TableRow]]`, `Node.id: str | None`, `Node.role: str | None`, and `DescriptionListItem.plain_text`) and **delete `src/asciidoctrine/asg_helpers.py`**.
    - **Informative cold-path `Node.__getattr__` (`if not TYPE_CHECKING:`):** Guarded behind `if not TYPE_CHECKING:` so `mypy --strict` never disables static attribute checking on `Node`, add `def __getattr__(self, name: str) -> Never:` on base `Node` that fast-exits with `raise AttributeError(name)` when `name.startswith("_")` (keeping `hasattr`, `deepcopy`, and `pickle` zero-overhead) and otherwise raises an informative `AttributeError` pointing to `node.attributes.get(name)` when `name in self.attributes`, listing `self.get_child_collections()` / `difflib.get_close_matches` for typos or wrong child collections, and directing `.get` / `.to_dict` calls to typed `Node` attributes or `serialize_to_asg(node)`.
    - **Typed `Node` query & inspection helpers (`find_all`, `find_first`, `pretty`) and `__all__` hygiene:**
      - Add `Node.find_all(node_type: type[NodeT] | tuple[type[NodeT], ...], *, role: str | None = None) -> list[NodeT]` and `Node.find_first(node_type: type[NodeT] | tuple[type[NodeT], ...], *, role: str | None = None) -> NodeT | None` on base `Node` (backed by `self.walk()`) for 1-line `mypy`-narrowed queries without `NodeVisitor` boilerplate.
      - Add `Node.pretty(*, include_locations: bool = False) -> str` on base `Node` to emit a compact, indented human-readable tree outline for REPL and `pytest` debugging.
      - Define a complete, explicit `__all__` in `src/asciidoctrine/nodes.py` covering every concrete `Node` subclass, and tidy top-level `src/asciidoctrine/__init__.py` `__all__` to export core bases/protocols (`Node`, `BlockNode`, `InlineNode`, `Document`, `ExtensionBlock`, `SourceSpan`, `ColumnSpec`, `FootnoteEntry`, `NodeVisitor`, `NodeTransformer`) + entry points/loaders/errors while removing the arbitrary partial re-exports (`Section`, `Paragraph`, `Text`, `Docinfo` — imported from `asciidoctrine.nodes` instead).
  - Update `bin/tck-adapter.py`, `tests/test_local_tck.py`, and ASG-JSON unit tests to call `serialize_to_asg(..., strict_tck=True)` explicitly.
  - Unit tests, `.\bin\dev.ps1 verify`, upstream Node.js TCK (13/13), independent reviewer subagent & commit.

- [x] **Task 8.2 (`asciidoctrine` — Engine-Agnostic `parse()` / `parse_ast()` / `resolve()` API, Hide Lark Internals & `Loader.confined`):**
  - **Demote Lark internals from public surface:** Rename `get_document_parser` -> `_get_document_parser` and `get_inline_parser` -> `_get_inline_parser` (removing both from `asciidoctrine.__all__`), rename `clear_parser_cache()` -> `clear_caches()` (engine-neutral), and remove `grammar_file` from public `parse()`, `parse_ast()`, and `parse_inlines()` signatures so `1.0` never exposes `lark.Lark` or `.lark` file internals (preserving freedom for future linear-time inline scanners or native accelerators).
  - Replace `parse_to_ast` and `parse_to_asg` in `src/asciidoctrine/lark_parser.py` (and `asciidoctrine.__all__`) with:
    - `parse_ast(source: str, *, ...) -> Document`: unresolved syntax-level `Document` for round-trip serialization, linters, and pre-resolution inspection (all optional arguments keyword-only after `source` so a future `cache: ASTCache | None = None` parameter is 100% additive).
    - `parse(source: str, *, catalog: WorkspaceCatalog | None = None, current_file_id: str = "root", macro_handlers: Mapping[str, MacroHandler] | None = None, ...) -> Document`: parses via `parse_ast()` and resolves via `ASGResolver(...).resolve(doc, in_place=True)`, returning a resolved semantic `Document` (all optional arguments keyword-only after `source`).
    - `parse_inlines(source: str, *, ...) -> list[Node]`: all optional arguments keyword-only after `source`.
    - **`os.PathLike` support & `parse_file()` / `parse_ast_file()`:** Accept `str | os.PathLike[str] | None` for `base_dir` across `parse()`, `parse_ast()`, `FsLoader`, and `Preprocessor`, and add `parse_file(path: str | os.PathLike[str], *, ...) -> Document` and `parse_ast_file(path: str | os.PathLike[str], *, ...) -> Document` (exported in `asciidoctrine.__all__`) that read UTF-8 source and automatically wire `base_dir=Path(path).parent`, `current_file_id=Path(path).name`, and `SourceSpan.file` / `AsciiDocSyntaxError.filepath`.
  - Unify `ASGResolver` (`src/asciidoctrine/resolver.py`): replace split `ASGResolver.resolve() -> dict`, `ASGResolver.resolve_to_ast() -> Document`, and module-level `resolve_to_ast()` with:
    - `ASGResolver.resolve(self, node: NodeT, *, in_place: bool = False) -> NodeT`: pure by default (`copy.deepcopy(node)` when `in_place=False`; mutates directly when `in_place=True`, preserving copy-on-get freedom for future `ASTCache`).
    - Module-level `resolve(node: NodeT, *, catalog: WorkspaceCatalog | None = None, current_file_id: str = "root", macro_handlers: Mapping[str, MacroHandler] | None = None, in_place: bool = False) -> NodeT` — thin 1-line delegate to `ASGResolver(...).resolve(node, in_place=in_place)` with identical `NodeT` generic typing and defaults (exported in `asciidoctrine.__all__`; retire `resolve_to_ast`).
  - Update `WorkspaceBuilder` (`src/asciidoctrine/workspace.py`): replace `resolved_asg_graphs: dict[str, dict[str, Any]]` with `resolved_documents: dict[str, Document]`, and change `WorkspaceBuilder.build() -> dict[str, Document]`.
  - **Secure-by-construction `Loader`-only confinement:** Remove `safe_mode` completely from `parse_ast()`, `parse()`, `Preprocessor`, and `Document.__init__()`; rename `safe_mode` -> `confined: bool = True` (`self.confined: bool`) on `FsLoader` and `MemoryLoader` (`src/asciidoctrine/loader.py`, updating `WorkspaceBuilder`'s default loader). Default `parse_ast(source, *, base_dir=...)` constructs `FsLoader(base_dir=..., confined=True)` automatically; when `loader` is passed without `base_dir`, `Preprocessor` defaults `base_dir` from `loader.base_dir` so unconfined callers write `loader=FsLoader(d, confined=False)` without repeating `d`.
  - Unit tests, `.\bin\dev.ps1 verify`, upstream Node.js TCK (13/13), independent reviewer subagent & commit.

- [x] **Task 8.3 (`asciidoctrine` — `AsciiDocError` Hierarchy, `AsciiDocDiagnostic` & Self-Contained `Document.diagnostics`):**
  - **Root exception hierarchy (`src/asciidoctrine/errors.py` & `preprocessor.py`, exported in `asciidoctrine.__all__`):** Introduce `class AsciiDocError(Exception)` as the package-root exception, parenting `class AsciiDocSyntaxError(AsciiDocError, ValueError)`, `class AsciiDocConfinementError(AsciiDocError, PermissionError)` (raised by `FsLoader` / `MemoryLoader` when `confined=True` rejects path escape), and existing `PreprocessorError(AsciiDocError)` / `CircularIncludeError(PreprocessorError)` (reusing the existing preprocessor exceptions rather than inventing duplicate classes, while preserving `ValueError` / `PermissionError` compatibility and giving callers a single `except AsciiDocError:` boundary).
  - **Typed `AsciiDocDiagnostic` & `Document.diagnostics`:** Introduce `@dataclass(frozen=True, slots=True) class AsciiDocDiagnostic` in `src/asciidoctrine/errors.py` (exported in `asciidoctrine.__all__`) with single-source-of-truth pure-data fields (`severity`, `code`, `message`, `target: str | None = None`, `span: SourceSpan | None = None`, plus read-only `@property` getters `.file`, `.line`, `.column` reading from `span` — **no** duplicate coordinate fields and **no** live `Exception` or frame references, keeping `deepcopy`/serialization safe for future `ASTCache`).
  - Add `Document.diagnostics: list[AsciiDocDiagnostic]` (`nodes.py`), populated by permissive `parse_ast(..., strict=False)` when syntax errors degrade into paragraphs *and* extended by `ASGResolver.resolve()` so `doc = parse(source)` carries all syntax and semantic diagnostics directly on `doc.diagnostics` without forcing callers to instantiate `ASGResolver` manually. Migrate `ASGResolver.warnings` and `WorkspaceBuilder.warnings` to `list[AsciiDocDiagnostic]`, remove unused `import warnings` in `src/asciidoctrine/auditor.py`, and leave legacy `--` open-block `DeprecationWarning` single-channel via `warnings.warn()`.
  - Unit tests, `.\bin\dev.ps1 verify`, independent reviewer subagent & commit.

- [x] **Task 8.4 (`asciidoctrine` — Implicit Table Header Row Promotion):**
  - Update `BlockTransformer.table` (`src/asciidoctrine/transformers/block_transformer.py`) to follow the AsciiDoc implicit header rule: when the first row begins on the line immediately after the opening `|===` delimiter and is followed by a blank line (and neither `%noheader` nor `options="noheader"` is set), promote `"header"` into the table's options so `table.partition_rows()` emits `<thead><tr><th>` across both `asciidoctype`/`golem` and `sphinx-asciidoctrine` while preserving 100% TCK conformance.
  - Unit + TCK-style regression tests, `.\bin\dev.ps1 verify`, upstream Node.js TCK (13/13), independent reviewer subagent & commit.

#### Tier 2 — Downstream Pure-`Node` Migration, Renderer Templates & Public API Cleanup

- [x] **Task 8.5 (`asciidoctype` — Pure-`Node` Renderer, `ViewProvider` & Chameleon Template Migration):**
  - Update `AsciiDoctypeRenderer.render(self, node: Node, context: dict[str, Any] | None = None) -> str`, `asciidoctype.render(node: Node, ...)`, `ViewProvider = Callable[[Node, dict[str, Any] | None], Sequence[dict[str, Any]] | None]`, `extract_col_widths(self, node: Table)` (consuming typed `ColumnSpec` instances), and `highlight_code(self, node: Node, ...)` in `src/asciidoctype/renderer.py` to accept `asciidoctrine.Node` instances exclusively (raising `TypeError` on `dict` or non-`Node`, and dispatching inline images cleanly via `isinstance(node, InlineImage)`).
  - Remove imports of deleted `extract_plain_text`, `get_document_title`, and `partition_table_rows`; use `node.plain_text`, `doc.document_title`, and `table.partition_rows()` directly.
  - For permissive-mode dangerous URI sanitization (`javascript:`, `vbscript:`, `data:text/html`), shallow-copy `effective_node = copy.copy(node)` and clear `target`/`src` without mutating the caller's `Node`.
  - Migrate all 45 Chameleon templates under `src/asciidoctype/core_templates/{html5,xhtml}/` from `dict` `.get(...)` expressions to typed `Node` attributes/properties (`node.inlines`, `node.blocks`, `node.items`, `node.variant`, `node.id`, `node.role`, `node.attributes.get(...)`, `node.title.inlines` when `node.title` is truthy, `header.title.inlines`, `table.partition_rows()`, `FootnoteEntry` & `ColumnSpec` fields). Update `pyproject.toml` description and tests (`parse()` -> `Node` -> `render(node)`).
  - Unit tests, `.\bin\verify.ps1`, independent reviewer subagent & commit.

- [x] **Task 8.5B (`asciidoctype` — Zero-Regret 1.0 Public Surface, `ViewSpec`, `render_source()` & `AsciiDocError` Hierarchy):**
  - **Ecosystem exception root & location-aware diagnostics (`src/asciidoctype/exceptions.py`, `renderer.py`, `__init__.py`):**
    - Introduce `class AsciiDoctypeError(AsciiDocError)` (inheriting from `asciidoctrine.AsciiDocError`) parenting `AsciiDoctypeRenderingError(AsciiDoctypeError)` (`node: Node | None = None`, `span: SourceSpan | None = None`) and `AsciiDoctypeSecurityError(AsciiDoctypeRenderingError)`. Export `AsciiDoctypeError` and `__version__` in `asciidoctype.__all__`.
    - Replace verbose failure text in `AsciiDoctypeRenderer.render()` with concise, source-span-aware messages (`"Failed to render <Node> at file:line:col (format='html5'): <err>"`).
  - **Typed `ViewSpec` & `TemplateFinding` dataclasses (zero untyped dict islands):**
    - Introduce `@dataclass(frozen=True, slots=True) class ViewSpec` (`id: str`, `label: str`, `content: str`, `language: str = ""`) in `src/asciidoctype/renderer.py` (exported in `asciidoctype.__all__`), updating `ViewProvider = Callable[[Node, dict[str, Any] | None], Sequence[ViewSpec] | None]` and `AsciiDoctypeRenderer.get_derived_views(...) -> list[ViewSpec]`.
    - Upgrade `TemplateFinding` (`src/asciidoctype/linter.py`) to `@dataclass(frozen=True, slots=True)` with `severity: Literal["warning", "error"]`, accept `str | os.PathLike[str]` across `audit_template()`, `audit_template_directory(*, recursive: bool = True)`, and `audit_search_paths(search_paths: Sequence[str | os.PathLike[str]], *, strict: bool = False)`, and export `lint_template_source` + `audit_template_directory` in `asciidoctype.__all__`.
  - **Keyword-only `*` signatures, `os.PathLike[str]`, `render_source()` & unified `clear_caches()`:**
    - Enforce keyword-only `*` options and `os.PathLike[str]` path parameters on `AsciiDoctypeRenderer.__init__(self, *, target_format: TargetFormat = "html5", ...)` and `render(node: Node, *, target_format: TargetFormat = "html5", ...)`.
    - Add one-shot `render_source(source: str, *, base_dir: str | os.PathLike[str] | None = None, strict_parse: bool = True, ...) -> str` (`parse(source, ...)` -> `render(doc, ...)`, exported in `asciidoctype.__all__`).
    - Replace split `clear_loader_cache()` / `clear_audit_cache()` in public `asciidoctype.__all__` with unified `clear_caches()`.
  - Unit tests, `.\bin\verify.ps1`, independent reviewer subagent & commit.

- [x] **Task 8.6 (`asciidocstring` & `asciidoctest` — Adopt `parse_ast()`, `SourceSpan` & Pre-Release Public API Cleanup):**
  - **`asciidocstring`**: Migrate `parse_to_ast` -> `parse_ast` (`src/asciidocstring/document.py`) and `node.location[0].get("line", 1)` -> `node.location.start_line` (`src/asciidocstring/semantics.py`); keep idiomatic Python `warnings.warn()` (for `pytest -W error` / Sphinx / Griffe compatibility), make `AsciiDocSyntaxWarning` subclass `AsciiDocStringWarning` so callers have one base warning category, and rename `asciidocstring.parse(..., safe_mode=...)` to `strict: bool` (resolving the semantic collision where `asciidocstring` used `safe_mode` to mean permissive syntax fallback).
  - **`asciidoctest`**: Migrate `parse_to_ast` -> `parse_ast` (`src/asciidoctest/core.py`), export `__version__` in `src/asciidoctest/__init__.py`, and remove the duplicate pre-1.0 alias `test_docstrings = extract_and_run_docstring_tests` (updating any internal/sibling callers to `extract_and_run_docstring_tests`).
  - Unit tests and `.\bin\verify.ps1` in both repos, independent reviewer subagent & commits.

- [x] **Task 8.6B (`asciidocstring` — Zero-Regret 1.0 Models, Unified `DocstringDeprecation`, `parse_object()`, `diagnostics` & Plain-Prose Fast-Path):**
  - **Ecosystem exception root & `__version__` export (`document.py`, `__init__.py`):**
    - Make `AsciiDocStringParseError(AsciiDocError, ValueError)` inherit from `asciidoctrine.AsciiDocError`, and export `"__version__"` in `asciidocstring.__all__`.
  - **Model hygiene & consolidation (`src/asciidocstring/models.py`, `document.py`, `semantics.py`, `griffe_bridge.py`):**
    - Add `@dataclass(slots=True)` across all semantic models and type `raw_entry: Node | None = None` instead of `Any | None`.
    - Eliminate dual unsynchronized booleans on `DocstringParam`: keep `optional: bool = False` as the single stored field and expose `@property def is_required(self) -> bool: return not self.optional`.
    - Consolidate competing `DocstringDeprecated(version, reason)` and `DeprecationDoc(since, replacement, note)` into a single `@dataclass(slots=True) class DocstringDeprecation` (`version: str | None = None`, `reason: str = ""`, `replacement: str | None = None`), unifying `doc.deprecated: DocstringDeprecation | None` across `[deprecated]` blocks and `:deprecated:` attribute entries (deleting `DocstringDeprecated`, `DeprecationDoc`, and `doc.deprecated_role`).
    - Delete the `TestBlock = DocstringExample` alias, add `markers: tuple[str, ...] = ()` on `DocstringExample` (populated from `listing.markers`), and delete manual `_has_test_marker()` in `document.py`.
  - **Keyword-only `parse()`, `parse_object()`, & `doc.diagnostics`:**
    - Enforce keyword-only options on `parse(docstring: str, *, strict: bool = True, style: DocstringStyle = "asciidoc") -> AsciiDocStringDocument`, `AsciiDocStringDocument(raw_source: str, *, strict: bool = True)`, and `extract_tests(self, *, language: str = "python", requires_test_marker: bool = False) -> list[DocstringExample]`.
    - Add `parse_object(obj: object, *, strict: bool = True, style: DocstringStyle = "asciidoc") -> AsciiDocStringDocument` (`inspect.getdoc(obj) or ""`, exported in `__all__`).
    - Expose `doc.diagnostics: list[AsciiDocDiagnostic]` on `AsciiDocStringDocument` combining `ast.diagnostics` and semantic/fallback diagnostics alongside `warnings.warn()`.
  - **Fix unreachable `_parse_auto` guard & add native plain-prose fast-path (`document.py`):**
    - Fix the unreachable `and bridge_doc.has_semantic_sections` bug in `_parse_auto()` (`document.py:547`) so plain-prose docstrings under `style="auto"` no longer fall through to full Lark parsing.
    - Short-circuit plain trigger-free docstrings in `AsciiDocStringDocument._parse()` directly to `Document(blocks=[Paragraph(inlines=[Text(...)])])` without invoking Lark (~20–50x speedup on plain summary docstrings).
  - Unit tests, A/B benchmark check, `.\bin\verify.ps1`, independent reviewer subagent & commit.

- [x] **Task 8.6C (`asciidoctest` — Typed `TestSuiteResult` & `TestFailureDetail` Dataclasses, Orthogonal Top-Level Runners, `ExecutionMode` & `AsciiDocError` Root):**
  - **Ecosystem exception root (`src/asciidoctest/runner.py`):**
    - Make `AsciiDocTestFailure(AsciiDocError, AssertionError)` inherit from both `asciidoctrine.AsciiDocError` and `AssertionError`.
  - **Eliminate `TypedDict` islands & dunder-attribute smuggling (`src/asciidoctest/core.py`, `docstring_extractor.py`, `runner.py`):**
    - Convert `TestFailureDetail` to `@dataclass(frozen=True, slots=True)` (`lineno: int`, `got: str`, `want: str`, `name: str`, `message: str`).
    - Convert `TestSuiteResult` to `@dataclass(frozen=True, slots=True)` (`total: int`, `passed: int`, `failed: int`, `failures: tuple[TestFailureDetail, ...] = ()`, `@property def ok(self) -> bool: return self.failed == 0`).
    - Clean up `ExecutableBlock` (`@dataclass(frozen=True, slots=True)`): replace private mutable `_markers`/`_roles`/`_attributes`, duplicate `.content`/`.line_number` aliases, manual `has_marker()` re-parsing, and `"__section_title__"`/`"__section_id__"` dict smuggling with typed public fields (`language: str`, `code: str`, `line: int`, `is_interactive: bool = False`, `markers: tuple[str, ...] = ()`, `roles: tuple[str, ...] = ()`, `attributes: Mapping[str, Any] = field(default_factory=dict)`, `section_title: str = "Document"`, `section_id: int = 0`).
  - **Orthogonal, keyword-only public entry points & `ExecutionMode` (`src/asciidoctest/__init__.py`, `core.py`, `parser.py`, `runner.py`, `docstring_extractor.py`, `unittest_integration.py`):**
    - Export `ExecutionMode = Literal["explicit", "eager"]` and use `os.PathLike[str]`, keyword-only `*` options, and consistent `fail_fast: bool = False` defaults across a complete top-level API (eliminating downstream imports from private `asciidoctest.parser` / `asciidoctest.runner` submodules):
      - `extract_blocks(source: str, *, mode: ExecutionMode | None = None, preprocess_directives: bool = False, base_dir: str | os.PathLike[str] | None = None) -> list[ExecutableBlock]`
      - `extract_blocks_file(path: str | os.PathLike[str], *, mode: ExecutionMode | None = None, preprocess_directives: bool = False) -> list[ExecutableBlock]`
      - `run_blocks(blocks: Sequence[ExecutableBlock], *, globs: dict[str, Any] | None = None, fail_fast: bool = False, language_runners: Mapping[str, LanguageRunner] | None = None, context_factory: ... = None) -> TestSuiteResult`
      - `run_adoc(source_or_path: str | os.PathLike[str], *, is_path: bool | None = None, globs: dict[str, Any] | None = None, mode: ExecutionMode = "explicit", fail_fast: bool = False, ...) -> TestSuiteResult`
      - `run_docstrings(target: str | os.PathLike[str] | types.ModuleType, *, mode: ExecutionMode = "explicit", fail_fast: bool = False, ...) -> TestSuiteResult`
      - Explicit typed signatures on `DocFileSuite(*paths: str | os.PathLike[str], mode: ExecutionMode = "explicit")` and `DocTestSuite(module: str | types.ModuleType, *, mode: ExecutionMode = "explicit")`, and demote internal `load_module_from_path` from top-level `__all__`.
  - Unit tests, `coverage run -m pytest` + `.\bin\verify.ps1`, independent reviewer subagent & commit.

- [x] **Task 8.7 (`golem` & `sphinx-asciidoctrine` — Pure-`Node` Pipeline, Adopt Upgraded 1.0 Sibling APIs, Delete `dict` Bridges, Align `GolemSpecs` & Wire Template Linting):**
  - **`golem`**:
    - Adopt `parse_ast()` / `parse_ast_file()`, `parse()` / `parse_file()`, `ASGResolver(...).resolve(ast, in_place=True)`, `Node.find_all()`, `Document.diagnostics` / typed `AsciiDocDiagnostic` (`Diagnostic.from_resolver_warning` in `src/golem/diagnostics.py`, deleting defensive dict-probing), `SourceSpan` (`node.location.start_line` in `views.py`), `FootnoteEntry`, `AsciiDocError` / `AsciiDocConfinementError`, `serialize_to_asg()` (used **only** to format JSON text for `views="asg"` in `src/golem/views.py`), `FsLoader(base_dir=self.content_dir, confined=True)` with `PathLike` `base_dir=doc_path.parent` (dropping `safe_mode=20` in `views.py`), `doc.document_title`, and `node.plain_text`.
    - Adopt upgraded sibling contracts from Tasks 8.5B–8.6C: `asciidoctype.ViewSpec` in `src/golem/views.py` / `src/golem/renderer.py`, `asciidocstring.parse(raw, strict=False, style=style)` + unified `DocstringDeprecation` (`doc.deprecated`) in `src/golem/plugins/apidoc/`, and top-level `asciidoctest.extract_blocks()` / `run_blocks()` / `run_docstrings(..., fail_fast=...)` + `TestSuiteResult` attributes in `src/golem/plugins/doctest/runner.py` (removing private `asciidoctest.parser` / `asciidoctest.runner` imports).
    - **Eliminate all `dict` tree conversions, `Node.children` fallbacks, and dual-mode branches** in `src/golem/renderer.py` and `src/golem/views.py`: delete `to_dict()` in `render_body()` and dead `hasattr(node, "children")` branches; rewrite `_ensure_section_ids()` (and `_rewrite_adoc_xrefs()` once `bugfixes` is integrated), `generate_toc_html()`, `collect_node_types()`, `check_listing_views()`, `_strip_view_attributes()`, and `extract_listing_views()` to operate strictly on `Node` instances (zero `isinstance(..., dict)` tree branches), passing `Node` directly into `GolemRenderer.render()`.
    - Migrate Golem's Chameleon templates (`src/golem/plugins/apidoc/templates/html5/*.html` and any theme block templates) from `node.get(...)` to `Node` attribute/property access matching Task 8.5.
    - Declare `cache: BuildCache | None = None` explicitly on `GolemSpecs.on_asg_created` (`src/golem/plugins/__init__.py`) while preserving `_invoke_doc_hook`, and wire `asciidoctype.audit_search_paths()` into `BuildEngine.build_site()` and `BuildEngine.check()` (`Diagnostic(code="template-security" | "template-syntax")`).
  - **`sphinx-asciidoctrine`**:
    - Adopt `parse_ast(..., loader=FsLoader(base_dir=base_dir, confined=False))`, `ASGResolver(...).resolve(ast, in_place=True)`, `Image | InlineImage` typing in `visit_image`, and `FootnoteEntry` across `src/sphinx_asciidoctrine/__init__.py` and `src/sphinx_asciidoctrine/docutils_backend.py`.
  - Unit tests, `.\bin\verify.ps1`, `golem doctest`, `golem check --strict`, `golem build --strict`, and `sphinx -W` in `sphinx-asciidoctrine`, independent reviewer subagent & commits.

#### Tier 3 — Packaging Parity & Gate X Final Release-Train Conformance (-> PAUSE #8)

- [x] **Task 8.8 (All 7 Repos — `pyproject.toml`, Version Single-Sourcing, `mypy` & Coverage Gate Alignment):**
  - Standardize `requires-python = ">=3.11"` across **all 7 repos** (lowering `golem` from `>=3.12` to `>=3.11` if no 3.12-only features are required), align static `version` + `__version__` single-sourcing (fixing missing static `version` in `asciidocstring/pyproject.toml`), set `coverage` `fail_under` thresholds (`90`–`95%` across all 7 repos, fixing `asciidocstring`'s `fail_under = 100`), and enable strict `mypy` in `asciimath2mathml/pyproject.toml`.
  - Verify `.\bin\dev.ps1 verify` (`asciidoctrine`) and `.\bin\verify.ps1` (all 6 siblings) exit `0` with zero `w/crlf` files.

- [x] **Task 8.9 — Gate X Execution (7-Repo Conformance, Zero-Leak Public Surface Audit & Benchmark Sanity Check -> PAUSE #8):**
  - Audit all 7 repositories to confirm: zero `lark.Lark` or `grammar_file` leaks in public signatures, zero `to_dict()`, `parse_to_ast`, `parse_to_asg`, `resolve_to_ast`, `asg_helpers`, or `Node.children` remnants outside `asg_serializer.py`, zero untyped location/column/footnote/diagnostic/view/test-result dicts (`ViewSpec`, `TestSuiteResult`, `TestFailureDetail`, `DocstringDeprecation`) or `Node | dict` tree unions, keyword-only `*` options across public entry points, and `AsciiDocError` parenting package exceptions across `asciidoctrine`, `asciidoctype`, `asciidocstring`, and `asciidoctest`.
  - Re-run the full 7-repo conformance sweep (LF audit, `coverage run -m pytest -n0` `>= 95%`, 244 `asciidoctrine` doctests + `golem doctest`, upstream Node.js TCK 13/13, strict `mypy` + `ruff`, `sphinx -W` in `sphinx-asciidoctrine`, `golem build --clean` + `golem check --strict`, and `bin/bench.py --tier quick` + `bench_golem.py` sanity check) and pause for Owner approval before merging or cutting releases.

#### Post-Phase-8 Proposal — Standardized Release Pipeline & Cascading Releases

- **Tag-Triggered Atomic Pipeline (`on: push: tags: ["v*"]`):**
  - Run `build` (`sdist` + `wheel`) -> `publish-pypi` (OIDC Trusted Publishing) -> `github-release` (`permissions: contents: write`) sequentially so a GitHub Release is never published if the wheel build or PyPI upload fails.
  - The `github-release` job automatically marks `a`/`b`/`rc` tags as prereleases, attaches the exact `.whl` and `.tar.gz` artifacts published to PyPI, and extracts that version's section from `CHANGELOG.adoc` / `CHANGELOG.md` as release notes.
- **Single Reusable Workflow:** Host the pipeline once in `webmaven/.github/.github/workflows/python-release.yml` (`on: workflow_call`) and keep each package's `.github/workflows/release.yml` as a ~10-line caller to prevent drift across all 7+ repositories.
- **Cascading Release Automation:** Once `publish-pypi` + `github-release` succeed, emit a `repository_dispatch` (`upstream-released`, authenticated via a fine-grained PAT or GitHub App token) to downstream repositories along the dependency chain (`asciidoctrine` -> `asciidocstring` / `asciidoctest` / `asciidoctype` -> `golem` / `sphinx-asciidoctrine`) to open dependency-bump PRs or trigger downstream CI automatically.

---

## Ecosystem Hook Architecture & Plugin Proposals

### A. Post-Remediation `GolemSpecs` Hook Inventory (`golem/src/golem/plugins/__init__.py`)

| Hook (`GolemSpecs`) | Plan Task / Status | Built-In Callers | Architectural Role |
| :--- | :--- | :--- | :--- |
| `on_pre_parse(raw_content)` | **Removed in Task 4.5** | None | **Deleted footgun:** ran before `Preprocessor` (`include::`, `ifdef::`, verbatim shielding) without `doc_path`/`config`, corrupting verbatim blocks and missing partials. |
| `on_build_start(config)` | **Fixed in Task 3.4** (`check()` call site added) | `apidoc` | Collect-all `GolemBuildAbortError` pre-flight validation before both `build` and `check`. |
| `golem_add_subcommands(cli)` | Retained | `doctest`, `apidoc` | Lazy Click subcommand attachment on `golem` root CLI. |
| `golem_template_dirs(config)` | **Added in Task 4.5; audited in Task 8.7** | `apidoc` | Supplies plugin Chameleon template directories (`plugin_search_paths`, bound to typed `Node` attributes and audited by `asciidoctype.audit_search_paths()`). |
| `golem_static_dirs(config)` | **Added in Task 4.5** | — | Supplies plugin CSS/JS asset directories into `sync_static_assets()` (overridable by workspace/user themes). |
| `golem_watch_dirs(config)` | **Added in Task 4.5** | `apidoc` | Supplies plugin-watched directories/files (`api_packages`, schema dirs) to `golem serve` live reload. |
| `golem_external_inputs(config)` | **Added in Task 4.5** | — | Registers non-`.adoc` external files (`.yaml`, `.json`, `.bib`) for first-build SHA-256 tracking in `StalenessTracker`. |
| `golem_mark_stale(changed_files, cache_metadata)` | **Enhanced in Task 4.5** (receives `golem_external_inputs` changes) | `index_glossary`, `apidoc` | Marks dependent `.adoc` or virtual pages stale when external data or aggregated pages change. |
| `golem_discover_virtual_pages(config, cache)` | **Added in Task 5.2** | — | Synthesizes in-memory `VirtualPage` targets (`Document` `Node` trees for API modules, tag archives, OpenAPI endpoints) without stub `.adoc` files on disk. |
| `golem_macro_handlers(config)` | **Added in Task 5.2** | — | Registers portable `asciidoctrine.MacroHandler` callables into Golem's `ASGResolver`. |
| `on_workspace_indexed(catalog, config)` | **Added in Task 5.2** | — | Inspects or seeds cross-document `Node` anchor targets in the shared `WorkspaceCatalog` prior to `ASGResolver.resolve()`. |
| `on_ast_created(ast, doc_path, config, strict)` | **Re-parameterized in Task 4.5; `parse_ast()` in Task 8.7** | — | Pre-resolution `Document` (`Node`) hook for inspecting `Comment`/`AttributeEntry` nodes or injecting `{attr}`/`xref:` nodes before `ASGResolver.resolve()` runs. |
| `on_asg_created(asg, doc_path, strict, cache=None)` | **Aligned in Task 8.7** (`cache` added to spec; pure `Node` pipeline) | `apidoc`, `index_glossary` | Primary semantic `Document` (`Node`) transformation hook; attached `ExtensionBlock`s and `Node` attributes flow directly into `AsciiDoctypeRenderer.render(node)` with zero `.to_dict()` loss. |
| `on_check_document(ast, asg, doc_path, config)` | **Added in Task 5.2; pure `Node` in Task 8.7** | — | Inspects typed unresolved `ast: Document` and resolved `asg: Document` to return structured `list[Diagnostic]` entries during both `golem build` and `golem check`. |
| `on_navigation_built(nav_tree, config)` | **Added in Task 5.2** | `nav_helpers` | Mutates/enriches cached site navigation tree once per build instead of per page. |
| `on_template_context(context, doc_path)` | Retained | `source_links`, `nav_helpers`, `index_glossary` | Per-page Chameleon layout context enrichment. |
| `on_post_render(html_content, doc_path, out_path, config)` | **Re-parameterized in Task 4.5** | — | Path-aware whole-HTML byte/string pass (minification, relative asset rewriting, SRI/CSP hashing). |
| `on_build_finish(config, result)` | Retained | `apidoc` (`objects.inv`) | Post-build incremental (`result.compiled_files`) or whole-site (`result.output_dir`) artifact generation. |

### B. Sibling Repository Extension Seams Delivered in Phases 4–8

- **`asciidoctrine` (`Tasks 4.1, 8.1–8.3`):** Engine-agnostic `parse()` / `parse_file() -> Document` (resolved, carrying `Document.diagnostics`), `parse_ast()` / `parse_ast_file() -> Document` (unresolved), `resolve(node, *, in_place=False)` / `ASGResolver.resolve(node, *, in_place=False) -> Node` + `MacroHandler` protocol, `Node.find_all()` / `find_first()` / `pretty()`, `ExtensionBlock(kind=...)`, `InlineImage`, typed `SourceSpan`, `ColumnSpec`, `FootnoteEntry`, & `AsciiDocDiagnostic`, root `AsciiDocError` hierarchy (`AsciiDocSyntaxError`, `AsciiDocConfinementError`, `PreprocessorError`, `CircularIncludeError`), `Loader.confined: bool = True` (`FsLoader` / `MemoryLoader`), and symmetric edge serializers `serialize_to_asciidoc(node)` + `serialize_to_asg(node, *, strict_tck=False)`.
- **`asciidoctype` (`Tasks 4.4, 8.5, 8.5B`):** Pure-`Node` `AsciiDoctypeRenderer(*, ...)` / `render(node: Node, *, ...)` + one-shot `render_source(source: str, *, ...)`, typed `ViewSpec` + `ViewProvider = Callable[[Node, dict[str, Any] | None], Sequence[ViewSpec] | None]`, `AsciiDoctypeError(AsciiDocError)` hierarchy, unified `clear_caches()`, `plugin_search_paths` layering, `@trusted_markup` template security contract, and `audit_search_paths()` / `audit_template()` / `lint_template_source()` ZPT static security/syntax linters.
- **`asciidoctest` (`Tasks 4.3, 8.6, 8.6C`):** `parse_ast()`-backed slotted `ExecutableBlock`, typed `TestSuiteResult` (`.ok`) & `TestFailureDetail` dataclasses, `ExecutionMode = Literal["explicit", "eager"]`, `AsciiDocTestFailure(AsciiDocError, AssertionError)`, `LanguageRunner` registry (`language_runners` / `register_language_runner()`), `context_factory` execution-namespace fixture manager, and orthogonal top-level `extract_blocks()` / `extract_blocks_file()` / `run_blocks()` / `run_adoc()` / `run_docstrings()`.
- **`asciidocstring` (`Tasks 8.6, 8.6B`):** Keyword-only `parse(docstring, *, strict=True, style="asciidoc")` + `parse_object(obj, *, ...)` with plain-prose fast-path, slotted `Node`-backed semantic models with unified `DocstringDeprecation` (`doc.deprecated`), structured `doc.diagnostics: list[AsciiDocDiagnostic]`, `AsciiDocStringParseError(AsciiDocError, ValueError)`, and unified `AsciiDocStringWarning` (`AsciiDocSyntaxWarning`) hierarchy.
- **`sphinx-asciidoctrine` (`Tasks 5.1, 8.7`):** `asciidoc-ast-parsed` (`parse_ast` `Document`) and `asciidoc-asg-resolved` (`ASGResolver.resolve` `Document`) Sphinx events plus `asciidoc_macro_handlers` `conf.py` integration — sharing the exact same typed `Node` / `ExtensionBlock` / `FootnoteEntry` / `AsciiDocDiagnostic` object model as Golem and `asciidoctype`.

### C. Concrete Plugin & Extension Proposals Across All Hooks & Revised Phase 8 APIs

1. **`golem-search` — Incremental Client-Side Search Indexer (Pagefind / MiniSearch):**
   - *Hooks & APIs used:* `on_asg_created(asg, doc_path, strict, cache)` (extracts clean section text directly via `asg.document_title` and `section.plain_text` on the resolved `Document`, caching per-page records in `cache` without re-parsing HTML), `golem_static_dirs` (ships overridable search modal `.js`/`.css`), `on_template_context` (enables header search trigger), `on_build_finish` (incrementally updates index shards in `result.output_dir / "_search"` from `result.compiled_files`), `golem_add_subcommands` (`golem search-query` CLI smoke tester).
2. **`asciidoctrine-diagrams` (`golem` + `sphinx-asciidoctrine` Portable Diagram Compiler — Mermaid / D2 / Graphviz / Pikchr):**
   - *Hooks & APIs used:* `asciidoctrine.MacroHandler` / `golem_macro_handlers` + `sphinx-asciidoctrine` `asciidoc_macro_handlers` (portable `diagram::file.d2[]` macro reading external diagram sources through `FsLoader(confined=True)` and returning `ExtensionBlock(kind="diagram")`), `on_build_start` (verifies diagram CLI/WASM binaries via `GolemBuildAbortError`), `on_asg_created(asg, doc_path, strict, cache)` (converts `[mermaid]`/`[d2]` `Listing` nodes via `listing.language`, `listing.stripped_code`, and `listing.code_line` to `ExtensionBlock(kind="diagram")` with SHA-256 SVG caching in `cache`), `golem_template_dirs` + `golem_static_dirs` (`diagram.html` accessing typed `node.attributes`, `node.id`, `node.role`, and `node.title.inlines` directly with `@trusted_markup` SVG injection verified by `audit_search_paths()`).
3. **`golem-openapi` — Zero-Stub OpenAPI / JSON-Schema Reference Generator:**
   - *Hooks & APIs used:* `on_build_start` (validates OpenAPI/JSON-Schema specs up front), `golem_external_inputs` + `golem_watch_dirs` + `golem_mark_stale` (tracks `.yaml`/`.json` spec edits on first build and live-reloads during `golem serve`), `golem_discover_virtual_pages(config, cache)` (synthesizes `/api/<tag>.html` `VirtualPage`s backed by typed `Document` + `ExtensionBlock(kind="openapi-operation")` `Node` trees directly in memory with zero stub `.adoc` files or intermediate dict serialization), `on_navigation_built` (attaches generated API group hierarchy into site nav once per build), `golem_template_dirs` (`openapi-operation.html` bound to `Node` properties and checked by `audit_search_paths()`).
4. **`golem-taxonomy` — Tag, Series & Category Archive Synthesis Plugin:**
   - *Hooks & APIs used:* `golem_discover_virtual_pages(config, cache)` (scans `:tags:` / `:series:` via `parse_header()` and builds `/tags/<tag>.html` and `/series/<slug>.html` `VirtualPage` `Document`s composed of typed `Section`, `List`, and `Ref` `Node`s resolved via `ASGResolver.resolve(..., in_place=True)`), `golem_mark_stale` (rebuilds affected tag pages when tagged posts change), `on_navigation_built` (injects tag cloud / badge counts into sidebar nav once per build).
5. **`golem-xref-linkcheck` — Workspace Symbol Auto-Linker & Broken-Link/Fragment Auditor:**
   - *Hooks & APIs used:* `on_workspace_indexed(catalog, config)` (seeds glossary terms and Python API symbol `Node` anchors into `WorkspaceCatalog.by_fqid` so shorthand `<<MyClass>>` xrefs bind `Ref.target_node_instance` site-wide), `Document.diagnostics` (consumes typed `AsciiDocDiagnostic` entries with `SourceSpan` coordinates), `on_check_document(ast, asg, doc_path, config)` (walks `asg.walk()` over typed `Ref`/`Image`/`InlineImage` `Node`s during `golem check --strict`), `on_build_finish` (verifies rendered HTML `#fragment` anchors and static asset paths across `result.output_dir`), `golem_add_subcommands` (`golem linkcheck --external`).
6. **`golem-prose-lint` — Authoring Style, Terminology & Comment-Directive Linter:**
   - *Hooks & APIs used:* `on_ast_created(ast, doc_path, config, strict)` (inspects `// lint-disable` / `// vale-off` `Comment` nodes and raw `AttributeEntry` nodes on the unresolved `parse_ast()` `Document` before `ASGResolver.resolve()` strips them), `on_check_document(ast, asg, doc_path, config)` (walks `asg.walk()` using `node.plain_text` and typed `SourceSpan` `node.location` coordinates to return structured `list[Diagnostic]`), `golem_add_subcommands` (`golem lint`).
7. **`golem-citations` — Portable BibTeX / CSL-JSON Bibliography Plugin:**
   - *Hooks & APIs used:* `asciidoctrine.MacroHandler` (`cite:[knuth1984]` emitting typed `Ref` `Node`s identically in Golem and `sphinx-asciidoctrine`), `golem_external_inputs` + `golem_watch_dirs` + `golem_mark_stale` (watches `references.bib` / `csl.json`), `on_workspace_indexed` (registers bibliography `Node` anchors in `WorkspaceCatalog`), `on_asg_created` (appends a formatted `[bibliography]` `Section` + `List` of `Node`s onto `asg.blocks`).
8. **`golem-llms-feeds` — `llms.txt`, `llms-full.txt`, `sitemap.xml` & Atom/RSS Generator:**
   - *Hooks & APIs used:* `on_asg_created(asg, doc_path, strict, cache)` (caches normalized AsciiDoc/plain-text excerpts directly from the resolved `Document` via `asg.document_title`, `asg.plain_text`, and `serialize_to_asciidoc(asg)`), `on_navigation_built` (orders `llms.txt` sections to match canonical site navigation order), `on_build_finish` (writes `llms.txt`, `llms-full.txt`, `sitemap.xml`, and `atom.xml` to `result.output_dir`).
9. **`golem-git-seo` — Git Provenance, Reading Time, OpenGraph & JSON-LD Structured Data:**
   - *Hooks & APIs used:* `on_asg_created` / `on_template_context` (computes word-count reading time from `asg.plain_text` and `asg.document_title`, injecting per-`doc_path` git `last_updated`, contributor list, canonical URL, OpenGraph meta tags, and `TechArticle` JSON-LD), `on_build_finish` (generates deterministic per-page OpenGraph preview SVG/PNG cards).
10. **`golem-integrity-minify` — Depth-Aware Asset Fingerprinter, SRI Stamper & HTML Minifier:**
    - *Hooks & APIs used:* `on_post_render(html_content, doc_path, out_path, config)` (uses `out_path` relative depth to rewrite fingerprinted static asset URLs, computes `integrity="sha384-..."` SRI attributes on `<script>`/`<link>` tags, and minifies production HTML).
11. **`asciidoctest-polyglot` — Shell/Console, JSON-Schema & SQL Verifiers + Fixture Seeding:**
    - *Hooks & APIs used:* `asciidoctest` `parse_ast()`-backed `ExecutableBlock` (`Listing.language`, `Listing.stripped_code`, `Listing.code_line`, `Node.markers`), `language_runners` / `register_language_runner()` (executes `[source,console,test]` `$ cmd` transcripts, validates `[source,json,test]` payloads against schemas, and runs `[source,sql,test]` against in-memory SQLite), and `context_factory` (provisions temporary working directories, `MemoryLoader(confined=True)` fixtures, mock clocks, or seeded DB connections).
12. **`asciidoctype-playground` — Headless Interactive Pyodide & AST/ASG/MathML Inspector Views:**
    - *Hooks & APIs used:* `asciidoctype` pure-`Node` `ViewProvider` (`Callable[[Node, dict[str, Any] | None], ...]`, `views="code,live-pyodide,asg-json,mathml"`): inspects `Listing.stripped_code` / `Listing.language` directly on the `Node`, parses AsciiDoc snippets hermetically via `asciidoctrine.parse(code, loader=MemoryLoader({}, confined=True))`, renders live previews via `AsciiDoctypeRenderer.render(doc)`, and serializes the `"asg-json"` inspector tab via `serialize_to_asg(doc, include_locations=False)` — working identically in standalone `asciidoctype` apps, Jupyter notebooks, and Golem sites.
13. **`sphinx-asciidoc-transforms` — Cross-Ecosystem Sphinx AST/ASG Extension Pack:**
    - *Hooks & APIs used:* `sphinx-asciidoctrine`'s `asciidoc-ast-parsed` (`parse_ast()` `Document`) and `asciidoc-asg-resolved` (`ASGResolver.resolve()` `Document`) events + `asciidoc_macro_handlers`. Because `sphinx-asciidoctrine`, `golem`, and `asciidoctype` now share a 100% unified `Node` / `ExtensionBlock` / `FootnoteEntry` / `AsciiDocDiagnostic` model with zero `dict` forks, any `NodeTransformer` enricher, linter, or `MacroHandler` runs unmodified across both Sphinx and Golem.
14. **`golem-polyglot-inventory` (`webmaven/golem#51`) — Cross-Ecosystem Symbol/Prose Inventory & `objects.json` Exporter:**
    - *Hooks & APIs used:* Extends `apidoc`'s `on_build_finish` `objects.inv` exporter with `std:doc` (`Document.document_title`) and `std:label` entries harvested from `WorkspaceCatalog` (`on_workspace_indexed`), emits an uncompressed `objects.json` companion alongside zlib `objects.inv` for non-Python tools/IDEs/AI agents, and registers pluggable inventory adapters (OpenAPI `http:*`, TypeDoc `ts:*`, `rustdoc` `rs:*`, Javadoc `java:*`) for polyglot cross-reference resolution.
15. **`golem-dep-graphs` — Auto-Generated Intra-Package Call DAG & Inter-Package Dependency DAG Diagrams:**
    - *Hooks & APIs used:* `golem_external_inputs` + `golem_watch_dirs` + `golem_mark_stale` (tracks `.py` sources and `pyproject.toml` dependency manifests), `golem_discover_virtual_pages(config, cache)` / `on_asg_created(asg, doc_path, strict, cache)` (extracts intra-package module/function call graphs via Griffe/AST and inter-package dependency DAGs across workspace/ecosystem `pyproject.toml` files, emitting clickable Mermaid/D2/SVG `ExtensionBlock(kind="diagram")` nodes with nodes linked to local API pages or intersphinx `objects.inv` URLs, cached by source hash in `cache`), and `golem_template_dirs` + `golem_static_dirs` (`diagram.html` audited via `asciidoctype.audit_search_paths()`).

---

## Out of Scope (Next Wave After This Branch)

- Deferred `ASTCache` / `MemoryASTCache` (with preset factories `.for_snippets()`, `.for_batch_build()`, `.for_watch_mode()` and non-abstract `FileProvider.fingerprint`) and `LodumASTCache(ASTCache)` persistent sharded on-disk cache subclass (Issue #140 Option A & B), plus `preprocessor.py` P2 refactor.
- ASG 1.0 schema conformance follow-up PR (`#146` block `id` + `metadata`, `#147` `Verse` as `leafBlock`, `#148` `attribution`/`citetitle`/`style` in `metadata.attributes` — under Design 1, these JSON-schema changes are now completely isolated inside `src/asciidoctrine/asg_serializer.py` with zero impact on `nodes.py`, `asciidoctype`, or `golem`).
- Coordinated alpha/beta releases across all 7 packages, Golem UI refresh, deferred AsciiDoc features + TCK expansion, coordinated branding, migrating `asciidoctrine`/`asciidocstring`/`asciidoctest`/`asciidoctype` docs to Golem (`sphinx-asciidoctrine` remaining self-hosted on Sphinx), and onboarding additional projects to Golem.

---

## Post-Gate-IX Profiling Notes: Further Optimization & Lark Upstreaming Proposals

Post-Phase-6B `cProfile` analysis (`golem d41b22e` + `asciidoctrine 4a6c119`, cold 69-page build `37.4s` unprofiled / `100.6s` profiled, down from `903.0s` / `693.9 MiB` on `0.2.0a8` — **24.15x faster, 4.57x less RAM**) shows that `golem` (`0.9%`), `griffe` (`0.5%`, down from `24.3s`), and `asciidoctype`/Chameleon + Pygments (`4.8%`) are now negligible. **~76% of a Golem cold build and ~94% of standalone `asciidoctrine`** is pure Earley parsing (`fast_parse`: `70.5s` / `2,237` `lark.parse` calls in Golem; `26.8s` / `735` calls across 5 standalone docs).

### A. Next-Wave `asciidoctrine` & Ecosystem Optimization Proposals

1. **Pass-2 Inline Fast-Path / Linear-Time Inline Scanner (~63% of standalone `asciidoctrine` time; 1,915 of 2,237 Golem parses):**
   - Any line containing a single non-plain trigger character (`:`, `'`, `"`, `/`, `...`, or simple `` `code` `` / `*bold*`) currently bypasses the plain-text fast-path and invokes the full Earley inline parser (~20–30ms per formatted line).
   - Expand the plain-text guard (skip Earley when punctuation like `:`, `'`, `"`, `/` cannot form a macro/URI/quote) and/or replace or front-end Pass-2 inline parsing with a linear-time AsciiDoc inline scanner (falling back to Earley only on complex/ambiguous constructs).
2. **Lazy / Ambiguity-Gated `_fast_compute_priorities` (~17% of `fast_parse`):**
   - `_fast_compute_priorities` (`11.7s` cumtime / `6.6s` self in Golem; `4.37s` / `2.44s` in standalone) currently walks the entire SPPF bottom-up on every parse even when zero `SymbolNode`s are ambiguous (`len(_children) <= 1`).
   - Track whether any ambiguous `SymbolNode` exists and compute priorities lazily only on subtrees rooted at ambiguous nodes (~10–15% parse-time reduction for a small, surgical change).
3. **`OrderedSet` & `SymbolNode` Allocation Overhead + `xearley.scan` (~20% of `fast_parse`):**
   - `lark.utils.OrderedSet` (`__init__` 2.72M calls / `7.11s`, `add` 3.06M / `3.03s`, `__iter__` 2.38M / `2.00s` -> `~12.1s` total) and `SymbolNode.__init__` (`735K` calls / `7.29s`) allocate two `OrderedSet`s per SPPF node (`_children` and unused `paths`).
   - `xearley.py:scan` (`416K` calls / `14.7s` cumtime) still runs unoptimized inside Lark.
4. **Remaining Quadratic Block Grammar Rules (`blocks.lark`):**
   - Eliminate remaining super-linear scaling on `long_ulist` (`1.91`), `long_dlist` (`2.25`), `large_table` (`1.58`), and `single_paragraph`.
5. **Single-Line Summary Fast-Path in `asciidocstring` (`27.7s` / 28% of Golem cold build across 220 docstrings):**
   - Short-circuit plain single-line summary docstrings (no blank lines, block markers, or inline triggers) directly to `Document` without invoking Lark.

### B. Upstream Lark PR Roadmap (Reducing Long-Term `earley_optimizer.py` Maintenance)

Verified directly in `lark 1.3.1`: Joop Leo transitive-item creation (`# def create_leo_transitives` / `# create_leo_transitives(...)` in `lark/parsers/earley.py`) is **commented out upstream**, leaving `transitives` permanently empty and `SymbolNode.paths` 100% dead overhead on every SPPF node. Four self-contained, general-purpose PRs cover ~80–85% of `earley_optimizer.py` plus the newly profiled bottlenecks while preserving `ordered_sets=True` determinism:

- **Tier 1 (High Acceptance Odds — Pure Python, Grammar-Agnostic, Zero Private-Stdlib Coupling):**
  1. **PR 1 — `OrderedSet` & Lazy `SymbolNode.paths` (~25–40 lines):** Add `__slots__ = ('d',)` and empty-init fast-path (`{}` instead of `dict.fromkeys(())`) to `lark.utils.OrderedSet`; lazily initialize `SymbolNode.paths = None` (allocate only in `add_path()`); consider plain Python 3.7+ insertion-ordered `dict` backing inside `StableSymbolNode._children`.
  2. **PR 2 — Ambiguity-Gated `ForestSumVisitor` (~15–20 lines):** Skip priority traversal entirely on unambiguous SPPFs and score only subtrees under ambiguous `SymbolNode`s.
  3. **PR 3 — Direct Iterative Built-In `ForestSumVisitor` & `ForestToParseTree` (~150 lines):** Replace dynamic `getattr` / `visit_*_in` / `visit_*_out` dispatch in Lark's default SPPF visitors with direct iterative post-order passes while preserving `ForestVisitor` as the public extensible base class (delivered ~2.3x parse speedup in Task 6.2).
  4. **PR 4 — Originator Indexing (`waiting[expect]`), Per-Column Prediction Memoization & Precomputed Earley States (~200 lines):** Textbook Earley chart optimizations in `earley.py` / `xearley.py`, preserving the `transitives` parameter with a zero-cost `if transitives[it_start]:` guard.
- **Tier 2 (Needs RFC / Maintainer Buy-In):**
  5. **Static `FIRST1` Character Lookahead (`regex_first_chars`):** Conservative opt-in/guarded pruning; requires maintainer sign-off on CPython `re._parser` coupling and fallback behavior for `regex=True`, `bytes`, and custom lexers.
  6. **`xearley.py:scan` Hot-Loop Optimization:** Keep targeted around `OrderedSet` elimination unless paired with comprehensive `UnexpectedCharacters` / `complete_lex` regression coverage.
- **Keep in `asciidoctrine` (Domain-Specific):** Pass-2 inline fast-path/scanner, `table_cell` Pass-2 routing, AsciiDoc `blocks.lark` quadratic rule cleanup, `asciidocstring` summary fast-path, and `sid << 30 | start` bit-packing.
