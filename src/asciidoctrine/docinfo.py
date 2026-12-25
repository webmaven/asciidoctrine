"""
Docinfo header/footer file resolution for AsciiDoctrine documents.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .attributes import resolve_attribute_map, substitute_attributes
from .errors import AsciiDocConfinementError
from .loader import FileProvider
from .nodes import Document

__all__ = ["resolve_docinfo"]


def resolve_docinfo(
    doc: Document,
    resolved_attributes: dict[str, Any] | None = None,
    current_file_id: str | None = None,
    *,
    loader: FileProvider | None = None,
    base_dir: str | os.PathLike[str] | None = None,
) -> tuple[str, str]:
    """
    Resolve shared, private, and custom `docinfo` HTML/XML files for `doc`.

    *Parameters:*

    `doc`:: Root `Document` AST node.
    `resolved_attributes`:: Optional pre-resolved attribute map; derived if omitted.
    `current_file_id`:: Optional relative file ID used as a fallback for `docname`.
    `loader`:: Optional `FileProvider` used to resolve and read docinfo files.
    `base_dir`:: Optional base directory overriding `doc.base_dir`.

    *Returns:*

    Tuple `(head_content, footer_content)` with document attributes substituted.
    """
    attrs = (
        resolved_attributes
        if resolved_attributes is not None
        else resolve_attribute_map(getattr(doc, "attributes", {}))
    )
    docinfo_attr = str(attrs.get("docinfo", "")).strip()
    docinfofiles_attr = str(attrs.get("docinfofiles", "")).strip()
    if not docinfo_attr and not docinfofiles_attr:
        return ("", "")

    docinfo_val = [x.strip() for x in docinfo_attr.split(",") if x.strip()]

    is_shared = any(
        v in ("1", "shared", "shared-head", "shared-footer") for v in docinfo_val
    )
    is_private = any(
        v in ("private", "private-head", "private-footer") for v in docinfo_val
    )

    docname = attrs.get("docname")
    if not docname and current_file_id and current_file_id != "root":
        docname = Path(current_file_id).stem
    if not docname:
        docname = "docinfo"

    doc_loader: FileProvider | None = loader
    effective_base = base_dir if base_dir is not None else doc.base_dir
    base_dir_path = (
        Path(os.fspath(effective_base)).resolve()
        if effective_base
        else Path.cwd().resolve()
    )

    docinfodir = str(attrs.get("docinfodir", "")).strip()
    if doc_loader is not None:
        base_dir_str = (
            os.fspath(effective_base)
            if effective_base
            else getattr(doc_loader, "base_dir", os.getcwd())
        )
        target_dir_str = doc_loader.resolve_path(
            docinfodir or "", base_dir=base_dir_str
        )
        target_dir = Path(target_dir_str)
    else:
        if docinfodir:
            target_dir = (base_dir_path / docinfodir).resolve()
        else:
            target_dir = base_dir_path
        target_dir_str = str(target_dir)

    head_contents: list[str] = []
    footer_contents: list[str] = []

    def safe_read(rel_filename: str) -> str:
        if doc_loader is not None:
            full_path = doc_loader.resolve_path(rel_filename, base_dir=target_dir_str)
            try:
                if doc_loader.is_file(full_path):
                    return doc_loader.read_text(full_path)
            except AsciiDocConfinementError:
                raise
            except (OSError, UnicodeDecodeError):
                return ""
            return ""
        file_path = target_dir / rel_filename
        try:
            if not file_path.is_file():
                return ""
            return file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""

    if is_shared:
        for ext in (".html", ".xml"):
            h = safe_read(f"docinfo{ext}") or safe_read(f"docinfo-head{ext}")
            if h:
                head_contents.append(h)
            f = safe_read(f"docinfo-footer{ext}")
            if f:
                footer_contents.append(f)

    if is_private and docname:
        for ext in (".html", ".xml"):
            h = safe_read(f"{docname}-docinfo{ext}") or safe_read(
                f"{docname}-docinfo-head{ext}"
            )
            if h:
                head_contents.append(h)
            f = safe_read(f"{docname}-docinfo-footer{ext}")
            if f:
                footer_contents.append(f)

    if docinfofiles_attr:
        custom_files = [x.strip() for x in docinfofiles_attr.split(",") if x.strip()]
        for cf in custom_files:
            content = safe_read(cf)
            if content:
                if "footer" in cf:
                    footer_contents.append(content)
                else:
                    head_contents.append(content)

    head_str = "".join(head_contents)
    footer_str = "".join(footer_contents)

    if head_str:
        head_str = substitute_attributes(head_str, attrs)
    if footer_str:
        footer_str = substitute_attributes(footer_str, attrs)

    return (head_str, footer_str)
