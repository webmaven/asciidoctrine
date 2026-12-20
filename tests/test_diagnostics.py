from typing import Any
from unittest.mock import MagicMock

import pytest
from lark.exceptions import UnexpectedInput, UnexpectedToken

from asciidoctrine import serialize_to_asg
from asciidoctrine._lark_diagnostics import (
    _TERMINAL_NAMES,
    _format_expected_terminals,
)
from asciidoctrine.errors import AsciiDocSyntaxError
from asciidoctrine.lark_parser import (
    parse_ast,
    parse_inlines,
)
from asciidoctrine.loader import MemoryLoader
from asciidoctrine.nodes import Document, Paragraph, Ref
from asciidoctrine.resolver import SemanticResolver
from asciidoctrine.workspace import WorkspaceBuilder, WorkspaceCatalog

pytestmark = pytest.mark.unit


def test_terminal_names_mapping() -> None:
    """Verify _TERMINAL_NAMES contains user-friendly descriptions for key grammar terminals."""
    assert "_NEWLINE" in _TERMINAL_NAMES
    assert _TERMINAL_NAMES["_NEWLINE"] == "newline"
    assert _TERMINAL_NAMES["DLIST_MARKER_2"] == ":: (description list marker)"
    assert _TERMINAL_NAMES["SECTION_TITLE_LEAD"] == "section title marker (=)"
    assert _TERMINAL_NAMES["ATTR_LIST_CONTENT"] == "attribute list content"
    assert _TERMINAL_NAMES["EQUALS"] == "="
    assert _TERMINAL_NAMES["LISTING_DELIM"] == "listing block delimiter (----)"
    assert _TERMINAL_NAMES["TABLE_DELIM"] == "table delimiter (|===)"


def test_format_expected_terminals_translates_internal_tokens() -> None:
    """Verify _format_expected_terminals converts internal tokens to friendly names and ignores anonymous ones."""
    mock_exc = MagicMock(spec=UnexpectedInput)
    mock_exc.expected = [
        "_NEWLINE",
        "DLIST_MARKER_2",
        "ATTR_LIST_CONTENT",
        "EQUALS",
        "__ANON_12",
        "CUSTOM_RULE",
    ]
    mock_exc.accepts = None
    mock_exc.allowed = None

    formatted = _format_expected_terminals(mock_exc)
    assert "_NEWLINE" not in formatted
    assert "newline" in formatted
    assert ":: (description list marker)" in formatted
    assert "attribute list content" in formatted
    assert "=" in formatted
    assert "__ANON_12" not in formatted
    assert "CUSTOM_RULE" in formatted


def test_syntax_error_human_readable_tokens() -> None:
    """Verify that AsciiDocSyntaxError diagnostic messages contain friendly names instead of raw Lark terminal names."""
    # parse_inlines with a newline triggers UnexpectedCharacters from Lark
    with pytest.raises(AsciiDocSyntaxError) as exc_info:
        parse_inlines("hello\nworld")

    err_msg = str(exc_info.value)
    # Ensure raw internal terminal names are translated or not exposed
    assert "_NEWLINE" not in err_msg
    # Ensure translated / friendly names are present
    assert "Expected one of:" in err_msg


def test_parse_ast_unexpected_token_translation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify parse_ast formats UnexpectedToken with human-readable expected terminals."""
    from asciidoctrine import lark_parser

    # Create a mock UnexpectedToken exception
    mock_token = MagicMock()
    mock_token.line = 1
    mock_token.column = 5
    mock_token.start_pos = 5
    exc = UnexpectedToken(
        mock_token, expected={"_NEWLINE", "DLIST_MARKER_2", "ATTR_LIST_CONTENT"}
    )
    exc.line = 1
    exc.column = 5
    exc.pos_in_stream = 5

    def fake_parse(_text: str, *args: Any, **kwargs: Any) -> None:
        raise exc

    # Patch parser.parse in _get_document_parser
    parser_instance = lark_parser._get_document_parser()
    monkeypatch.setattr(parser_instance, "parse", fake_parse)

    with pytest.raises(AsciiDocSyntaxError) as exc_info:
        parse_ast("== dummy content\n")

    err = exc_info.value
    err_str = str(err)
    assert "_NEWLINE" not in err_str
    assert "newline" in err_str
    assert ":: (description list marker)" in err_str
    assert "attribute list content" in err_str
    assert "Expected one of:" in err_str


def test_unresolved_cross_reference_graceful_handling() -> None:
    """Verify SemanticResolver records a warning and sets unresolved strategy instead of raising KeyError."""
    catalog = WorkspaceCatalog()
    doc = Document()
    catalog.index_document("main.adoc", doc)

    xref1 = Ref(variant="xref", target="missing.adoc#missing_anchor")
    xref2 = Ref(variant="xref", target="another_missing#local")
    doc2 = Document()
    doc2.blocks.append(Paragraph(inlines=[xref1, xref2]))

    resolver = SemanticResolver(catalog=catalog, current_file_id="main.adoc")
    # Must not raise KeyError!
    asg = serialize_to_asg(resolver.resolve(doc2))

    # Check diagnostics were recorded in resolver.diagnostics
    assert len(resolver.diagnostics) == 2
    w1 = resolver.diagnostics[0]
    assert w1.code == "unresolved_xref"
    assert w1.target == "missing.adoc#missing_anchor"
    assert "Unresolved cross-reference" in w1.message

    w2 = resolver.diagnostics[1]
    assert w2.code == "unresolved_xref"
    assert w2.target == "another_missing#local"
    assert "Unresolved cross-reference" in w2.message

    # Check that in the resolved ASG, both ref nodes are marked as unresolved
    para = asg["blocks"][0]
    ref_node1 = para["inlines"][0]
    ref_node2 = para["inlines"][1]
    assert ref_node1["resolved_strategy"] == "unresolved"
    assert ref_node2["resolved_strategy"] == "unresolved"


def test_workspace_builder_unresolved_xref_graceful() -> None:
    """Verify WorkspaceBuilder resolves projects containing unresolved xrefs without crashing."""
    loader = MemoryLoader(
        {
            "intro.adoc": "= Intro\n\nSee xref:nonexistent.adoc#intro[Missing Doc].",
        }
    )
    builder = WorkspaceBuilder("/workspace", loader=loader)
    graphs = builder.build()
    assert "intro.adoc" in graphs
    intro_asg = serialize_to_asg(graphs["intro.adoc"])
    para = intro_asg["blocks"][0]
    ref_node = para["inlines"][1]  # index 1 after "See "
    assert ref_node["resolved_strategy"] == "unresolved"

    # Verify builder accumulated the diagnostic
    assert len(builder.diagnostics) == 1
    assert builder.diagnostics[0].code == "unresolved_xref"
    assert builder.diagnostics[0].target == "nonexistent.adoc#intro"
    assert len(graphs["intro.adoc"].diagnostics) == 1
    assert graphs["intro.adoc"].diagnostics[0].code == "unresolved_xref"


def test_exception_hierarchy_and_document_diagnostics() -> None:
    """Verify AsciiDocError hierarchy and Document.diagnostics populated by parse()."""
    from asciidoctrine import (
        AsciiDocConfinementError,
        AsciiDocDiagnostic,
        AsciiDocError,
        AsciiDocSyntaxError,
        CircularIncludeError,
        FsLoader,
        PreprocessorError,
        parse,
    )

    assert issubclass(AsciiDocSyntaxError, AsciiDocError)
    assert issubclass(AsciiDocSyntaxError, ValueError)
    assert issubclass(AsciiDocConfinementError, AsciiDocError)
    assert issubclass(AsciiDocConfinementError, PermissionError)
    assert issubclass(PreprocessorError, AsciiDocError)
    assert issubclass(CircularIncludeError, PreprocessorError)

    loader = FsLoader(base_dir=".", confined=True)
    try:
        loader.resolve_path("../../outside.adoc")
        raise AssertionError("Expected AsciiDocConfinementError")
    except AsciiDocError as exc:
        assert isinstance(exc, AsciiDocConfinementError)

    doc = parse("* term:: desc\n\nSee <<missing>>.\n", strict=False)
    codes = [d.code for d in doc.diagnostics]
    assert "malformed_dlist_term" in codes
    assert "unresolved_xref" in codes
    assert all(isinstance(d, AsciiDocDiagnostic) for d in doc.diagnostics)


def test_preprocessor_and_legacy_delimiter_diagnostics_on_document(
    tmp_path: Any,
) -> None:
    """Preprocessor and legacy '--' warnings populate Document.diagnostics with accurate spans."""
    from asciidoctrine import FsLoader, parse_ast, parse_ast_file

    # 1. Missing include (strict=False) records missing-include with accurate line
    doc_missing = parse_ast(
        "= Doc\n\ninclude::does-not-exist.adoc[]\n",
        base_dir=tmp_path,
        strict=False,
    )
    missing_diags = [d for d in doc_missing.diagnostics if d.code == "missing-include"]
    assert len(missing_diags) == 1
    assert missing_diags[0].severity == "warning"
    assert missing_diags[0].line == 3
    assert missing_diags[0].target == "does-not-exist.adoc"

    # 2. Legacy '--' open block records deprecated-syntax in strict=True with accurate line + file
    adoc_file = tmp_path / "legacy.adoc"
    adoc_file.write_text("= Title\n\n--\nInside open block.\n--\n", encoding="utf-8")
    doc_legacy = parse_ast_file(
        adoc_file,
        loader=FsLoader(base_dir=tmp_path, confined=True),
        strict=True,
    )
    dep_diags = [d for d in doc_legacy.diagnostics if d.code == "deprecated-syntax"]
    assert len(dep_diags) == 1
    assert dep_diags[0].severity == "warning"
    assert dep_diags[0].line == 3
    assert dep_diags[0].file is not None and dep_diags[0].file.endswith("legacy.adoc")

    # 3. Mismatched endif:: (strict=False) records unbalanced-conditional at line 3
    doc_cond = parse_ast(
        ":foo:\nifdef::foo[]\nendif::bar[]\n",
        strict=False,
    )
    cond_diags = [d for d in doc_cond.diagnostics if d.code == "unbalanced-conditional"]
    assert len(cond_diags) == 1
    assert cond_diags[0].line == 3

    # 4. Unbalanced block delimiters across an include:: record unbalanced-delimiters in strict=True
    part_open = tmp_path / "open_half.adoc"
    part_open.write_text("====\nOpened inside include\n", encoding="utf-8")
    part_close = tmp_path / "close_half.adoc"
    part_close.write_text("Closed inside include\n====\n", encoding="utf-8")
    doc_unbal = parse_ast(
        "= Doc\n\ninclude::open_half.adoc[]\ninclude::close_half.adoc[]\n",
        base_dir=tmp_path,
        strict=True,
    )
    unbal_diags = [
        d for d in doc_unbal.diagnostics if d.code == "unbalanced-delimiters"
    ]
    assert len(unbal_diags) == 2
    assert unbal_diags[0].line == 3
    assert unbal_diags[1].line == 4


def test_emit_warnings_false_suppresses_preprocessor_warnings(tmp_path: Any) -> None:
    """emit_warnings=False records structured diagnostics without emitting PreprocessorWarning."""
    import warnings

    from asciidoctrine import PreprocessorWarning, parse_ast, scan_includes

    source = "= Doc\n\ninclude::does-not-exist.adoc[]\n"

    with warnings.catch_warnings(record=True) as caught_quiet:
        warnings.simplefilter("always")
        doc_quiet = parse_ast(
            source, base_dir=tmp_path, strict=False, emit_warnings=False
        )
    assert [
        w for w in caught_quiet if issubclass(w.category, PreprocessorWarning)
    ] == []
    assert [d.code for d in doc_quiet.diagnostics] == ["missing-include"]
    assert doc_quiet.diagnostics[0].line == 3

    with warnings.catch_warnings(record=True) as caught_scan:
        warnings.simplefilter("always")
        scan_result = scan_includes(source, base_dir=tmp_path)
    assert [w for w in caught_scan if issubclass(w.category, PreprocessorWarning)] == []
    assert [d.code for d in scan_result.diagnostics] == ["missing-include"]

    with warnings.catch_warnings(record=True) as caught_loud:
        warnings.simplefilter("always")
        doc_loud = parse_ast(source, base_dir=tmp_path, strict=False)
    assert (
        len([w for w in caught_loud if issubclass(w.category, PreprocessorWarning)])
        == 1
    )
    assert [d.code for d in doc_loud.diagnostics] == ["missing-include"]
