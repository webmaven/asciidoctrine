"""
Grammar path constants, two-pass grammar builders, and custom URI scheme validation.
"""

from __future__ import annotations

import functools
import hashlib
import os
import re
from collections.abc import Sequence

__all__ = [
    "BUILTIN_INLINE_MACROS",
    "DEFAULT_AUTHORITY_SCHEMES",
    "DEFAULT_GRAMMAR",
    "DEFAULT_OPAQUE_SCHEMES",
    "GRAMMARS_DIR",
    "RESERVED_SCHEMES_BLACKLIST",
    "build_uri_terminal",
    "get_engine_digest",
    "get_grammar_mtime",
    "load_block_grammar",
    "load_inline_grammar",
    "validate_custom_inline_macro",
    "validate_custom_scheme",
]

GRAMMARS_DIR = os.path.join(os.path.dirname(__file__), "grammars")
DEFAULT_GRAMMAR = GRAMMARS_DIR

BUILTIN_INLINE_MACROS: frozenset[str] = frozenset(
    {
        "link",
        "image",
        "icon",
        "anchor",
        "xref",
        "footnote",
        "footnoteref",
        "indexterm",
        "kbd",
        "btn",
        "menu",
        "stem",
        "asciimath",
        "latexmath",
        "pass",
    }
)

_CUSTOM_INLINE_MACRO_RE = re.compile(r"^[a-z][a-z0-9._-]*$")


def validate_custom_inline_macro(name: str) -> str:
    """Validate and normalize a custom Pass-2 inline macro name."""
    cleaned = name.strip().lower()
    if not cleaned or not _CUSTOM_INLINE_MACRO_RE.match(cleaned):
        raise ValueError(
            f"Custom inline macro name '{name}' must start with a lowercase ASCII letter "
            "and contain only lowercase letters, digits, dots, underscores, or hyphens."
        )
    return cleaned


def _compute_engine_digest(grammar_dir: str | os.PathLike[str]) -> str:
    from . import __version__

    hasher = hashlib.sha256()
    hasher.update(f"version:{__version__}\n".encode())
    base = os.fspath(grammar_dir)
    if os.path.isdir(base):
        for fname in sorted(f for f in os.listdir(base) if f.endswith(".lark")):
            fpath = os.path.join(base, fname)
            hasher.update(f"file:{fname}\n".encode())
            with open(fpath, "rb") as fh:
                hasher.update(fh.read())
            hasher.update(b"\n")
    elif os.path.isfile(base):
        hasher.update(f"file:{os.path.basename(base)}\n".encode())
        with open(base, "rb") as fh:
            hasher.update(fh.read())
    return hasher.hexdigest()


@functools.lru_cache(maxsize=1)
def _get_default_engine_digest() -> str:
    return _compute_engine_digest(DEFAULT_GRAMMAR)


def get_engine_digest(grammar_dir: str | os.PathLike[str] = DEFAULT_GRAMMAR) -> str:
    """Return a deterministic SHA-256 hex digest over package version and `.lark` grammar sources."""
    if os.fspath(grammar_dir) == DEFAULT_GRAMMAR:
        return _get_default_engine_digest()
    return _compute_engine_digest(grammar_dir)


def _read_grammar_part(base_dir: str, filename: str) -> str:
    with open(os.path.join(base_dir, filename), encoding="utf-8") as f:
        return f.read()


def get_grammar_mtime(grammar_file: str = DEFAULT_GRAMMAR) -> float:
    """Return a modification timestamp key for a modular grammar directory or custom file."""
    if os.path.isdir(grammar_file):
        mtimes = [
            os.path.getmtime(os.path.join(grammar_file, name))
            for name in (
                "blocks.lark",
                "pass1_bindings.lark",
                "inlines.lark",
                "shared.lark",
            )
            if os.path.exists(os.path.join(grammar_file, name))
        ]
        return max(mtimes, default=0.0)
    return os.path.getmtime(grammar_file) if os.path.exists(grammar_file) else 0.0


def load_block_grammar(grammar_file: str = DEFAULT_GRAMMAR) -> str:
    """Assemble the Pass-1 block-only Earley grammar via clean file concatenation."""
    if os.path.isdir(grammar_file):
        return (
            _read_grammar_part(grammar_file, "blocks.lark")
            + "\n"
            + _read_grammar_part(grammar_file, "pass1_bindings.lark")
            + "\n"
            + _read_grammar_part(grammar_file, "shared.lark")
        )
    with open(grammar_file, encoding="utf-8") as f:
        return f.read()


def load_inline_grammar(
    grammar_file: str = DEFAULT_GRAMMAR,
    *,
    extra_authority_schemes: list[str] | None = None,
    extra_opaque_schemes: list[str] | None = None,
    extra_inline_macros: Sequence[str] | None = None,
) -> str:
    """Assemble the Pass-2 inline-only Earley grammar via clean file concatenation."""
    if os.path.isdir(grammar_file):
        inline_src = (
            _read_grammar_part(grammar_file, "inlines.lark")
            + "\n"
            + _read_grammar_part(grammar_file, "shared.lark")
        )
    else:
        with open(grammar_file, encoding="utf-8") as f:
            inline_src = f.read()

    if extra_authority_schemes or extra_opaque_schemes:
        custom_uri_rule = build_uri_terminal(
            extra_authority_schemes, extra_opaque_schemes
        )
        inline_src = re.sub(
            r"^URI\.3:.*$",
            lambda _m: custom_uri_rule,
            inline_src,
            flags=re.MULTILINE,
        )

    if extra_inline_macros:
        normalized = [validate_custom_inline_macro(m) for m in extra_inline_macros]
        custom_names = sorted(
            {m for m in normalized if m not in BUILTIN_INLINE_MACROS},
            key=len,
            reverse=True,
        )
        if custom_names:
            pattern = "|".join(re.escape(m) for m in custom_names)
            prefix_re = f"(?<![a-zA-Z0-9_-])(?:{pattern}):(?!:)"
            inline_src = re.sub(
                r"^(WORD:\s*/\(\?:\(\?!\(\?:.+?)(\)\)\[\^ )",
                lambda m: f"{m.group(1)}|{prefix_re}{m.group(2)}",
                inline_src,
                count=1,
                flags=re.MULTILINE,
            )
            inline_src = re.sub(
                r"^\?base_inline:\s*",
                "?base_inline: inline_extension | ",
                inline_src,
                count=1,
                flags=re.MULTILINE,
            )
            inline_src += (
                "\ninline_extension.10: CUSTOM_INLINE_MACRO_PREFIX (TARGET | URI)? inline_attribute_list\n"
                f"CUSTOM_INLINE_MACRO_PREFIX.5: /{prefix_re}/\n"
            )
    return inline_src


DEFAULT_AUTHORITY_SCHEMES = ("https?", "ftps?", "file", "ircs?", "wss?", "git", "ssh")
DEFAULT_OPAQUE_SCHEMES = ("mailto", "data", "tel", "sms")

RESERVED_SCHEMES_BLACKLIST = {
    # Built-in schemes
    "http",
    "https",
    "ftp",
    "ftps",
    "file",
    "mailto",
    "tel",
    "sms",
    "data",
    "git",
    "ssh",
    "ws",
    "wss",
    "irc",
    "ircs",
    # Macro & Inline prefixes
    "link",
    "image",
    "icon",
    "xref",
    "anchor",
    "pass",
    "stem",
    "latexmath",
    "asciimath",
    "btn",
    "kbd",
    "menu",
    # Admonitions & Block labels
    "note",
    "tip",
    "important",
    "warning",
    "caution",
    "todo",
    "fixme",
    "see",
    "example",
    "sidebar",
    "quote",
    "verse",
    "literal",
    "listing",
    "source",
    "passthrough",
    "comment",
    # Headers, Attributes, & Common Colon-followed Terms
    "author",
    "version",
    "revision",
    "title",
    "header",
    "footer",
    "toc",
    "index",
    "style",
    "class",
    "role",
    "id",
    "ref",
    "tag",
    "tags",
    "include",
    "to",
    "cc",
    "bcc",
    "date",
    "time",
    "ssn",
}


def validate_custom_scheme(scheme: str) -> str:
    """
    Validate and normalize a custom URI scheme string.

    *Parameters:*

    `scheme`:: Candidate URI scheme name (2–10 lowercase ASCII letters, digits, or hyphens).

    *Returns:*

    Normalized lowercase scheme string.
    """
    scheme_clean = scheme.strip().lower()
    if not (2 <= len(scheme_clean) <= 10):
        raise ValueError(
            f"Custom scheme '{scheme}' must be between 2 and 10 characters in length."
        )
    if not re.match(r"^[a-z0-9\-]+$", scheme_clean):
        raise ValueError(
            f"Custom scheme '{scheme}' contains invalid characters. Must contain only lowercase ASCII letters, digits, or hyphens."
        )
    if scheme_clean in RESERVED_SCHEMES_BLACKLIST:
        raise ValueError(
            f"Custom scheme '{scheme}' is reserved or blacklisted and cannot be registered as a custom URI scheme."
        )
    return scheme_clean


def build_uri_terminal(
    extra_authority_schemes: list[str] | None = None,
    extra_opaque_schemes: list[str] | None = None,
) -> str:
    """
    Build the `URI.3` Lark grammar terminal rule string with optional custom schemes.

    *Parameters:*

    `extra_authority_schemes`:: Optional list of custom `scheme://...` schemes.
    `extra_opaque_schemes`:: Optional list of custom `scheme:...` opaque schemes.

    *Returns:*

    A `URI.3: ...` Lark terminal definition line.
    """
    auth = list(DEFAULT_AUTHORITY_SCHEMES)
    if extra_authority_schemes:
        for s in extra_authority_schemes:
            auth.append(validate_custom_scheme(s))

    opaque = list(DEFAULT_OPAQUE_SCHEMES)
    if extra_opaque_schemes:
        for s in extra_opaque_schemes:
            opaque.append(validate_custom_scheme(s))

    auth_pattern = "|".join(auth)
    opaque_pattern = "|".join(opaque)
    return (
        f"URI.3: /({auth_pattern}):\\/\\/[^\\s\\[\\]]+(?<![*_\\`.,;:!?\\)\\}}>])/ "
        f"| /({opaque_pattern}):[^\\s\\[\\]]+(?<![*_\\`.,;:!?\\)\\}}>])/"
    )
