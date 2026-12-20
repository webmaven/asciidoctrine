from pathlib import Path

import pytest

from asciidoctrine import parse_ast, parse_ast_file, parse_file
from asciidoctrine.loader import FsLoader

pytestmark = pytest.mark.integration


def test_parse_ast_attaches_base_dir_without_loader(tmp_path: Path):
    doc = parse_ast("Hello World\n", base_dir=str(tmp_path))
    assert doc.base_dir == str(tmp_path.resolve())
    assert not hasattr(doc, "loader")


def test_parse_ast_accepts_pathlike_base_dir(tmp_path: Path):
    inc = tmp_path / "inc.adoc"
    inc.write_text("Included line.\n", encoding="utf-8")
    doc = parse_ast("include::inc.adoc[]\n", base_dir=tmp_path)
    assert doc.base_dir == str(tmp_path.resolve())
    assert doc.is_preprocessed is True
    assert doc.blocks[0].inlines[0].value == "Included line."


def test_parse_ast_default_base_dir_without_loader():
    doc = parse_ast("Hello World\n")
    assert doc.base_dir == str(Path.cwd().resolve())
    assert not hasattr(doc, "loader")


def test_parse_ast_file_and_parse_file(tmp_path: Path):
    inc_dir = tmp_path / "includes"
    inc_dir.mkdir()
    (inc_dir / "part.adoc").write_text("From {who}.\n", encoding="utf-8")

    doc_file = tmp_path / "guide.adoc"
    doc_file.write_text(
        "= Guide\n:who: World\n\n:body-attr: hi\n\ninclude::includes/part.adoc[]\n",
        encoding="utf-8",
    )

    ast_doc = parse_ast_file(doc_file)
    assert ast_doc.base_dir == str(tmp_path.resolve())
    assert ast_doc.location is not None
    assert ast_doc.location.file == str(doc_file)
    assert isinstance(ast_doc.attributes.get("who"), list)
    assert any(b.name == "attribute_entry" for b in ast_doc.blocks)

    resolved_doc = parse_file(str(doc_file))
    assert resolved_doc.header is not None
    assert resolved_doc.attributes.get("who") == "World"
    assert any(b.name == "attributes" for b in resolved_doc.blocks)
    assert not any(b.name == "attribute_entry" for b in resolved_doc.blocks)
    para = next(b for b in resolved_doc.blocks if b.name == "paragraph")
    assert para.inlines[0].value == "From World."

    # Explicit PathLike base_dir overrides file_path.parent
    alt_base = tmp_path / "alt"
    alt_base.mkdir()
    (alt_base / "part.adoc").write_text("Alt {who}.\n", encoding="utf-8")
    other_file = tmp_path / "other.adoc"
    other_file.write_text(":who: Mars\n\ninclude::part.adoc[]\n", encoding="utf-8")
    resolved_override = parse_file(
        other_file, base_dir=alt_base, current_file_id="custom.adoc"
    )
    assert resolved_override.base_dir == str(alt_base.resolve())
    override_para = next(b for b in resolved_override.blocks if b.name == "paragraph")
    assert override_para.inlines[0].value == "Alt Mars."


# ---------------------------------------------------------------------------
# Phase 1 Task 1.2: lark_parser.py coverage hardening
# ---------------------------------------------------------------------------


def test_lark_parser_syntax_errors_and_unclosed_footnote():
    from asciidoctrine import errors as err_mod
    from asciidoctrine.errors import AsciiDocSyntaxError

    # 1. _check_unclosed_inline_footnote handles nested brackets and malformed footnotes
    with pytest.raises(AsciiDocSyntaxError, match="Unclosed inline footnote"):
        err_mod._check_unclosed_inline_footnote(
            "See footnote:[outer [inner] unclosed\n",
            {1: ("<root>", 1)},
            RuntimeError("orig"),
        )
    # Closed footnote followed by no raise
    err_mod._check_unclosed_inline_footnote(
        "See footnote:[closed [ok]] fine\n",
        {1: ("<root>", 1)},
        RuntimeError("orig"),
    )

    # 2. _format_expected_terminals when only __ANON_ tokens exist
    class FakeExc:
        expected = {"__ANON_0", "__ANON_1"}

    assert err_mod._format_expected_terminals(FakeExc()) == ""


def test_parse_inlines_empty_and_raw_inline_edge_cases():
    from lark import Discard, Token

    from asciidoctrine import lark_parser as lp
    from asciidoctrine.nodes import Span, Text, Title
    from asciidoctrine.transformers import AsciiDocTransformer

    assert lp.parse_inlines("") == []

    tr = AsciiDocTransformer()
    assert tr._parse_raw_inline_token(Token("RAW_LINE", "")) == []
    assert tr._WS(Token("_WS", " ")) is Discard
    assert tr._NEWLINE(Token("_NEWLINE", "\n")) is Discard

    # block_title with non-Text second child & direct Span second child
    span_child = Span("strong", "constrained", [Text("B")])
    res_list = tr.block_title(
        None,
        [
            Token("BLOCK_TITLE_LEAD", ".A", line=1, column=1, end_line=1, end_column=3),
            [span_child],
        ],
    )
    assert isinstance(res_list, Title)
    assert isinstance(res_list.inlines[0], Text) and res_list.inlines[0].value == "A"

    res_single = tr.block_title(
        None,
        [
            Token("BLOCK_TITLE_LEAD", ".Z", line=2, column=1, end_line=2, end_column=3),
            span_child,
        ],
    )
    assert isinstance(res_single, Title)
    assert len(res_single.inlines) == 2

    # _parse_raw_inline_token when transform returns single Node vs other
    from asciidoctrine.transformers import AsciiDocTransformer

    tr_single = AsciiDocTransformer()
    tr_single.transform = lambda tree: Title([Text("x")])  # type: ignore[method-assign]
    out_single = tr_single._parse_raw_inline_token(
        Token("RAW_LINE", "*bold*", line=1, column=1, end_line=1, end_column=7)
    )
    assert len(out_single) == 1 and isinstance(out_single[0], Title)

    tr_other = AsciiDocTransformer()
    tr_other.transform = lambda tree: "unexpected"  # type: ignore[method-assign]
    assert tr_other._parse_raw_inline_token(Token("RAW_LINE", "*bold*")) == []


def test_header_multiple_authors_and_negated_attribute_entry():
    doc = parse_ast(
        "= Doc Title\nAlice <a@example.com>; Bob <b@example.com>\n\n:foo: bar\n:!foo:\n"
    )
    assert doc.header is not None
    assert len(doc.header.authors) == 2
    assert "foo" not in doc.attributes


def test_attributed_block_variants_roles_styles_options_cols_and_macros():
    from asciidoctrine.errors import AsciiDocSyntaxError
    from asciidoctrine.nodes import (
        DiscreteHeading,
        Listing,
        Paragraph,
        Section,
        Sidebar,
        Stem,
        Table,
    )

    # Multiple roles stacked + fallback styles on Listing/Paragraph + generic block macro
    src = (
        "[.first]\n"
        "[.second]\n"
        "Styled para.\n\n"
        "[discrete]\n"
        "Paragraph with discrete style.\n\n"
        "[NOTE]\n"
        "----\n"
        "noted listing\n"
        "----\n\n"
        "[verse]\n"
        "----\n"
        "versed listing\n"
        "----\n\n"
        "[quote]\n"
        "----\n"
        "quoted listing\n"
        "----\n\n"
        "[sidebar]\n"
        "----\n"
        "sidebar listing\n"
        "----\n\n"
        "[stem]\n"
        "----\n"
        "stem listing\n"
        "----\n\n"
        "custom::my-target[a=1]\n"
    )
    doc = parse_ast(src)
    assert doc.blocks[0].attributes["role"] == "first second"
    assert doc.blocks[1].attributes["style"] == "discrete"
    assert (
        isinstance(doc.blocks[2], Listing)
        and doc.blocks[2].attributes["style"] == "NOTE"
    )
    assert (
        isinstance(doc.blocks[3], Listing)
        and doc.blocks[3].attributes["style"] == "verse"
    )
    assert (
        isinstance(doc.blocks[4], Listing)
        and doc.blocks[4].attributes["style"] == "quote"
    )
    assert (
        isinstance(doc.blocks[5], Listing)
        and doc.blocks[5].attributes["style"] == "sidebar"
    )
    assert (
        isinstance(doc.blocks[6], Listing)
        and doc.blocks[6].attributes["style"] == "stem"
    )
    assert doc.blocks[7].name == "custom"
    assert doc.blocks[7].attributes["target"] == "my-target"

    # [cols=...] invalid patterns, Text node, list[Node], and bad absolute-level
    doc_cols_star = parse_ast('[cols="bad*"]\n|===\n| a\n|===\n')
    assert isinstance(doc_cols_star.blocks[0], Table)

    doc_cols = parse_ast(
        '[cols="notanint"]\n|===\n| b\n|===\n\n'
        '[options="reversed,compact"]\n. first\n\n'
        "[absolute-level=2]\nPlain para.\n"
    )
    assert isinstance(doc_cols.blocks[0], Table)
    assert doc_cols.blocks[1].attributes["options"] == "compact"
    assert doc_cols.blocks[2].attributes["absolute-level"] == "2"

    with pytest.raises(AsciiDocSyntaxError, match="Invalid absolute-level"):
        parse_ast("[absolute-level=bad]\n== Sec\n", strict=True)
    doc_lenient = parse_ast("[absolute-level=bad]\n== Sec\n", strict=False)
    assert isinstance(doc_lenient.blocks[0], Section)

    # [discrete] on Section -> DiscreteHeading, and [stem] with non-list stem attribute
    from asciidoctrine.transformers import AsciiDocTransformer

    tr = AsciiDocTransformer()
    tr.attributes["stem"] = "not-a-list"  # type: ignore[assignment]
    sec = Section(level=1, title=None)
    from asciidoctrine.nodes import Text, Title

    sec.title = Title([Text("Float Sec")])
    dh = tr.attributed_block(None, [{"style": "float"}, sec])
    assert isinstance(dh, DiscreteHeading)

    para = Paragraph(inlines=[Text("x+y")])
    stem_blk = tr.attributed_block(None, [{"style": "stem"}, para])
    assert isinstance(stem_blk, Stem) and stem_blk.variant == "asciimath"

    # Non-paragraph/example/open sidebar keeps Sidebar wrap for Open too; list options in attributed_block
    from asciidoctrine.nodes import Collapsible, Example

    ex = Example(blocks=[Paragraph(inlines=[Text("inside")])])
    col = tr.attributed_block(None, [{"options": [Text("collapsible")]}, ex])
    assert isinstance(col, Collapsible)

    # Sidebar on Open/Example retains attributes
    ex2 = Example(blocks=[Paragraph(inlines=[Text("ex")])])
    sb = tr.attributed_block(None, [{"style": "sidebar"}, ex2])
    assert isinstance(sb, Sidebar)

    # List/Text cols directly on Table
    tbl = Table()
    tbl.attributes["cols"] = [Text("2*")]
    tr.attributed_block(None, [{"cols": [Text("2*")]}, Table()])
    tr.attributed_block(None, [{"cols": Text("bad")}, Table()])

    # Malformed shorthands / multiple options in attribute_list
    from lark import Token

    attrs_edge = tr.attribute_list(
        None, [Token("attribute_content", "#,.,%opt1,%opt2")]
    )
    assert attrs_edge["options"] == "opt1,opt2"


def test_syntax_auditor_malformed_macro_footnote_and_cell_spec():
    from asciidoctrine.auditor import ASTSyntaxAuditor
    from asciidoctrine.errors import AsciiDocSyntaxError
    from asciidoctrine.nodes import (
        Document,
        Paragraph,
        SourceSpan,
        Table,
        TableCell,
        TableRow,
        Text,
    )

    # Malformed block macro without brackets
    with pytest.raises(AsciiDocSyntaxError, match="Malformed block macro"):
        parse_ast("image::missing_brackets.png\n", strict=True)

    # Direct ASTSyntaxAuditor checks for unclosed footnote and malformed table cell specs
    para = Paragraph(inlines=[Text("See footnote:[unclosed")])
    para.location = SourceSpan(1, 1, 1, 22)
    aud = ASTSyntaxAuditor(["See footnote:[unclosed"])
    with pytest.raises(AsciiDocSyntaxError, match="Unclosed inline footnote"):
        aud.visit(Document(blocks=[para]))

    for bad_cell_line in ("|1..2+ x", "|2. x", "|2 x"):
        cell = TableCell(blocks=[Paragraph(inlines=[Text("x")])])
        cell.location = SourceSpan(1, 1, 1, len(bad_cell_line))
        tbl = Table(rows=[TableRow(cells=[cell])])
        aud_tbl = ASTSyntaxAuditor([bad_cell_line])
        with pytest.raises(AsciiDocSyntaxError, match="Malformed table cell specifier"):
            aud_tbl.visit(Document(blocks=[tbl]))


def test_resolve_list_continuations_edge_cases():
    from asciidoctrine.list_continuations import resolve_list_continuations
    from asciidoctrine.nodes import (
        DescriptionList,
        DescriptionListItem,
        List,
        ListItem,
        Paragraph,
        Text,
    )

    # Consecutive DescriptionLists merge
    dl1 = DescriptionList(
        items=[DescriptionListItem(terms=[Paragraph(inlines=[Text("T1")])])]
    )
    dl2 = DescriptionList(
        items=[DescriptionListItem(terms=[Paragraph(inlines=[Text("T2")])])]
    )
    merged = resolve_list_continuations([dl1, dl2])
    assert len(merged) == 1 and len(merged[0].items) == 2

    # Continuation '+' when last_active_item starts None (recovered from deepest resolved[-1])
    lst = List(variant="unordered", marker="*", items=[ListItem("*", [Text("Item 1")])])
    plus = Paragraph(inlines=[Text("+")])
    cont = Paragraph(inlines=[Text("Attached")])
    # Pass standalone item branch too
    res = resolve_list_continuations([lst, plus, cont])
    assert len(res) == 1 and len(res[0].items[0].blocks) == 1

    standalone_li = ListItem("*", [Text("Solo")])
    res_solo = resolve_list_continuations([standalone_li])
    assert len(res_solo) == 1


def test_earley_helpers_and_cache_fallback(monkeypatch, tmp_path):
    from lark.grammar import NonTerminal, Rule

    from asciidoctrine import earley_optimizer as eo
    from asciidoctrine import lark_parser as lp
    from asciidoctrine.earley_optimizer import Item

    # _get_cache_dir fallback on OSError
    monkeypatch.setattr(lp.platformdirs, "user_cache_dir", lambda _name: str(tmp_path))

    def fail_touch(*_a, **_kw):
        raise OSError("read-only")

    monkeypatch.setattr(lp.Path, "touch", fail_touch)
    assert lp._get_cache_dir() == lp.Path(lp.tempfile.gettempdir())

    # _FastItem.__eq__ paths
    r = Rule(NonTerminal("s"), [])
    ns = eo._EarleyState(1, r, 0, set(), {NonTerminal("s")}, {}, [0])
    fi1 = object.__new__(eo._FastItem)
    fi1._state = ns
    fi1.s = ns.s
    fi1.start = 0
    fi1.rule = r
    fi1._key = ns.sid_shifted | 0
    fi2 = object.__new__(eo._FastItem)
    fi2._state = ns
    fi2.s = ns.s
    fi2.start = 0
    fi2.rule = r
    fi2._key = ns.sid_shifted | 0
    assert fi1 == fi1
    assert fi1 == fi2
    assert fi1 == Item(r, 0, 0)
    assert (fi1 == "not-an-item") is False

    # regex_first_chars paths
    assert eo.regex_first_chars(r"[") is None
    assert eo.regex_first_chars(r"\d+") == frozenset("0123456789")
    assert eo.regex_first_chars(r"\s") is not None
    assert eo.regex_first_chars(r"\w") is None
    assert eo.regex_first_chars(r"[\x00-\xff]") is None
    assert eo.regex_first_chars(r"a", eo.re.IGNORECASE) == frozenset({"a", "A"})
    assert eo.regex_first_chars(r"(a|b)?c") is not None
    assert eo.regex_first_chars(r"a*") is None

    # _check_earley_capabilities / optimize_earley_parser defensive branches
    class BadParser:
        pass

    assert "missing" in (eo._check_earley_capabilities(BadParser()) or "")

    class BadSig:
        predict_and_complete = 123
        _parse = None
        predictions = {}
        TERMINALS = set()
        NON_TERMINALS = set()
        SymbolNode = object

    assert "cannot inspect" in (eo._check_earley_capabilities(BadSig()) or "")

    class BadSymNode:
        def predict_and_complete(self, a, b, c, d, e):
            pass

        _parse = None
        predictions = {}
        TERMINALS = set()
        NON_TERMINALS = set()
        SymbolNode = object

    assert "SymbolNode missing" in (eo._check_earley_capabilities(BadSymNode()) or "")

    class FakeLark:
        parser = None

    eo.optimize_earley_parser(FakeLark())  # type: ignore[arg-type]

    # optimize_earley_parser defensive check: already-optimized parser is a no-op
    doc_parser = lp._get_document_parser()
    eo.optimize_earley_parser(doc_parser)
    lp.clear_caches()


def test_lark_parser_remaining_branches(monkeypatch):
    from lark.exceptions import VisitError
    from lark.grammar import NonTerminal, Rule

    from asciidoctrine import earley_optimizer as eo
    from asciidoctrine import grammar as gr
    from asciidoctrine import lark_parser as lp
    from asciidoctrine.auditor import ASTSyntaxAuditor
    from asciidoctrine.errors import AsciiDocSyntaxError
    from asciidoctrine.list_continuations import resolve_list_continuations
    from asciidoctrine.loader import MemoryLoader
    from asciidoctrine.nodes import (
        Admonition,
        Collapsible,
        Document,
        Example,
        ListItem,
        Paragraph,
        Text,
    )
    from asciidoctrine.transformers import AsciiDocTransformer

    tr = AsciiDocTransformer()
    # Line 727: [note] on Example -> Admonition
    adm = tr.attributed_block(
        None, [{"style": "note"}, Example(blocks=[Paragraph(inlines=[Text("x")])])]
    )
    assert isinstance(adm, Admonition) and adm.variant == "note"

    # Line 944: list options containing plain strings
    col = tr.attributed_block(
        None,
        [
            {"options": ["collapsible"]},
            Example(blocks=[Paragraph(inlines=[Text("c")])]),
        ],
    )
    assert isinstance(col, Collapsible)

    # Lines 1067-1068: string child in attribute_list
    assert tr.attribute_list(None, ["role=lead"])["role"] == "lead"

    # Lines 1366-1367: malformed block macro without brackets caught by ASTSyntaxAuditor
    with pytest.raises(AsciiDocSyntaxError, match="Malformed block macro"):
        ASTSyntaxAuditor(["foo::bar"]).visit(
            Document(blocks=[Paragraph(inlines=[Text("foo::bar")])])
        )

    # regex_first_chars additional branches: empty branch & category inside class
    assert eo.regex_first_chars(r"(?:|a)b") == frozenset({"a", "b"})
    assert eo.regex_first_chars(r"^a") == frozenset({"a"})
    assert eo.regex_first_chars(r"[\d]") == frozenset("0123456789")
    assert eo.regex_first_chars(r"[\w]") is None

    # Standalone Item fallback in resolve_list_continuations
    solo = ListItem("*", [Text("Solo")])
    assert len(resolve_list_continuations([solo])) == 1

    # Line 1746: validate_custom_scheme invalid characters
    with pytest.raises(ValueError, match="invalid characters"):
        gr.validate_custom_scheme("ab_cd")

    # Line 1883: syntax error inside an included file includes filename in message
    loader = MemoryLoader({"bad_inc.adoc": "footnote:[unclosed"})

    with pytest.raises(AsciiDocSyntaxError, match="Unclosed inline footnote"):
        parse_ast(
            "include::bad_inc.adoc[]\n",
            loader=loader,
            base_dir=".",
        )

    # Lines 2146-2148: _EarleyState with unseen origin nonterminal
    lhs = NonTerminal("unseen_lhs")
    rhs = NonTerminal("seen_rhs")
    st = eo._EarleyState(1, Rule(lhs, [rhs]), 0, set(), {lhs, rhs}, {}, [0])
    assert st.origin_sid == 2

    # Lines 2967-2976: parse_inlines VisitError & single-Node / other return paths
    monkeypatch.setattr(
        AsciiDocTransformer,
        "transform",
        lambda _self, _tree: Text("single-node"),
    )
    single_res = lp.parse_inlines("*bold*")
    assert len(single_res) == 1 and isinstance(single_res[0], Text)

    monkeypatch.setattr(
        AsciiDocTransformer,
        "transform",
        lambda _self, _tree: "not-a-node",
    )
    assert lp.parse_inlines("*bold*") == []

    def raise_visit_err(_self, _tree):
        raise VisitError("r", None, AsciiDocSyntaxError("boom", line=1, column=1))

    monkeypatch.setattr(AsciiDocTransformer, "transform", raise_visit_err)
    with pytest.raises(AsciiDocSyntaxError, match="boom"):
        lp.parse_inlines("*bold*")


def test_parse_file_and_parse_ast_file_with_memory_and_confined_fs_loader(
    tmp_path: Path,
):
    from asciidoctrine import AsciiDocConfinementError, WorkspaceCatalog
    from asciidoctrine.loader import MemoryLoader

    mem_loader = MemoryLoader(
        {
            "sub/doc.adoc": "= Sub Doc\n:who: Memory\n\ninclude::part.adoc[]\n\nSee <<doc.adoc#sec>>.\n",
            "sub/part.adoc": "[#sec]\n== Part\n\nHello {who}.\n",
            "sub/standalone.adoc": "= Standalone\n:who: World\n\n[#solo]\n== Solo\n\nHi {who}.\n",
        },
        base_dir="/workspace",
    )
    ast_mem = parse_ast_file("sub/doc.adoc", loader=mem_loader)
    assert ast_mem.base_dir == "/workspace/sub"
    assert ast_mem.location is not None
    assert ast_mem.location.file == "/workspace/sub/doc.adoc"
    assert ast_mem.is_preprocessed is True
    assert not hasattr(ast_mem, "loader")

    catalog = WorkspaceCatalog()
    resolved_mem = parse_file(
        "sub/doc.adoc",
        loader=mem_loader,
        catalog=catalog,
    )
    assert "doc.adoc#" in catalog.by_fqid
    assert "doc.adoc#sec" in catalog.by_fqid
    para = resolved_mem.blocks[0].blocks[0]
    assert para.plain_text == "Hello Memory."

    resolved_sub = parse_file(
        "sub/standalone.adoc",
        base_dir="/workspace",
        loader=mem_loader,
        catalog=catalog,
    )
    assert "sub/standalone.adoc#" in catalog.by_fqid
    assert "sub/standalone.adoc#solo" in catalog.by_fqid
    assert resolved_sub.blocks[0].blocks[0].plain_text == "Hi World."

    inside = tmp_path / "inside"
    inside.mkdir()
    outside = tmp_path / "outside.adoc"
    outside.write_text("= Outside\n\nSecret.\n", encoding="utf-8")

    fs_loader = FsLoader(base_dir=inside, confined=True)
    with pytest.raises(AsciiDocConfinementError):
        parse_ast_file("../outside.adoc", loader=fs_loader)
    with pytest.raises(AsciiDocConfinementError):
        parse_file(outside, loader=fs_loader)


def test_plain_prose_fast_path_skips_lark_and_might_contain_listings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """parse_ast() skips Lark for plain prose with exact span parity and exports might_contain_listings."""
    import asciidoctrine
    from asciidoctrine import lark_parser, might_contain_listings, parse_ast
    from asciidoctrine.transformers.document_transformer import is_plain_prose

    assert "might_contain_listings" in asciidoctrine.__all__
    assert might_contain_listings("Plain paragraph only.") is False
    assert might_contain_listings("----\nx = 1\n----\n") is True
    assert might_contain_listings("[source,python]\n----\npass\n----\n") is True
    assert might_contain_listings("include::snippet.adoc[]\n") is True
    assert might_contain_listings(">>> 1 + 1\n2\n") is True

    sample = "Line one.\nLine two.\n\nSecond paragraph."
    assert is_plain_prose(sample) is True
    assert is_plain_prose("Has *bold* markup.") is False
    assert is_plain_prose("1. Ordered item") is False
    assert is_plain_prose("== Heading") is False

    def _fail_parser(*args: object, **kwargs: object) -> object:
        raise AssertionError("Lark parser must not be invoked for plain prose")

    monkeypatch.setattr(lark_parser, "_get_document_parser", _fail_parser)
    doc = parse_ast(sample)
    assert len(doc.blocks) == 2
    assert doc.blocks[0].plain_text == "Line one.\nLine two."
    assert doc.blocks[0].location.start_line == 1
    assert doc.blocks[0].location.end_line == 2
    assert doc.blocks[0].location.end_col == len("Line two.")
    assert doc.blocks[1].plain_text == "Second paragraph."
    assert doc.blocks[1].location.start_line == 4
    assert doc.blocks[1].location.end_col == len("Second paragraph.")

    empty_doc = parse_ast("")
    assert empty_doc.blocks == []
