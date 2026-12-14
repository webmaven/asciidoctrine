"""Unit tests for ASG dictionary and AST convenience helpers (#180, #181)."""

from __future__ import annotations

import asciidoctrine
from asciidoctrine import (
    ASGResolver,
    extract_plain_text,
    get_document_title,
    parse_to_ast,
    partition_table_rows,
)


def test_asg_helpers_exported_in_all() -> None:
    """Helpers are exported at top-level asciidoctrine.__all__."""
    for name in ("extract_plain_text", "get_document_title", "partition_table_rows"):
        assert name in asciidoctrine.__all__


def test_extract_plain_text_on_asg_dicts_and_ast() -> None:
    """extract_plain_text handles ASG dicts, inline spans, callouts, and AST nodes (#180)."""
    ast = parse_to_ast("= Doc Title\n\nHello *bold* world.\n")
    asg = ASGResolver().resolve(ast)

    assert extract_plain_text(ast.blocks[0]) == "Hello bold world."
    assert extract_plain_text(asg["blocks"][0]) == "Hello bold world."
    assert extract_plain_text([{"name": "text", "value": "A"}, "B"]) == "AB"
    assert extract_plain_text({"name": "callout", "value": 1}) == "<1>"
    assert (
        extract_plain_text({"name": "verse", "inlines": [{"value": "line"}]}) == "line"
    )
    assert (
        extract_plain_text(
            {"blocks": [{"inlines": [{"value": "p1"}]}, {"value": "p2"}]}
        )
        == "p1\np2"
    )
    assert extract_plain_text({"name": "section", "title": [{"value": "Sec"}]}) == "Sec"
    assert extract_plain_text({"name": "empty"}) == ""
    assert extract_plain_text(123) == ""


def test_get_document_title_on_asg_and_ast() -> None:
    """get_document_title extracts title from header.title or fallback title (#180)."""
    from asciidoctrine import Document

    ast = parse_to_ast("= My _Awesome_ Guide\n\nBody.\n")
    asg = ASGResolver().resolve(ast)

    assert get_document_title(ast) == "My Awesome Guide"
    assert get_document_title(Document()) is None
    assert get_document_title(asg) == "My Awesome Guide"
    assert get_document_title({"title": [{"name": "text", "value": "Alt"}]}) == "Alt"
    assert get_document_title({"blocks": []}) is None
    assert get_document_title("not-a-doc") is None


def test_partition_table_rows_on_asg_and_ast() -> None:
    """partition_table_rows splits header and body rows without mutating ASG (#181)."""
    ast = parse_to_ast('[options="header"]\n|===\n| H1 | H2\n| C1 | C2\n|===\n')
    asg = ASGResolver().resolve(ast)

    head_ast, body_ast = partition_table_rows(ast.blocks[0])
    assert len(head_ast) == 1 and len(body_ast) == 1

    head_asg, body_asg = partition_table_rows(asg["blocks"][0])
    assert len(head_asg) == 1 and len(body_asg) == 1
    assert extract_plain_text(head_asg[0]["cells"][0]) == "H1"
    assert extract_plain_text(body_asg[0]["cells"][0]) == "C1"

    # Explicit header_rows / body_rows passthrough
    h_exp, b_exp = partition_table_rows({"header_rows": ["H"], "body_rows": ["B"]})
    assert h_exp == ["H"] and b_exp == ["B"]

    # Metadata.attributes forward-compatibility (#146/#148) with list options
    asg_1_0 = {
        "name": "table",
        "metadata": {"attributes": {"options": ["header"]}},
        "rows": [{"cells": ["H"]}, {"cells": ["B"]}],
    }
    h_1_0, b_1_0 = partition_table_rows(asg_1_0)
    assert len(h_1_0) == 1 and len(b_1_0) == 1

    # Non-list/str options
    h_bad_opt, b_bad_opt = partition_table_rows(
        {"attributes": {"options": 42}, "rows": [{"cells": ["R"]}]}
    )
    assert h_bad_opt == [] and len(b_bad_opt) == 1

    # Without header option
    plain_ast = parse_to_ast("|===\n| A | B\n|===\n")
    h_plain, b_plain = partition_table_rows(plain_ast.blocks[0])
    assert h_plain == [] and len(b_plain) == 1


def test_extract_plain_text_description_list() -> None:
    """extract_plain_text extracts terms and blocks from dlist AST and ASG dicts (#185)."""
    ast = parse_to_ast("CPU:: Central Processing Unit\nRAM:: Random Access Memory\n")
    asg = ASGResolver().resolve(ast)

    dlist_ast = ast.blocks[0]
    dlist_asg = asg["blocks"][0]

    ast_text = extract_plain_text(dlist_ast)
    asg_text = extract_plain_text(dlist_asg)

    assert "CPU" in ast_text and "Central Processing Unit" in ast_text
    assert "RAM" in ast_text and "Random Access Memory" in ast_text
    assert "CPU" in asg_text and "Central Processing Unit" in asg_text
    assert "RAM" in asg_text and "Random Access Memory" in asg_text
    # Direct dlist item dict
    item_text = extract_plain_text(dlist_asg["items"][0])
    assert "CPU" in item_text and "Central Processing Unit" in item_text
