"""
Lark Earley parser orchestration, parser cache management, and public parse entry points.
"""

from __future__ import annotations

import os
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import platformdirs
from lark import Lark
from lark.exceptions import UnexpectedInput, VisitError

from . import auditor, errors, grammar, list_continuations
from .earley_optimizer import optimize_earley_parser
from .loader import FileProvider
from .nodes import Document, Node, Text
from .preprocessor import Preprocessor
from .transformers import document_transformer

if TYPE_CHECKING:
    from .resolver import MacroHandler
    from .workspace import WorkspaceCatalog

__all__ = [
    "clear_parser_cache",
    "get_document_parser",
    "get_inline_parser",
    "parse_inlines",
    "parse_to_asg",
    "parse_to_ast",
]

_PARSER_LOCK = threading.RLock()
_DOCUMENT_PARSERS: dict[tuple[str, float, tuple[str, ...], tuple[str, ...]], Lark] = {}
_INLINE_PARSERS: dict[tuple[str, float, tuple[str, ...], tuple[str, ...]], Lark] = {}


def _get_cache_dir() -> Path:
    """
    Resolve the cache directory for asciidoctrine grammar and artifacts.

    Attempts to use `platformdirs.user_cache_dir("asciidoctrine")`. If that directory
    cannot be created or is not writable, falls back to `tempfile.gettempdir()`.

    *Returns:*

    `Path` instance representing a writable cache directory.
    """
    try:
        cache_dir = Path(platformdirs.user_cache_dir("asciidoctrine"))
        cache_dir.mkdir(parents=True, exist_ok=True)
        probe = cache_dir / ".asciidoctrine_cache_probe"
        try:
            probe.touch()
            probe.unlink()
        except OSError:
            return Path(tempfile.gettempdir())
        return cache_dir
    except (OSError, ValueError):
        return Path(tempfile.gettempdir())


def clear_parser_cache() -> None:
    """Clear all cached compiled Lark parser instances."""
    with _PARSER_LOCK:
        _DOCUMENT_PARSERS.clear()
        _INLINE_PARSERS.clear()


def get_document_parser(
    grammar_file: str = grammar.DEFAULT_GRAMMAR,
    extra_authority_schemes: tuple[str, ...] | None = None,
    extra_opaque_schemes: tuple[str, ...] | None = None,
) -> Lark:
    """
    Return a cached compiled Lark Earley parser for document parsing.

    Recompiles only when grammar path, file modification timestamp, or custom URI schemes change.

    *Parameters:*

    `grammar_file`:: Path to the Lark EBNF grammar file.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.

    *Returns:*

    A compiled and optimized `Lark` Earley parser instance.
    """
    authority_schemes = tuple(extra_authority_schemes or ())
    opaque_schemes = tuple(extra_opaque_schemes or ())
    mtime = grammar.get_grammar_mtime(grammar_file)
    cache_key = (grammar_file, mtime, authority_schemes, opaque_schemes)

    with _PARSER_LOCK:
        if cache_key in _DOCUMENT_PARSERS:
            return _DOCUMENT_PARSERS[cache_key]

        if authority_schemes or opaque_schemes:
            grammar.build_uri_terminal(list(authority_schemes), list(opaque_schemes))

        block_grammar = grammar.load_block_grammar(grammar_file)
        parser = Lark(
            block_grammar,
            start="document",
            parser="earley",
            ambiguity="resolve",
            propagate_positions=True,
        )
        optimize_earley_parser(parser)
        _DOCUMENT_PARSERS[cache_key] = parser
        return parser


def get_inline_parser(
    grammar_file: str = grammar.DEFAULT_GRAMMAR,
    extra_authority_schemes: tuple[str, ...] | None = None,
    extra_opaque_schemes: tuple[str, ...] | None = None,
) -> Lark:
    """
    Return a cached compiled Lark Earley parser for inline formatting parsing.

    Recompiles only when grammar path, file modification timestamp, or custom URI schemes change.

    *Parameters:*

    `grammar_file`:: Path to the Lark EBNF grammar file.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.

    *Returns:*

    A compiled and optimized `Lark` Earley parser instance.
    """
    authority_schemes = tuple(extra_authority_schemes or ())
    opaque_schemes = tuple(extra_opaque_schemes or ())
    mtime = grammar.get_grammar_mtime(grammar_file)
    cache_key = (grammar_file, mtime, authority_schemes, opaque_schemes)

    with _PARSER_LOCK:
        if cache_key in _INLINE_PARSERS:
            return _INLINE_PARSERS[cache_key]

        inline_grammar = grammar.load_inline_grammar(
            grammar_file,
            extra_authority_schemes=list(authority_schemes)
            if authority_schemes
            else None,
            extra_opaque_schemes=list(opaque_schemes) if opaque_schemes else None,
        )
        parser = Lark(
            inline_grammar,
            start="text_content",
            parser="earley",
            ambiguity="resolve",
            propagate_positions=True,
        )
        optimize_earley_parser(parser)
        _INLINE_PARSERS[cache_key] = parser
        return parser


def _parse_to_ast_impl(
    source: str,
    grammar_file: str = grammar.DEFAULT_GRAMMAR,
    base_dir: str | None = None,
    safe_mode: int | bool = 0,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: list[str] | None = None,
    extra_opaque_schemes: list[str] | None = None,
    loader: FileProvider | None = None,
) -> Document:
    first_lf = source.find("\n")
    if first_lf != -1 and first_lf > 0 and source[first_lf - 1] == "\r":
        line_ending = "\r\n"
    else:
        line_ending = "\n"

    had_trailing_newline = (
        source.endswith("\n") or source.endswith("\r") if source else True
    )

    source = source.replace("\r\n", "\n").replace("\r", "\n")
    if source and not source.endswith("\n"):
        source += "\n"

    safe_mode_int = int(safe_mode)
    preprocessor = Preprocessor(
        base_dir,
        safe_mode=safe_mode_int,
        preprocess_directives=preprocess_directives,
        strict=strict,
        loader=loader,
    )
    processed_source = preprocessor.process(source)

    if strict:
        if getattr(preprocessor, "root_in_verbatim", None) is not None:
            raise errors.AsciiDocSyntaxError(
                f"Syntax error: Unclosed verbatim block '{preprocessor.root_in_verbatim}'."
            )
        if getattr(preprocessor, "root_delimiter_stack", None):
            raise errors.AsciiDocSyntaxError(
                f"Syntax error: Unclosed block delimiter '{preprocessor.root_delimiter_stack[-1]}'."
            )

    parser = get_document_parser(
        grammar_file=grammar_file,
        extra_authority_schemes=tuple(extra_authority_schemes or ()),
        extra_opaque_schemes=tuple(extra_opaque_schemes or ()),
    )
    try:
        tree = parser.parse(processed_source)
    except UnexpectedInput as e:
        context = e.get_context(processed_source)
        origin_file, origin_line = preprocessor.line_map.get(e.line, (None, e.line))
        expected_str = errors._format_expected_terminals(e)
        context_display = f"{context}\n{expected_str}" if expected_str else context
        message = (
            f"Syntax error at line {origin_line}, column {e.column}.\n{context_display}"
        )
        if origin_file and origin_file != "<root>":
            message = f"Syntax error in {os.path.basename(origin_file)} at line {origin_line}, column {e.column}.\n{context_display}"
        errors._check_unclosed_inline_footnote(
            processed_source, preprocessor.line_map, e
        )
        raise errors.AsciiDocSyntaxError(
            message,
            line=origin_line,
            column=e.column,
            context=context_display,
            filepath=origin_file,
        ) from e
    try:
        ast_root = document_transformer.AsciiDocTransformer(
            strict=strict,
            grammar_file=grammar_file,
            extra_authority_schemes=tuple(extra_authority_schemes or ()),
            extra_opaque_schemes=tuple(extra_opaque_schemes or ()),
            inline_parser_factory=get_inline_parser,
            synthetic_end_columns=preprocessor.synthetic_end_columns,
        ).transform(tree)
    except VisitError as e:
        if isinstance(e.orig_exc, errors.AsciiDocSyntaxError):
            errors._check_unclosed_inline_footnote(
                processed_source, preprocessor.line_map, e.orig_exc
            )
            raise e.orig_exc from e
        raise
    if not isinstance(ast_root, Document):
        raise TypeError("Parsing did not return a Document node.")
    ast_root.blocks = list_continuations.resolve_list_continuations(ast_root.blocks)
    ast_root.had_trailing_newline = had_trailing_newline
    ast_root.line_ending = line_ending
    ast_root.is_preprocessed = preprocessor.is_preprocessed
    ast_root.included_files = sorted(list(preprocessor.included_files_set))
    ast_root.base_dir = base_dir
    ast_root.safe_mode = safe_mode_int
    ast_root.loader = loader

    source_lines = processed_source.splitlines()
    if strict:
        auditor.ASTSyntaxAuditor(source_lines, line_map=preprocessor.line_map).visit(
            ast_root
        )
    else:
        auditor.PermissiveSyntaxWarningAuditor(
            source_lines, line_map=preprocessor.line_map
        ).visit(ast_root)

    return ast_root


def parse_to_ast(
    source: str,
    grammar_file: str = grammar.DEFAULT_GRAMMAR,
    base_dir: str | None = None,
    safe_mode: int | bool = 0,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: list[str] | None = None,
    extra_opaque_schemes: list[str] | None = None,
    loader: FileProvider | None = None,
) -> Document:
    """
    Parse raw AsciiDoc source text into a structured, spec-aligned AST `Document`.

    *Parameters:*

    `source`::
      The complete raw AsciiDoc input string to parse.
    `grammar_file`::
      File path to the Lark EBNF grammar authority. Defaults to package internal `grammar.lark`.
    `base_dir`::
      Base directory for resolving relative `include::` paths. Defaults to current working directory.
    `safe_mode`::
      Security confinement mode (`0` / `False` = unsafe, `1` / `True` = safe, `2` = server).
    `preprocess_directives`::
      If True, expands AsciiDoc preprocessing directives (`include::`, `ifdef`, `ifndef`, `ifeval`).
    `strict`::
      If True, raises `AsciiDocSyntaxError` upon syntax or structural anomalies; if False, degrades gracefully.
    `extra_authority_schemes`::
      Additional URI scheme prefixes with authority syntax (e.g. `["custom"]`).
    `extra_opaque_schemes`::
      Additional URI scheme prefixes with opaque syntax (e.g. `["urn"]`).
    `loader`::
      Optional `FileProvider` instance (`FsLoader` or `MemoryLoader`) for resolving and loading included resources.

    *Returns:*

    A root `Document` AST node instance.

    *Example:*

    [source,python]
    ----
    from asciidoctrine import parse_to_ast

    doc = parse_to_ast("= Hello\\n\\nThis is a *bold* paragraph.")
    assert len(doc.blocks) == 1
    ----
    """
    return _parse_to_ast_impl(
        source=source,
        grammar_file=grammar_file,
        base_dir=base_dir,
        safe_mode=safe_mode,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
    )


def parse_to_asg(
    source: str,
    grammar_file: str = grammar.DEFAULT_GRAMMAR,
    base_dir: str | None = None,
    safe_mode: int | bool = 0,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: list[str] | None = None,
    extra_opaque_schemes: list[str] | None = None,
    loader: FileProvider | None = None,
    catalog: WorkspaceCatalog | None = None,
    current_file_id: str = "root",
    macro_handlers: Mapping[str, MacroHandler] | None = None,
    include_locations: bool = True,
) -> dict[str, Any]:
    """
    Parse raw AsciiDoc source text directly into a resolved ASG dictionary.

    Combines `parse_to_ast()` and `ASGResolver.resolve()` in a single call.

    *Parameters:*

    `source`::
      The complete raw AsciiDoc input string to parse.
    `grammar_file`::
      File path to the Lark EBNF grammar authority. Defaults to package internal `grammar.lark`.
    `base_dir`::
      Base directory for resolving relative `include::` paths. Defaults to current working directory.
    `safe_mode`::
      Security confinement mode (`0` / `False` = unsafe, `1` / `True` = safe, `2` = server).
    `preprocess_directives`::
      If True, expands AsciiDoc preprocessing directives (`include::`, `ifdef`, `ifndef`, `ifeval`).
    `strict`::
      If True, raises `AsciiDocSyntaxError` upon syntax or structural anomalies; if False, degrades gracefully.
    `extra_authority_schemes`::
      Additional URI scheme prefixes with authority syntax (e.g. `["custom"]`).
    `extra_opaque_schemes`::
      Additional URI scheme prefixes with opaque syntax (e.g. `["urn"]`).
    `loader`::
      Optional `FileProvider` instance (`FsLoader` or `MemoryLoader`) for resolving and loading included resources.
    `catalog`::
      Optional `WorkspaceCatalog` for multi-file workspace cross-reference resolution.
    `current_file_id`::
      Relative file ID of the document being resolved (defaults to `"root"`).
    `macro_handlers`::
      Optional mapping of macro names to `MacroHandler` callables for expanding custom block and inline macros.
    `include_locations`::
      When `True` (default), preserve `location` metadata in the returned ASG dictionary.

    *Returns:*

    A spec-compliant Abstract Semantic Graph (ASG) dictionary.
    """
    from .resolver import ASGResolver

    doc = parse_to_ast(
        source=source,
        grammar_file=grammar_file,
        base_dir=base_dir,
        safe_mode=safe_mode,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
    )
    return ASGResolver(
        catalog=catalog,
        current_file_id=current_file_id,
        macro_handlers=macro_handlers,
    ).resolve(doc, include_locations=include_locations)


def parse_inlines(
    source: str,
    grammar_file: str = grammar.DEFAULT_GRAMMAR,
) -> list[Node]:
    """
    Parse a string containing only inline formatting directly into a list of AST inline nodes.

    *Parameters:*

    `source`::
      AsciiDoc inline formatting string (e.g. `"*bold* and _italic_"`).
    `grammar_file`::
      File path to the Lark EBNF grammar authority.

    *Returns:*

    List of `Node` AST inline instances.
    """
    if not source:
        return []

    if not document_transformer._INLINE_TRIGGER_RE.search(source):
        return [Text(source)]

    parser = get_inline_parser(grammar_file=grammar_file)
    try:
        tree = parser.parse(source)
    except UnexpectedInput as e:
        context = e.get_context(source)
        expected_str = errors._format_expected_terminals(e)
        context_display = f"{context}\n{expected_str}" if expected_str else context
        message = (
            f"Syntax error at line {e.line}, column {e.column}.\n{context_display}"
        )
        raise errors.AsciiDocSyntaxError(
            message, line=e.line, column=e.column, context=context_display
        ) from e
    try:
        result = document_transformer.AsciiDocTransformer(
            inline_parser_factory=get_inline_parser
        ).transform(tree)
    except VisitError as e:
        if isinstance(e.orig_exc, errors.AsciiDocSyntaxError):
            raise e.orig_exc from e
        raise
    if isinstance(result, list):
        return result
    elif isinstance(result, Node):
        return [result]
    else:
        return []
