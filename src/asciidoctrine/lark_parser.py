"""
Lark Earley parser orchestration, parser cache management, and public parse entry points.
"""

from __future__ import annotations

import os
import posixpath
import re
import tempfile
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import platformdirs
from lark import Lark
from lark.exceptions import UnexpectedInput, VisitError

from . import auditor, errors, grammar, list_continuations
from .earley_optimizer import optimize_earley_parser
from .loader import FileProvider, MemoryLoader
from .nodes import Document, Node, Paragraph, SourceSpan, Text
from .preprocessor import Preprocessor
from .transformers import document_transformer

if TYPE_CHECKING:
    from .resolver import MacroHandler
    from .workspace import WorkspaceCatalog

__all__ = [
    "clear_caches",
    "might_contain_listings",
    "parse",
    "parse_ast",
    "parse_ast_file",
    "parse_file",
    "parse_inlines",
]

_LISTING_TRIGGER_RE = re.compile(
    r"^\s*(?:----|\.\.\.\.|\[source|\[listing|>>>)|include::",
    re.MULTILINE | re.IGNORECASE,
)


def might_contain_listings(source: str) -> bool:
    """Return True if *source* may contain an AsciiDoc listing/code block or include."""
    return bool(_LISTING_TRIGGER_RE.search(source))


def _build_plain_prose_document(
    source: str,
    *,
    had_trailing_newline: bool,
    line_ending: str,
    base_dir: str | None,
    filepath: str | None,
) -> Document:
    """Build a Document AST for plain-prose strings with exact 1-based SourceSpans."""
    paragraphs: list[Paragraph] = []
    lines = source.splitlines()
    chunk_lines: list[str] = []
    start_line = 1

    def _flush(end_line: int) -> None:
        if not chunk_lines:
            return
        text_val = "\n".join(chunk_lines)
        end_col = max(1, len(chunk_lines[-1]))
        span = SourceSpan(
            start_line=start_line,
            start_col=1,
            end_line=end_line,
            end_col=end_col,
            file=filepath,
        )
        text_node = Text(value=text_val)
        text_node.location = span
        para = Paragraph(inlines=[text_node])
        para.location = span
        paragraphs.append(para)
        chunk_lines.clear()

    for lineno, line in enumerate(lines, start=1):
        if line.strip():
            if not chunk_lines:
                start_line = lineno
            chunk_lines.append(line.strip())
        else:
            _flush(lineno - 1)
    _flush(len(lines))

    doc = Document(blocks=paragraphs)
    doc.had_trailing_newline = had_trailing_newline
    doc.line_ending = line_ending
    doc.is_preprocessed = False
    doc.included_files = []
    doc.base_dir = base_dir
    return doc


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


def clear_caches() -> None:
    """Clear all cached compiled parser instances."""
    with _PARSER_LOCK:
        _DOCUMENT_PARSERS.clear()
        _INLINE_PARSERS.clear()


def _get_document_parser(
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


def _get_inline_parser(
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


def _stamp_file_on_spans(doc: Document, filepath: str) -> None:
    def _stamp_node(node: Node) -> None:
        if node.location is not None and node.location.file is None:
            loc = node.location
            node.location = SourceSpan(
                start_line=loc.start_line,
                start_col=loc.start_col,
                end_line=loc.end_line,
                end_col=loc.end_col,
                file=filepath,
            )
        if node.title is not None:
            for t_node in node.title.walk():
                _stamp_node(t_node)

    for node in doc.walk():
        _stamp_node(node)
    if doc.header is not None:
        _stamp_node(doc.header)
        for author in doc.header.authors:
            for a_node in author.walk():
                _stamp_node(a_node)
        if doc.header.revision is not None:
            for r_node in doc.header.revision.walk():
                _stamp_node(r_node)


def _parse_ast_impl(
    source: str,
    *,
    base_dir: str | os.PathLike[str] | None = None,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: Sequence[str] | None = None,
    extra_opaque_schemes: Sequence[str] | None = None,
    loader: FileProvider | None = None,
    filepath: str | None = None,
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
    base_dir_str = os.fspath(base_dir) if base_dir is not None else None

    if (
        not extra_authority_schemes
        and not extra_opaque_schemes
        and document_transformer.is_plain_prose(source)
    ):
        effective_base = (
            os.path.abspath(base_dir_str)
            if base_dir_str is not None and loader is None
            else (
                base_dir_str
                if base_dir_str is not None
                else (
                    getattr(loader, "base_dir", None)
                    if loader is not None
                    else os.path.abspath(os.getcwd())
                )
            )
        )
        return _build_plain_prose_document(
            source,
            had_trailing_newline=had_trailing_newline,
            line_ending=line_ending,
            base_dir=effective_base,
            filepath=filepath,
        )

    if source and not source.endswith("\n"):
        source += "\n"

    preprocessor = Preprocessor(
        base_dir_str,
        preprocess_directives=preprocess_directives,
        strict=strict,
        loader=loader,
    )
    processed_source = preprocessor.process(source)

    if strict:
        if getattr(preprocessor, "root_in_verbatim", None) is not None:
            raise errors.AsciiDocSyntaxError(
                f"Syntax error: Unclosed verbatim block '{preprocessor.root_in_verbatim}'.",
                filepath=filepath,
            )
        if getattr(preprocessor, "root_delimiter_stack", None):
            raise errors.AsciiDocSyntaxError(
                f"Syntax error: Unclosed block delimiter '{preprocessor.root_delimiter_stack[-1]}'.",
                filepath=filepath,
            )

    parser = _get_document_parser(
        extra_authority_schemes=tuple(extra_authority_schemes or ()),
        extra_opaque_schemes=tuple(extra_opaque_schemes or ()),
    )
    try:
        tree = parser.parse(processed_source)
    except UnexpectedInput as e:
        context = e.get_context(processed_source)
        origin_file, origin_line = preprocessor.line_map.get(e.line, (None, e.line))
        if (origin_file is None or origin_file == "<root>") and filepath is not None:
            origin_file = filepath
        expected_str = errors._format_expected_terminals(e)
        context_display = f"{context}\n{expected_str}" if expected_str else context
        message = (
            f"Syntax error at line {origin_line}, column {e.column}.\n{context_display}"
        )
        if origin_file and origin_file != "<root>":
            message = f"Syntax error in {os.path.basename(origin_file)} at line {origin_line}, column {e.column}.\n{context_display}"
        try:
            errors._check_unclosed_inline_footnote(
                processed_source, preprocessor.line_map, e
            )
        except errors.AsciiDocSyntaxError as fn_err:
            if fn_err.filepath is None and filepath is not None:
                fn_err.filepath = filepath
            raise
        raise errors.AsciiDocSyntaxError(
            message,
            line=origin_line,
            column=e.column,
            context=context_display,
            filepath=origin_file,
        ) from e
    try:
        transformer = document_transformer.AsciiDocTransformer(
            strict=strict,
            extra_authority_schemes=tuple(extra_authority_schemes or ()),
            extra_opaque_schemes=tuple(extra_opaque_schemes or ()),
            inline_parser_factory=_get_inline_parser,
        )
        ast_root = transformer.transform(tree)
    except VisitError as e:
        if isinstance(e.orig_exc, errors.AsciiDocSyntaxError):
            try:
                errors._check_unclosed_inline_footnote(
                    processed_source, preprocessor.line_map, e.orig_exc
                )
            except errors.AsciiDocSyntaxError as fn_err:
                if fn_err.filepath is None and filepath is not None:
                    fn_err.filepath = filepath
                raise
            if e.orig_exc.filepath is None and filepath is not None:
                e.orig_exc.filepath = filepath
            raise e.orig_exc from e
        raise
    if not isinstance(ast_root, Document):
        raise TypeError("Parsing did not return a Document node.")
    ast_root.blocks = list_continuations.resolve_list_continuations(ast_root.blocks)
    ast_root.had_trailing_newline = had_trailing_newline
    ast_root.line_ending = line_ending
    ast_root.is_preprocessed = preprocessor.is_preprocessed
    ast_root.included_files = sorted(list(preprocessor.included_files_set))
    ast_root.base_dir = preprocessor.base_dir

    if filepath is not None:
        _stamp_file_on_spans(ast_root, filepath)

    for pre_diag in preprocessor.diagnostics:
        if (
            pre_diag.span is not None
            and pre_diag.span.file is None
            and filepath is not None
        ):
            pre_diag = errors.AsciiDocDiagnostic(
                severity=pre_diag.severity,
                code=pre_diag.code,
                message=pre_diag.message,
                target=pre_diag.target,
                span=SourceSpan(
                    start_line=pre_diag.span.start_line,
                    start_col=pre_diag.span.start_col,
                    end_line=pre_diag.span.end_line,
                    end_col=pre_diag.span.end_col,
                    file=filepath,
                ),
            )
        ast_root.diagnostics.append(pre_diag)

    for tr_diag in transformer.diagnostics:
        span = tr_diag.span
        if span is not None:
            origin_file, origin_line = preprocessor.line_map.get(
                span.start_line, (span.file, span.start_line)
            )
            if origin_file == "<root>":
                origin_file = filepath
            elif origin_file is None:
                origin_file = filepath
            line_delta = origin_line - span.start_line
            span = SourceSpan(
                start_line=origin_line,
                start_col=span.start_col,
                end_line=span.end_line + line_delta,
                end_col=span.end_col,
                file=origin_file,
            )
            tr_diag = errors.AsciiDocDiagnostic(
                severity=tr_diag.severity,
                code=tr_diag.code,
                message=tr_diag.message,
                target=tr_diag.target,
                span=span,
            )
        ast_root.diagnostics.append(tr_diag)

    source_lines = processed_source.splitlines()
    if strict:
        try:
            auditor.ASTSyntaxAuditor(
                source_lines, line_map=preprocessor.line_map
            ).visit(ast_root)
        except errors.AsciiDocSyntaxError as aud_err:
            if aud_err.filepath is None and filepath is not None:
                aud_err.filepath = filepath
            raise
    else:
        perm_auditor = auditor.PermissiveSyntaxWarningAuditor(
            source_lines, line_map=preprocessor.line_map
        )
        perm_auditor.visit(ast_root)
        ast_root.diagnostics.extend(perm_auditor.diagnostics)

    return ast_root


def parse_ast(
    source: str,
    *,
    base_dir: str | os.PathLike[str] | None = None,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: Sequence[str] | None = None,
    extra_opaque_schemes: Sequence[str] | None = None,
    loader: FileProvider | None = None,
) -> Document:
    """
    Parse raw AsciiDoc source text into an unresolved syntax-level `Document` AST.

    *Parameters:*

    `source`:: Raw AsciiDoc document text.
    `base_dir`:: Optional base directory for resolving `include::` directives.
    `preprocess_directives`:: When `True`, expand `include::` and conditionals.
    `strict`:: When `True`, raise on syntax errors; otherwise attach diagnostics.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.
    `loader`:: Optional `FileProvider` used by the preprocessor for includes.

    *Returns:*

    An unresolved syntax-level `Document` AST.

    *Raises:*

    `AsciiDocSyntaxError`:: On syntax errors when `strict=True`.
    `PreprocessorError`:: On invalid or missing directives when `strict=True`.
    `AsciiDocConfinementError`:: When an include violates loader confinement.
    """
    return _parse_ast_impl(
        source=source,
        base_dir=base_dir,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
    )


def _read_via_loader_or_path(
    path: str | os.PathLike[str],
    *,
    base_dir: str | os.PathLike[str] | None = None,
    loader: FileProvider | None = None,
) -> tuple[str, str, str]:
    """Return `(source, effective_base, display_filepath)` using `loader` if provided."""
    if loader is not None:
        resolved = loader.resolve_path(path, base_dir=base_dir)
        source = loader.read_text(resolved)
        if base_dir is not None:
            effective_base = os.fspath(base_dir)
        elif isinstance(loader, MemoryLoader):
            effective_base = posixpath.dirname(resolved.replace("\\", "/")) or "/"
        else:
            effective_base = str(Path(resolved).parent)
        return source, effective_base, resolved

    file_path = Path(os.fspath(path))
    source = file_path.read_text(encoding="utf-8")
    effective_base = (
        os.fspath(base_dir) if base_dir is not None else str(file_path.parent)
    )
    return source, effective_base, str(file_path)


def _derive_file_id(filepath: str, base_dir: str) -> str:
    norm_file = filepath.replace("\\", "/")
    norm_base = base_dir.replace("\\", "/").rstrip("/")
    if norm_base and norm_file.startswith(norm_base + "/"):
        return norm_file[len(norm_base) + 1 :]
    try:
        return Path(filepath).resolve().relative_to(Path(base_dir).resolve()).as_posix()
    except ValueError:
        return Path(filepath).name


def parse_ast_file(
    path: str | os.PathLike[str],
    *,
    base_dir: str | os.PathLike[str] | None = None,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: Sequence[str] | None = None,
    extra_opaque_schemes: Sequence[str] | None = None,
    loader: FileProvider | None = None,
) -> Document:
    """
    Read a UTF-8 AsciiDoc file and parse it into an unresolved `Document` AST.

    *Parameters:*

    `path`:: Path to the AsciiDoc source file (resolved via `loader` if provided).
    `base_dir`:: Optional base directory for file and `include::` resolution.
    `preprocess_directives`:: When `True`, expand `include::` and conditionals.
    `strict`:: When `True`, raise on syntax errors; otherwise attach diagnostics.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.
    `loader`:: Optional `FileProvider` for reading `path` and any includes.

    *Returns:*

    An unresolved syntax-level `Document` AST with `location.file` stamped.

    *Raises:*

    `FileNotFoundError`:: If `path` does not exist.
    `AsciiDocSyntaxError`:: On syntax errors when `strict=True`.
    `PreprocessorError`:: On invalid or missing directives when `strict=True`.
    `AsciiDocConfinementError`:: When `path` or an include violates confinement.
    """
    source, effective_base, display_path = _read_via_loader_or_path(
        path, base_dir=base_dir, loader=loader
    )
    return _parse_ast_impl(
        source=source,
        base_dir=effective_base,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
        filepath=display_path,
    )


def parse(
    source: str,
    *,
    base_dir: str | os.PathLike[str] | None = None,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: Sequence[str] | None = None,
    extra_opaque_schemes: Sequence[str] | None = None,
    loader: FileProvider | None = None,
    catalog: WorkspaceCatalog | None = None,
    current_file_id: str = "root",
    macro_handlers: Mapping[str, MacroHandler] | None = None,
) -> Document:
    """
    Parse raw AsciiDoc source text and resolve it into a semantic `Document`.

    *Parameters:*

    `source`:: Raw AsciiDoc document text.
    `base_dir`:: Optional base directory for resolving includes and docinfo.
    `preprocess_directives`:: When `True`, expand `include::` and conditionals.
    `strict`:: When `True`, raise on syntax errors; otherwise attach diagnostics.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.
    `loader`:: Optional `FileProvider` used for includes and docinfo.
    `catalog`:: Optional `WorkspaceCatalog` for cross-file xref resolution.
    `current_file_id`:: Relative file ID of the document (defaults to `"root"`).
    `macro_handlers`:: Optional mapping of macro names to `MacroHandler` callables.

    *Returns:*

    A semantically resolved `Document`.

    *Raises:*

    `AsciiDocSyntaxError`:: On syntax errors when `strict=True`.
    `PreprocessorError`:: On invalid or missing directives when `strict=True`.
    `AsciiDocConfinementError`:: When an include violates loader confinement.
    """
    from .resolver import SemanticResolver

    doc = parse_ast(
        source,
        base_dir=base_dir,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
    )
    return SemanticResolver(
        catalog=catalog,
        current_file_id=current_file_id,
        macro_handlers=macro_handlers,
        loader=loader,
        base_dir=doc.base_dir,
    ).resolve(doc, in_place=True)


def parse_file(
    path: str | os.PathLike[str],
    *,
    base_dir: str | os.PathLike[str] | None = None,
    preprocess_directives: bool = True,
    strict: bool = True,
    extra_authority_schemes: Sequence[str] | None = None,
    extra_opaque_schemes: Sequence[str] | None = None,
    loader: FileProvider | None = None,
    catalog: WorkspaceCatalog | None = None,
    current_file_id: str | None = None,
    macro_handlers: Mapping[str, MacroHandler] | None = None,
) -> Document:
    """
    Read a UTF-8 AsciiDoc file and parse + resolve it into a semantic `Document`.

    *Parameters:*

    `path`:: Path to the AsciiDoc source file (resolved via `loader` if provided).
    `base_dir`:: Optional base directory for file, include, and docinfo resolution.
    `preprocess_directives`:: When `True`, expand `include::` and conditionals.
    `strict`:: When `True`, raise on syntax errors; otherwise attach diagnostics.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.
    `loader`:: Optional `FileProvider` for reading `path`, includes, and docinfo.
    `catalog`:: Optional `WorkspaceCatalog` for cross-file xref resolution.
    `current_file_id`:: Optional file ID override; derived from `path` if omitted.
    `macro_handlers`:: Optional mapping of macro names to `MacroHandler` callables.

    *Returns:*

    A semantically resolved `Document` with `location.file` stamped.

    *Raises:*

    `FileNotFoundError`:: If `path` does not exist.
    `AsciiDocSyntaxError`:: On syntax errors when `strict=True`.
    `PreprocessorError`:: On invalid or missing directives when `strict=True`.
    `AsciiDocConfinementError`:: When `path` or an include violates confinement.
    """
    from .resolver import SemanticResolver

    source, effective_base, display_path = _read_via_loader_or_path(
        path, base_dir=base_dir, loader=loader
    )
    doc = _parse_ast_impl(
        source=source,
        base_dir=effective_base,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
        filepath=display_path,
    )
    resolved_file_id = (
        current_file_id
        if current_file_id is not None
        else _derive_file_id(display_path, effective_base)
    )
    return SemanticResolver(
        catalog=catalog,
        current_file_id=resolved_file_id,
        macro_handlers=macro_handlers,
        loader=loader,
        base_dir=effective_base,
    ).resolve(doc, in_place=True)


def parse_inlines(
    source: str,
    *,
    extra_authority_schemes: Sequence[str] | None = None,
    extra_opaque_schemes: Sequence[str] | None = None,
) -> list[Node]:
    """
    Parse an inline-only AsciiDoc string into a list of AST inline nodes.

    *Parameters:*

    `source`:: Raw inline AsciiDoc text.
    `extra_authority_schemes`:: Optional custom `scheme://` URI schemes.
    `extra_opaque_schemes`:: Optional custom `scheme:` opaque URI schemes.

    *Returns:*

    `list[Node]` of parsed inline AST nodes (empty list when `source` is empty).

    *Raises:*

    `AsciiDocSyntaxError`:: If inline syntax parsing fails.
    """
    if not source:
        return []

    if not document_transformer._INLINE_TRIGGER_RE.search(source) and not (
        (extra_authority_schemes or extra_opaque_schemes) and ":" in source
    ):
        return [Text(source)]

    parser = _get_inline_parser(
        extra_authority_schemes=tuple(extra_authority_schemes or ()),
        extra_opaque_schemes=tuple(extra_opaque_schemes or ()),
    )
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
            inline_parser_factory=_get_inline_parser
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
