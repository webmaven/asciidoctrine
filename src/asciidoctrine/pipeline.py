"""Top-level parse + semantic resolution pipeline entry points."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence

from .catalog import WorkspaceCatalog
from .lark_parser import (
    _derive_file_id,
    _parse_ast_impl,
    _read_via_loader_or_path,
    parse_ast,
)
from .loader import FileProvider
from .nodes import Document
from .resolver import MacroHandler, SemanticResolver

__all__ = ["parse", "parse_file"]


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
    emit_warnings: bool = True,
) -> Document:
    """Parse raw AsciiDoc source text and resolve it into a semantic `Document`."""
    doc = parse_ast(
        source,
        base_dir=base_dir,
        preprocess_directives=preprocess_directives,
        strict=strict,
        extra_authority_schemes=extra_authority_schemes,
        extra_opaque_schemes=extra_opaque_schemes,
        loader=loader,
        emit_warnings=emit_warnings,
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
    emit_warnings: bool = True,
) -> Document:
    """Read a UTF-8 AsciiDoc file and parse + resolve it into a semantic `Document`."""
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
        emit_warnings=emit_warnings,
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
