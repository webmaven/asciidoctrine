"""
Pure unit tests for ASTSyntaxAuditor and PermissiveSyntaxWarningAuditor.
"""

from __future__ import annotations

import warnings

import pytest

from asciidoctrine.auditor import ASTSyntaxAuditor, PermissiveSyntaxWarningAuditor
from asciidoctrine.errors import AsciiDocSyntaxError
from asciidoctrine.nodes import (
    DescriptionList,
    Node,
    Paragraph,
    SourceSpan,
    TableCell,
    Text,
)

pytestmark = pytest.mark.unit


def _loc(line: int, col: int = 1) -> SourceSpan:
    return SourceSpan(start_line=line, start_col=col, end_line=line, end_col=col)


class TestASTSyntaxAuditorOrigin:
    def test_get_origin_with_and_without_line_map(self) -> None:
        auditor = ASTSyntaxAuditor(
            ["a"],
            line_map={1: ("included.adoc", 42)},
        )
        assert auditor._get_origin(1) == ("included.adoc", 42)
        assert auditor._get_origin(5) == (None, 5)


class TestASTSyntaxAuditorDescriptionList:
    def test_bulleted_dlist_raises_with_origin_mapping(self) -> None:
        dl = DescriptionList()
        dl.location = _loc(1)
        auditor = ASTSyntaxAuditor(
            ["  * term:: definition"],
            line_map={1: ("sub.adoc", 10)},
        )
        with pytest.raises(AsciiDocSyntaxError) as exc_info:
            auditor.visit(dl)
        err = exc_info.value
        assert err.line == 10
        assert err.column == 3
        assert err.filepath == "sub.adoc"
        assert "Malformed description list term" in err.message

    def test_valid_dlist_and_missing_or_out_of_bounds_location_pass(self) -> None:
        auditor = ASTSyntaxAuditor(["term:: definition"])

        dl_ok = DescriptionList()
        dl_ok.location = _loc(1)
        auditor.visit(dl_ok)

        dl_no_loc = DescriptionList()
        auditor.visit(dl_no_loc)

        dl_oob = DescriptionList()
        dl_oob.location = _loc(99)
        auditor.visit(dl_oob)


class TestASTSyntaxAuditorParagraph:
    def test_paragraph_without_location_and_blank_lines_pass(self) -> None:
        para = Paragraph([Text("first line\n\nsecond line")])
        auditor = ASTSyntaxAuditor([])
        auditor.visit(para)

    @pytest.mark.parametrize(
        "text,expected_substr",
        [
            ("[source,python", "unbalanced brackets"),
            ("image::logo.png", "Malformed block macro 'image::'"),
            (":: missing term", "missing term"),
            ("::", "missing term"),
            (":::", "missing term"),
            ("::::", "missing term"),
            (";;", "missing term"),
            ("see [[unclosed", "Unclosed inline anchor"),
            ("text footnote:[unclosed", "Unclosed inline footnote"),
            ("text footnoteref:[id, unclosed", "Unclosed inline footnote"),
        ],
    )
    def test_malformed_paragraph_lines_raise(
        self, text: str, expected_substr: str
    ) -> None:
        para = Paragraph([Text(text)])
        para.location = _loc(2)
        auditor = ASTSyntaxAuditor(
            ["", text],
            line_map={2: ("doc.adoc", 12)},
        )
        with pytest.raises(AsciiDocSyntaxError) as exc_info:
            auditor.visit(para)
        err = exc_info.value
        assert expected_substr in err.message
        assert err.line == 12
        assert err.filepath == "doc.adoc"

    @pytest.mark.parametrize(
        "text",
        [
            "[source,python]",
            "[[valid_anchor]]",
            "https://example.com::path",
            "not a macro:: with spaces",
            "footnote:[valid [nested] note]",
            "footnoteref:[id, valid note]",
        ],
    )
    def test_valid_paragraph_lines_pass(self, text: str) -> None:
        para = Paragraph([Text(text)])
        para.location = _loc(1)
        auditor = ASTSyntaxAuditor([text])
        auditor.visit(para)


class TestASTSyntaxAuditorCell:
    @pytest.mark.parametrize(
        "line,spec",
        [
            ("|2..3 cell", "2..3"),
            ("|2. cell", "2."),
            ("|2 cell", "2"),
            ("|.2 cell", ".2"),
        ],
    )
    def test_invalid_table_cell_specifier_raises(self, line: str, spec: str) -> None:
        cell = TableCell()
        cell.location = _loc(1, col=1)
        auditor = ASTSyntaxAuditor([line], line_map={1: ("tbl.adoc", 7)})
        with pytest.raises(AsciiDocSyntaxError) as exc_info:
            auditor.visit(cell)
        err = exc_info.value
        assert f"Malformed table cell specifier '{spec}'" in err.message
        assert err.line == 7
        assert err.column == 2
        assert err.filepath == "tbl.adoc"

    @pytest.mark.parametrize(
        "line,col",
        [
            ("|===", 1),
            ("plain text", 1),
            ("| plain cell", 1),
            ("|2+^s spanned cell", 1),
            ("|*s styled cell", 1),
            ("|<a aligned cell", 1),
        ],
    )
    def test_valid_table_cell_specifiers_and_non_cells_pass(
        self, line: str, col: int
    ) -> None:
        cell = TableCell()
        cell.location = _loc(1, col=col)
        auditor = ASTSyntaxAuditor([line])
        auditor.visit(cell)

    def test_cell_missing_or_out_of_bounds_location_passes(self) -> None:
        auditor = ASTSyntaxAuditor(["|2 cell"])
        cell_no_loc = TableCell()
        auditor.visit(cell_no_loc)

        cell_oob = TableCell()
        cell_oob.location = _loc(5, col=1)
        auditor.visit(cell_oob)


class TestASTSyntaxAuditorGenericMacro:
    def test_macro_missing_brackets_raises(self) -> None:
        macro = Node()
        macro.name = "video"
        macro.is_macro = True
        macro.location = _loc(1)
        auditor = ASTSyntaxAuditor(
            ["  video::clip.mp4"],
            line_map={1: ("media.adoc", 3)},
        )
        with pytest.raises(AsciiDocSyntaxError) as exc_info:
            auditor.visit(macro)
        err = exc_info.value
        assert "Malformed block macro 'video::' (missing brackets)" in err.message
        assert err.line == 3
        assert err.column == 3
        assert err.filepath == "media.adoc"

    def test_macro_with_brackets_and_non_macro_pass(self) -> None:
        auditor = ASTSyntaxAuditor(["video::clip.mp4[]"])

        macro_ok = Node()
        macro_ok.name = "video"
        macro_ok.is_macro = True
        macro_ok.location = _loc(1)
        auditor.visit(macro_ok)

        plain = Node()
        plain.name = "custom"
        auditor.visit(plain)


class TestPermissiveSyntaxWarningAuditor:
    def test_bulleted_dlist_emits_syntax_warning_with_origin(self) -> None:
        dl = DescriptionList()
        dl.location = _loc(1)
        auditor = PermissiveSyntaxWarningAuditor(
            ["* item:: description"],
            line_map={1: ("inc.adoc", 19)},
        )
        auditor.visit(dl)
        assert len(auditor.diagnostics) == 1
        diag = auditor.diagnostics[0]
        assert diag.severity == "warning"
        assert diag.code == "malformed_dlist_term"
        assert diag.line == 19
        assert diag.file == "inc.adoc"
        assert "at line 19; parsed permissively" in diag.message

    def test_valid_dlist_and_missing_or_oob_location_emit_no_warning(self) -> None:
        auditor = PermissiveSyntaxWarningAuditor(["item:: description"])

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")

            dl_ok = DescriptionList()
            dl_ok.location = _loc(1)
            auditor.visit(dl_ok)

            dl_no_loc = DescriptionList()
            auditor.visit(dl_no_loc)

            dl_oob = DescriptionList()
            dl_oob.location = _loc(10)
            auditor.visit(dl_oob)

        assert caught == []
