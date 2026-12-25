"""Top-level parse + semantic resolution pipeline entry points."""

from __future__ import annotations

import os
from typing import Unpack

from .lark_parser import ParseOptions, parse_ast, parse_ast_file
from .loader import derive_file_id
from .nodes import Document
from .resolver import ResolveOptions, SemanticResolver

__all__ = ["FullParseOptions", "parse", "parse_file"]


class FullParseOptions(ParseOptions, ResolveOptions, total=False):
    """Combined parse + semantic resolution keyword options for `parse()` and `parse_file()`."""


def _extract_parse_options(options: FullParseOptions) -> ParseOptions:
    parse_opts: ParseOptions = {}
    if "base_dir" in options:
        parse_opts["base_dir"] = options["base_dir"]
    if "preprocess_directives" in options:
        parse_opts["preprocess_directives"] = options["preprocess_directives"]
    if "strict" in options:
        parse_opts["strict"] = options["strict"]
    if "extra_authority_schemes" in options:
        parse_opts["extra_authority_schemes"] = options["extra_authority_schemes"]
    if "extra_opaque_schemes" in options:
        parse_opts["extra_opaque_schemes"] = options["extra_opaque_schemes"]
    if "loader" in options:
        parse_opts["loader"] = options["loader"]
    if "emit_warnings" in options:
        parse_opts["emit_warnings"] = options["emit_warnings"]

    explicit_macros = options.get("extra_inline_macros")
    macro_handlers = options.get("macro_handlers")
    if explicit_macros or macro_handlers:
        merged: list[str] = list(explicit_macros or ())
        if macro_handlers:
            for k in macro_handlers:
                if k not in merged:
                    merged.append(k)
        parse_opts["extra_inline_macros"] = tuple(merged)

    return parse_opts


def parse(
    source: str,
    **options: Unpack[FullParseOptions],
) -> Document:
    """Parse raw AsciiDoc source text and resolve it into a semantic `Document`."""
    parse_opts = _extract_parse_options(options)
    doc = parse_ast(source, **parse_opts)
    current_file_id = options.get("current_file_id")
    return SemanticResolver(
        catalog=options.get("catalog"),
        current_file_id=current_file_id if current_file_id is not None else "root",
        macro_handlers=options.get("macro_handlers"),
        loader=options.get("loader"),
        base_dir=doc.base_dir,
        assign_section_ids=options.get("assign_section_ids", True),
        xref_ext=options.get("xref_ext"),
    ).resolve(doc, in_place=True)


def parse_file(
    path: str | os.PathLike[str],
    **options: Unpack[FullParseOptions],
) -> Document:
    """Read a UTF-8 AsciiDoc file and parse + resolve it into a semantic `Document`."""
    parse_opts = _extract_parse_options(options)
    doc = parse_ast_file(path, **parse_opts)
    effective_base = doc.base_dir or ""
    loader = options.get("loader")
    if doc.location is not None and doc.location.file:
        display_path = doc.location.file
    elif loader is not None:
        display_path = loader.resolve_path(path, base_dir=options.get("base_dir"))
    else:
        display_path = os.fspath(path)

    current_file_id = options.get("current_file_id")
    resolved_file_id = (
        current_file_id
        if current_file_id is not None
        else derive_file_id(display_path, effective_base)
    )
    return SemanticResolver(
        catalog=options.get("catalog"),
        current_file_id=resolved_file_id,
        macro_handlers=options.get("macro_handlers"),
        loader=loader,
        base_dir=effective_base or None,
        assign_section_ids=options.get("assign_section_ids", True),
        xref_ext=options.get("xref_ext"),
    ).resolve(doc, in_place=True)
