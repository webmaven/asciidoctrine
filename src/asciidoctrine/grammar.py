"""
Grammar path constants, two-pass grammar builders, and custom URI scheme validation.
"""

from __future__ import annotations

import os
import re

DEFAULT_GRAMMAR = os.path.join(os.path.dirname(__file__), "grammar.lark")

_BLOCK_DROP_INLINE_TERMINALS = frozenset(
    {
        "WORD_WITH_UNDERSCORE",
        "OPEN_UNDERSCORE",
        "CLOSE_UNDERSCORE",
        "OPEN_BACKTICK",
        "CLOSE_BACKTICK",
        "LBRACE",
        "RBRACE",
        "EQUALS",
        "BACKTICK",
        "ASTERISK",
        "UNDERSCORE",
        "CIRCUMFLEX",
        "TILDE",
        "HASH",
        "LT",
        "GT",
        "PLUS",
        "INLINE_BREAK",
        "LPAR",
        "RPAR",
        "PASS_MACRO_CONTENT",
        "PASS_TRIPLE_CONTENT",
        "FN_ID",
    }
)


def _build_block_grammar(full_grammar: str) -> str:
    """
    Derive the Pass-1 block-only Earley grammar from `grammar.lark`.

    *Parameters:*

    `full_grammar`:: Raw contents of `grammar.lark`.

    *Returns:*

    Grammar string restricted to block-level rules and raw line terminals.
    """
    block_part, rest = full_grammar.split("// --- Inline Elements ---", 1)
    _, terminals_part = rest.split("// --- Terminals ---", 1)
    kept_term_lines = [
        line
        for line in terminals_part.splitlines()
        if not (
            (m := re.match(r"^([A-Z_][A-Z0-9_]*)(?:\.-?\d+)?:", line))
            and m.group(1) in _BLOCK_DROP_INLINE_TERMINALS
        )
    ]
    block_part = re.sub(
        r"(dlist_term_(\d+)\.12:\s+)text_content(\s+DLIST_MARKER_\2)",
        r"\1dlist_text_\2\3",
        block_part,
    )
    block_part = re.sub(
        r"^paragraph_first_line:\s*text_content\b",
        "paragraph_first_line: PARA_FIRST_RAW_LINE -> text_content",
        block_part,
        flags=re.MULTILINE,
    )
    return (
        block_part
        + r"""
block_macro.50: WORD "::" MACRO_TARGET [LSQB] [ATTR_LIST_CONTENT] [RSQB] _NEWLINE
              | WORD "::" LSQB [ATTR_LIST_CONTENT] RSQB _NEWLINE
MACRO_TARGET: /[^:\[\n ][^\[\n ]*/
text_content: RAW_LINE
dlist_text_2: DLIST_TERM_TEXT_2 -> text_content
dlist_text_3: DLIST_TERM_TEXT_3 -> text_content
dlist_text_4: DLIST_TERM_TEXT_4 -> text_content
dlist_text_5: DLIST_TERM_TEXT_5 -> text_content
PARA_FIRST_RAW_LINE.-10: /[^ \t\n][^\n]*/
RAW_LINE.-10: /[ \t]*[^ \t\n][^\n]*/
DLIST_TERM_TEXT_2.-5: /[^\n]+?(?=[ \t]*::(?!:)(?:[ \t\n]|$))/
DLIST_TERM_TEXT_3.-5: /[^\n]+?(?=[ \t]*:::(?!:)(?:[ \t\n]|$))/
DLIST_TERM_TEXT_4.-5: /[^\n]+?(?=[ \t]*::::(?!:)(?:[ \t\n]|$))/
DLIST_TERM_TEXT_5.-5: /[^\n]+?(?=[ \t]*:::::(?!:)(?:[ \t\n]|$))/
"""
        + "\n".join(kept_term_lines)
    )


def _build_inline_grammar(full_grammar: str) -> str:
    """
    Derive the Pass-2 inline-only Earley grammar from `grammar.lark`.

    *Parameters:*

    `full_grammar`:: Raw contents of `grammar.lark`.

    *Returns:*

    Grammar string restricted to inline-level rules and terminals.
    """
    block_part, rest = full_grammar.split("// --- Inline Elements ---", 1)
    inline_part, terminals_part = rest.split("// --- Terminals ---", 1)
    extra_block = [
        line
        for line in block_part.splitlines()
        if re.match(r"^(?:inline_attribute_list|ATTR_LIST_CONTENT)\b", line)
    ]
    inline_clean = "\n".join(
        line
        for line in inline_part.splitlines()
        if not line.startswith("block_macro")
        and not line.lstrip().startswith('| WORD "::"')
    )
    return (
        "\n".join(extra_block)
        + "\n"
        + inline_clean
        + "\n// --- Terminals ---\n"
        + terminals_part
    )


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
