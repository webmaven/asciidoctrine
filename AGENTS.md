# Agent Development & Testing Guide

Technical overview of the local development environment, project structure, and testing protocols for `asciidoctrine`.

## Project Architecture

`asciidoctrine` is a multi-pass AsciiDoc parser built on **Lark** (Earley algorithm):

* **Grammar**: `src/asciidoctrine/grammars/*.lark` (modular EBNF) & `src/asciidoctrine/grammar.py` (two-pass loader & URI builder)
* **AST Nodes**: `src/asciidoctrine/nodes.py` (Converged with ASG schema)
* **Transformer**: `src/asciidoctrine/lark_parser.py` & `src/asciidoctrine/transformers/` (CST to AST)
* **Semantic Resolver**: `src/asciidoctrine/resolver.py` (`SemanticResolver` & `resolve()`)
* **ASG Serialization**: `src/asciidoctrine/asg_serializer.py` (`serialize_to_asg`; Docutils/Sphinx backend lives in `sphinx-asciidoctrine`)

## Local Setup

* **POSIX**: `venv/bin/python3`, `venv/bin/pip`, `venv/bin/pytest` (`pip install -e ".[test]" --group docs`)
* **Windows**: use the cross-platform wrapper instead of translating POSIX paths by hand:
  ```powershell
  .\bin\dev.ps1 setup    # create venv + install .[test]
  .\bin\dev.ps1 verify   # LF check + core tests + ruff + mypy
  .\bin\dev.ps1 all      # verify + doctest corpus
  ```
* **Line endings (correctness constraint)**: `.gitattributes` pins all text files to Unix LF (`eol=lf`). Because the parser detects and round-trips original line endings, CRLF working trees change parse results. Verify with `git ls-files --eol` (zero `w/crlf`).
* **Pyodide `314.0.2`**: Valid, existing release used in `.github/workflows/ci.yml` — do not report or refactor it as non-existent.
* **TCK**: Requires Node.js >= 20 (`cd vendor/asciidoc-tck && npm ci`; `./run-tck.sh` handles `npm ci` automatically).

## Testing Protocols & Workflow Tiers

* **Tier 1 (Rapid Dev Loop)**: Target the affected test file/function with minimal output:
  ```bash
  venv/bin/pytest tests/test_inlines_parsing.py -k "test_name" -q --tb=short
  ```
* **Tier 2 (Pre-Commit)**: Core unit + local TCK + linters (`.\bin\dev.ps1 verify` on Windows):
  ```bash
  venv/bin/pytest -k "not functional" -q --tb=short
  venv/bin/ruff format --check . && venv/bin/ruff check . && venv/bin/mypy src/asciidoctrine
  ```
* **Tier 3 (Pre-Release)**: Full doctest corpus (`RUN_DOCTESTS=1`), upstream Node.js TCK (`./run-tck.sh`, `./run-tck-coverage.sh`), Golem docs (`golem build --clean && golem check --strict`), and version alignment (`pyproject.toml`, `src/asciidoctrine/__init__.py`, `CHANGELOG.adoc`).

## New Feature Checklist (Red/Green TDD)

1. Add failing unit test (`tests/test_blocks_parsing.py` or `tests/test_inlines_parsing.py`) and TCK-style test (`tests/tck_harness/`).
2. Add grammar rule in `src/asciidoctrine/grammars/*.lark` (`blocks.lark`, `inlines.lark`, `shared.lark`, or `pass1_bindings.lark`).
3. Add/update AST node in `src/asciidoctrine/nodes.py` matching the ASG schema.
4. Implement transformer in `BlockTransformer` or `InlineTransformer`.
5. Handle attribute/reference resolution in `src/asciidoctrine/resolver.py` if applicable.
6. Update `src/asciidoctrine/asg_serializer.py` and `src/asciidoctrine/serializer.py` if needed (Docutils/Sphinx `visit_<name>` lives in `sphinx-asciidoctrine`).
7. Confirm green tests, then refactor cleanly.

## Key File Paths & Submodules

| Path | Description |
| :--- | :--- |
| `src/asciidoctrine/` | Core package source code |
| `src/asciidoctrine/grammars/*.lark` & `grammar.py` | Modular EBNF syntax rules & two-pass assembly |
| `src/asciidoctrine/nodes.py` | AST definitions (ASG schema naming) |
| `src/asciidoctrine/transformers/` | CST-to-AST transformation logic |
| `tests/` & `tests/tck_harness/` | Pytest suite & local TCK additions |
| `bin/dev.ps1` & `bin/tck-adapter.py` | Windows dev runner & TCK CLI bridge |
| `vendor/asciidoc-tck/` | Official TCK (Submodule) |
| `vendor/asciidoc-lang/` | Official AsciiDoc Spec & ASG schema (Submodule) |
| `vendor/asciidoctor-doctest/` | Real-world AsciiDoc corpus (Submodule) |
| `vendor/asciidoc-parsing-lab/` | Pre-draft Peggy spec grammar lab (Submodule) |

*(Missing submodules? Run `git submodule update --init --recursive`.)*

## Troubleshooting & Standing Instructions

* **Earley Ambiguity**: Use `?rule` to compress simple wrappers; avoid container-level list priorities (assign to item rules instead).
* **Location Tracking**: Inclusive locations (`end_column - 1`); use `_set_location_from_children()`.
* **Grammar & Parser Learnings**: Read [docs/grammar-learnings.md](docs/grammar-learnings.md) on demand whenever editing `src/asciidoctrine/grammars/*.lark`, transformers, or preprocessor rules.
* **Standing Instruction (Grammar Learnings)**: When you solve a grammar problem, do not leave `grammars/*.lark` as the only record — append an explanation as prose to `docs/grammar-learnings.md`, including what you tried that *didn't* work and why.
* **Standing Instruction (Subagent Models)**: For coding and coding-adjacent tasks, use judgement to delegate appropriate work to a lower-power model in a subagent.
* **Repo Context Graph (`trail`)**: Prefer `trail skeleton <file>`, `trail grep "<literal>"`, and `trail ask "<query>" --source` over whole-file reads; refresh with `trail build` after large edits.
