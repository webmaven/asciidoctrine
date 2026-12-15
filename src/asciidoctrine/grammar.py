"""
Grammar path constants, two-pass grammar builders, and custom URI scheme validation.
"""

from __future__ import annotations

import os
import re

GRAMMARS_DIR = os.path.join(os.path.dirname(__file__), "grammars")
DEFAULT_GRAMMAR = GRAMMARS_DIR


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
