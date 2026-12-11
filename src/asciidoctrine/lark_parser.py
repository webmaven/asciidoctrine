"""
Lark Earley parser orchestration, parser cache management, and public parse entry points.
"""

from __future__ import annotations

import copy
import functools
import os
import re
import tempfile
import threading
from pathlib import Path

import platformdirs
from lark import Lark
from lark.exceptions import UnexpectedInput, VisitError

from . import auditor, errors, grammar, list_continuations
from .earley_optimizer import optimize_earley_parser
from .loader import FileProvider
from .nodes import Document, Node, Text
from .preprocessor import Preprocessor
from .transformers import document_transformer

__all__ = [
    "clear_ast_cache",
    "clear_parser_cache",
    "get_document_parser",
    "get_inline_parser",
    "parse_inlines",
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
    mtime = os.path.getmtime(grammar_file) if os.path.exists(grammar_file) else 0.0
    cache_key = (grammar_file, mtime, authority_schemes, opaque_schemes)

    with _PARSER_LOCK:
        if cache_key in _DOCUMENT_PARSERS:
            return _DOCUMENT_PARSERS[cache_key]

        with open(grammar_file, encoding="utf-8") as f:
            grammar_src = f.read()

        if authority_schemes or opaque_schemes:
            grammar.build_uri_terminal(list(authority_schemes), list(opaque_schemes))

        block_grammar = grammar._build_block_grammar(grammar_src)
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
    mtime = os.path.getmtime(grammar_file) if os.path.exists(grammar_file) else 0.0
    cache_key = (grammar_file, mtime, authority_schemes, opaque_schemes)

    with _PARSER_LOCK:
        if cache_key in _INLINE_PARSERS:
            return _INLINE_PARSERS[cache_key]

        with open(grammar_file, encoding="utf-8") as f:
            grammar_src = f.read()

        if authority_schemes or opaque_schemes:
            custom_uri_rule = grammar.build_uri_terminal(
                list(authority_schemes), list(opaque_schemes)
            )
            grammar_src = re.sub(
                r"^URI\.3:.*$",
                lambda m: custom_uri_rule,
                grammar_src,
                flags=re.MULTILINE,
            )

        inline_grammar = grammar._build_inline_grammar(grammar_src)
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


@functools.lru_cache(maxsize=256)
def _cached_parse_to_ast(
    source: str,
    authority_schemes: tuple[str, ...],
    opaque_schemes: tuple[str, ...],
) -> Document:
    return _parse_to_ast_impl(
        source=source,
        grammar_file=grammar.DEFAULT_GRAMMAR,
        base_dir=None,
        safe_mode=0,
        preprocess_directives=True,
        strict=True,
        extra_authority_schemes=list(authority_schemes) if authority_schemes else None,
        extra_opaque_schemes=list(opaque_schemes) if opaque_schemes else None,
        loader=None,
    )


def clear_ast_cache() -> None:
    """
    Clear the in-process LRU cache for snippet ASTs.

    Resets the internal `@functools.lru_cache` populated by calls to
    `parse_to_ast(..., use_cache=True)`.

    *Returns:*

    `None`
    """
    _cached_parse_to_ast.cache_clear()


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
    use_cache: bool = False,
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
    `use_cache`::
      If True and `len(source) < 4096`, uses an in-process LRU cache keyed by source and URI schemes.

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
    if (
        use_cache
        and len(source) < 4096
        and grammar_file == grammar.DEFAULT_GRAMMAR
        and base_dir is None
        and int(safe_mode) == 0
        and preprocess_directives is True
        and strict is True
        and loader is None
    ):
        authority_schemes = tuple(extra_authority_schemes or ())
        opaque_schemes = tuple(extra_opaque_schemes or ())
        cached_doc = _cached_parse_to_ast(
            source=source,
            authority_schemes=authority_schemes,
            opaque_schemes=opaque_schemes,
        )
        return copy.deepcopy(cached_doc)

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
