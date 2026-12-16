"""
Unit tests for AsciiDocSerializerVisitor in asciidoctrine.

These tests call visitor methods directly on hand-built nodes so that
branch-level coverage doesn't depend on the full Lark parse pipeline.
"""

import pytest

from asciidoctrine.nodes import (
    Admonition,
    Break,
    Button,
    Callout,
    Comment,
    DescriptionList,
    DescriptionListItem,
    DescriptionListTerm,
    Document,
    Example,
    Image,
    InlinePassthrough,
    InlineStem,
    Kbd,
    Listing,
    ListItem,
    Literal,
    Menu,
    Node,
    Open,
    Paragraph,
    Quote,
    Ref,
    Section,
    Sidebar,
    Span,
    Table,
    TableCell,
    TableRow,
    Text,
)
from asciidoctrine.nodes import List as ASTList
from asciidoctrine.serializer import AsciiDocSerializerVisitor, serialize_to_asciidoc

pytestmark = pytest.mark.unit


def _ser(node: Node) -> str:
    """Helper: serialize a single node and return its string."""
    v = AsciiDocSerializerVisitor()
    v.visit(node)
    return v.stream.getvalue()


# ---------------------------------------------------------------------------
# write — CRLF line-ending translation
# ---------------------------------------------------------------------------


def test_write_crlf_translation():
    v = AsciiDocSerializerVisitor()
    v.line_ending = "\r\n"
    v.write("line one\nline two\n")
    assert v.stream.getvalue() == "line one\r\nline two\r\n"


# ---------------------------------------------------------------------------
# serialize — no-trailing-newline stripping
# ---------------------------------------------------------------------------


def test_serialize_strips_trailing_lf_when_no_trailing_newline():
    doc = Document(blocks=[Paragraph(inlines=[Text("hello")])])
    doc.had_trailing_newline = False
    doc.line_ending = "\n"
    result = serialize_to_asciidoc(doc)
    assert not result.endswith("\n")
    assert "hello" in result


def test_serialize_strips_trailing_crlf_when_no_trailing_newline():
    doc = Document(blocks=[Paragraph(inlines=[Text("hello")])])
    doc.had_trailing_newline = False
    doc.line_ending = "\r\n"
    result = serialize_to_asciidoc(doc)
    assert not result.endswith("\r\n")


# ---------------------------------------------------------------------------
# write_block_metadata — title-from-attribute, bool attrs, quoted values
# ---------------------------------------------------------------------------


def test_write_block_metadata_title_from_attribute():
    v = AsciiDocSerializerVisitor()
    node = Paragraph(inlines=[Text("body")])
    node.attributes["title"] = "My Title"
    v.write_block_metadata(node)
    assert ".My Title\n" in v.stream.getvalue()


def test_write_block_metadata_bool_true_attribute():
    """A True bool attribute must be serialized as just the key (no value)."""
    v = AsciiDocSerializerVisitor()
    node = Paragraph(inlines=[Text("body")])
    node.attributes["autoplay"] = True
    v.write_block_metadata(node)
    out = v.stream.getvalue()
    assert "autoplay" in out
    # Must NOT include '=True'
    assert "=True" not in out


def test_write_block_metadata_quoted_value_with_space():
    """Attribute values containing spaces must be quoted."""
    v = AsciiDocSerializerVisitor()
    node = Paragraph(inlines=[Text("body")])
    node.attributes["cols"] = "1 2 3"
    v.write_block_metadata(node)
    assert '"1 2 3"' in v.stream.getvalue()


def test_write_block_metadata_quoted_value_with_comma():
    v = AsciiDocSerializerVisitor()
    node = Paragraph(inlines=[Text("body")])
    node.attributes["cols"] = "1,2"
    v.write_block_metadata(node)
    assert '"1,2"' in v.stream.getvalue()


def test_write_block_metadata_style_with_language():
    v = AsciiDocSerializerVisitor()
    node = Listing(inlines=[Text("code")], attributes={})
    node.attributes["style"] = "source"
    node.attributes["language"] = "python"
    v.write_block_metadata(node)
    out = v.stream.getvalue()
    assert "source" in out
    assert "python" in out


# ---------------------------------------------------------------------------
# visit_header — authors, revision, bool/None/value attrs
# ---------------------------------------------------------------------------


def test_visit_header_with_authors_and_revision():
    from asciidoctrine.nodes import Author, Header, Revision

    header = Header()
    header.authors = [Author([Text("Jane Doe")])]
    header.revision = Revision([Text("v2.0, 2026-01-01")])
    header.attributes = {"toc": True, "stem": None, "backend": "html5"}

    out = _ser(header)
    assert "Jane Doe\n" in out
    assert "v2.0, 2026-01-01\n" in out
    # bool True → `:toc:\n`
    assert ":toc:\n" in out
    # None value → skipped (not written)
    assert ":stem:" not in out
    # regular value → `:backend: html5\n`
    assert ":backend: html5\n" in out


def test_visit_header_delegates_author_and_revision():
    from asciidoctrine.nodes import Author, Header, Revision, Span

    header = Header()
    header.authors = [
        Author([Text("Alice "), Span("strong", [Text("A.")])]),
        Author([Text("Bob")]),
    ]
    header.revision = Revision([Text("v1.0 "), Span("emphasis", [Text("draft")])])
    out = _ser(header)
    assert "Alice *A.*; Bob\n" in out
    assert "v1.0 _draft_\n" in out


def test_visit_header_no_authors_no_revision():
    from asciidoctrine.nodes import Header

    header = Header()
    header.attributes = {}
    out = _ser(header)
    assert out == ""


# ---------------------------------------------------------------------------
# visit_listing — code with and without trailing newline
# ---------------------------------------------------------------------------


def test_visit_listing_code_no_trailing_newline():
    listing = Listing(inlines=[Text("print('hi')")], attributes={})
    listing.attributes["style"] = "source"
    out = _ser(listing)
    # Serializer uses `.code` property; if inlines, code may come from inlines
    # The important thing: delimiter appears twice and content is present
    assert "----" in out


def test_visit_listing_with_explicit_code():
    """Direct `.code` attribute path."""
    v = AsciiDocSerializerVisitor()
    node = Node()
    node.name = "listing"
    node.attributes = {}
    node.title = None
    # Simulate .code without trailing newline
    node.code = "some code"
    node.delimiter = "----"
    v.visit_listing(node)
    out = v.stream.getvalue()
    assert "----\nsome code\n----\n" == out


def test_visit_listing_code_with_trailing_newline():
    v = AsciiDocSerializerVisitor()
    node = Node()
    node.name = "listing"
    node.attributes = {}
    node.title = None
    node.code = "some code\n"
    node.delimiter = "----"
    v.visit_listing(node)
    out = v.stream.getvalue()
    assert out == "----\nsome code\n----\n"


# ---------------------------------------------------------------------------
# visit_literal — indented form
# ---------------------------------------------------------------------------


def test_visit_literal_indented_form():
    v = AsciiDocSerializerVisitor()
    node = Node()
    node.name = "literal"
    node.attributes = {}
    node.title = None
    node.form = "indented"
    node.code = "line one\nline two"
    v.visit_literal(node)
    out = v.stream.getvalue()
    assert " line one\n" in out
    assert " line two\n" in out


def test_visit_literal_delimited_no_trailing_newline():
    v = AsciiDocSerializerVisitor()
    node = Node()
    node.name = "literal"
    node.attributes = {}
    node.title = None
    node.form = "delimited"
    node.code = "literal content"  # no trailing newline
    node.delimiter = "...."
    v.visit_literal(node)
    out = v.stream.getvalue()
    assert out == "....\nliteral content\n....\n"


# ---------------------------------------------------------------------------
# visit_span — unrecognized variant fallback
# ---------------------------------------------------------------------------


def test_visit_span_unrecognized_variant_fallback():
    span = Span(variant="mark", inlines=[Text("highlighted")])
    out = _ser(span)
    # 'mark' is not in markup_map → falls through to generic inline dump
    assert "highlighted" in out


def test_visit_span_double_quoted():
    span = Span(variant="double", inlines=[Text("quoted")])
    out = _ser(span)
    assert "quoted" in out


def test_visit_span_unconstrained_strong():
    span = Span(variant="strong", form="unconstrained", inlines=[Text("bold")])
    out = _ser(span)
    assert out == "**bold**"


# ---------------------------------------------------------------------------
# visit_ref — all branches
# ---------------------------------------------------------------------------


def test_visit_ref_link_bare_role():
    ref = Ref(variant="link", target="https://example.com", inlines=[Text("example")])
    ref.attributes["role"] = "bare"
    out = _ser(ref)
    assert out == "https://example.com"


def test_visit_ref_link_bare_mailto():
    ref = Ref(variant="link", target="mailto:user@example.com", inlines=[Text("user")])
    ref.attributes["role"] = "bare"
    out = _ser(ref)
    assert out == "user@example.com"


def test_visit_ref_link_uri_no_inlines():
    """URI with no inlines and no attrs → write target directly."""
    ref = Ref(variant="link", target="https://example.com", inlines=[])
    out = _ser(ref)
    assert out == "https://example.com"


def test_visit_ref_link_non_uri_target():
    """Non-URI target (relative path) → prefix with 'link:'."""
    ref = Ref(variant="link", target="./docs/guide.html", inlines=[Text("Guide")])
    out = _ser(ref)
    assert out.startswith("link:./docs/guide.html[")
    assert "Guide" in out


def test_visit_ref_link_with_window_blank():
    ref = Ref(variant="link", target="https://example.com", inlines=[Text("Visit")])
    ref.attributes["window"] = "_blank"
    out = _ser(ref)
    assert "^" in out
    assert "Visit" in out


def test_visit_ref_xref_with_label():
    ref = Ref(variant="xref", target="section-id", inlines=[Text("Section")])
    out = _ser(ref)
    assert out == "<<section-id, Section>>"


def test_visit_ref_xref_no_label():
    ref = Ref(variant="xref", target="section-id", inlines=[])
    out = _ser(ref)
    assert out == "<<section-id>>"


def test_visit_ref_footnote_no_target():
    ref = Ref(variant="footnote", target="", inlines=[Text("Footnote text")])
    out = _ser(ref)
    assert out == "footnote:[Footnote text]"


def test_visit_ref_footnote_with_target_and_label():
    ref = Ref(variant="footnote", target="fn-1", inlines=[Text("Named footnote")])
    out = _ser(ref)
    assert out.startswith("footnoteref:[fn-1")
    assert "Named footnote" in out


def test_visit_ref_footnote_with_target_no_label():
    ref = Ref(variant="footnote", target="fn-1", inlines=[])
    out = _ser(ref)
    assert out == "footnoteref:[fn-1]"


# ---------------------------------------------------------------------------
# visit_image — block form
# ---------------------------------------------------------------------------


def test_visit_image_block_form():
    img = Image(target="diagram.png", alt="A diagram", type="block")
    out = _ser(img)
    assert out == "image::diagram.png[A diagram]\n"


def test_visit_image_inline_form():
    img = Image(target="icon.png", alt="icon", type="inline")
    out = _ser(img)
    assert out == "image:icon.png[icon]"


# ---------------------------------------------------------------------------
# visit_audio / visit_video
# ---------------------------------------------------------------------------


def test_visit_audio():
    node = Node()
    node.name = "audio"
    node.target = "speech.mp3"
    v = AsciiDocSerializerVisitor()
    v.visit_audio(node)
    assert v.stream.getvalue() == "audio::speech.mp3[]\n"


def test_visit_video():
    node = Node()
    node.name = "video"
    node.target = "clip.mp4"
    v = AsciiDocSerializerVisitor()
    v.visit_video(node)
    assert v.stream.getvalue() == "video::clip.mp4[]\n"


# ---------------------------------------------------------------------------
# visit_kbd / visit_button / visit_menu
# ---------------------------------------------------------------------------


def test_visit_kbd():
    kbd = Kbd(["Ctrl", "Shift", "T"])
    out = _ser(kbd)
    assert out == "kbd:[Ctrl+Shift+T]"


def test_visit_button():
    btn = Button("Save")
    out = _ser(btn)
    assert out == "btn:[Save]"


def test_visit_menu_with_items():
    menu = Menu("File", ["New", "Project"])
    out = _ser(menu)
    assert out == "menu:File[New > Project]"


def test_visit_menu_no_items():
    menu = Menu("Help", [])
    out = _ser(menu)
    assert out == "menu:Help[]"


# ---------------------------------------------------------------------------
# visit_callout
# ---------------------------------------------------------------------------


def test_visit_callout():
    co = Callout(number=3)
    out = _ser(co)
    assert out == "<3>"


# ---------------------------------------------------------------------------
# visit_stem — block form
# ---------------------------------------------------------------------------


def test_visit_stem_block_form():
    v = AsciiDocSerializerVisitor()
    node = Node()
    node.name = "stem"
    node.type = "block"
    node.variant = "latexmath"
    node.value = "x^2"
    node.delimiter = "++++"
    node.attributes = {}
    node.title = None
    node.inlines = [Text("x^2")]
    v.visit_stem(node)
    out = v.stream.getvalue()
    assert "[stem]\n" in out
    assert "++++\n" in out
    assert "x^2" in out

    v2 = AsciiDocSerializerVisitor()
    node.attributes = {"style": "latexmath"}
    v2.visit_stem(node)
    out2 = v2.stream.getvalue()
    assert "[latexmath]\n" in out2


def test_visit_stem_inline_form():
    node = InlineStem(variant="asciimath", value="e=mc^2")
    out = _ser(node)
    assert out == "asciimath:[e=mc^2]"


# ---------------------------------------------------------------------------
# visit_passthrough — inline triple_plus and macro forms
# ---------------------------------------------------------------------------


def test_visit_passthrough_inline_triple_plus():
    node = InlinePassthrough(value="<b>raw</b>")
    node.form = "triple_plus"
    out = _ser(node)
    assert out == "+++<b>raw</b>+++"


def test_visit_passthrough_inline_macro():
    node = InlinePassthrough(value="raw content")
    node.form = "macro"
    out = _ser(node)
    assert out == "pass:[raw content]"


def test_visit_passthrough_block_form():
    v = AsciiDocSerializerVisitor()
    node = Node()
    node.name = "passthrough"
    node.type = "block"
    node.delimiter = "++++"
    node.attributes = {}
    node.title = None
    node.inlines = [Text("raw block")]
    v.visit_passthrough(node)
    out = v.stream.getvalue()
    assert "++++\n" in out
    assert "raw block" in out


# ---------------------------------------------------------------------------
# visit_admonition — delimited form and multi-block paragraph form
# ---------------------------------------------------------------------------


def test_visit_admonition_delimited_form():
    adm = Admonition(
        variant="warning",
        blocks=[Paragraph(inlines=[Text("Watch out")])],
        delimiter="====",
    )
    adm.form = "delimited"
    out = _ser(adm)
    assert "[WARNING]\n" in out
    assert "====\n" in out
    assert "Watch out" in out


def test_visit_admonition_paragraph_form_multi_block():
    """Paragraph-form admonition with extra blocks uses '+' continuation."""
    adm = Admonition(
        variant="note",
        blocks=[
            Paragraph(inlines=[Text("First.")]),
            Paragraph(inlines=[Text("Second.")]),
        ],
        delimiter=None,
    )
    out = _ser(adm)
    assert "NOTE: First.\n" in out
    assert "+\n" in out
    assert "Second." in out


# ---------------------------------------------------------------------------
# visit_listitem — nested list continuation (no '+' prefix for sub-lists)
# ---------------------------------------------------------------------------


def test_visit_listitem_checked_true():
    item = ListItem(marker="*", principal=[Text("done")], checked=True)
    out = _ser(item)
    assert "* [x] done\n" == out


def test_visit_listitem_checked_false():
    item = ListItem(marker="*", principal=[Text("todo")], checked=False)
    out = _ser(item)
    assert "* [ ] todo\n" == out


def test_visit_listitem_nested_list_no_continuation():
    """A nested ASTList block must NOT get a '+' prefix."""
    nested = ASTList(variant="unordered", marker="**")
    nested_item = ListItem(marker="**", principal=[Text("child")])
    nested.items = [nested_item]
    parent = ListItem(marker="*", principal=[Text("parent")], blocks=[nested])
    out = _ser(parent)
    assert "+\n" not in out
    assert "** child\n" in out


def test_visit_listitem_continuation_block():
    """A non-list block in a listitem must get a '+' prefix."""
    para = Paragraph(inlines=[Text("continuation")])
    item = ListItem(marker="*", principal=[Text("main")], blocks=[para])
    out = _ser(item)
    assert "+\n" in out
    assert "continuation" in out


# ---------------------------------------------------------------------------
# visit_cell — rowspan, align, valign, style specifiers
# ---------------------------------------------------------------------------


def test_visit_cell_rowspan_only():
    cell = TableCell(blocks=[Paragraph(inlines=[Text("data")])])
    cell.colspan = 1
    cell.rowspan = 3
    cell.halign = None
    cell.valign = None
    cell.style = None
    out = _ser(cell)
    assert "1.3+" in out


def test_visit_cell_colspan_only():
    cell = TableCell(blocks=[Paragraph(inlines=[Text("data")])])
    cell.colspan = 2
    cell.rowspan = 1
    cell.halign = None
    cell.valign = None
    cell.style = None
    out = _ser(cell)
    assert "2+" in out


def test_visit_cell_align_and_valign():
    cell = TableCell(blocks=[Paragraph(inlines=[Text("data")])])
    cell.colspan = 1
    cell.rowspan = 1
    cell.halign = "center"
    cell.valign = "middle"
    cell.style = None
    out = _ser(cell)
    assert "^" in out  # center align
    assert ".^" in out  # middle valign


def test_visit_cell_style_emphasis():
    cell = TableCell(blocks=[Paragraph(inlines=[Text("em")])])
    cell.colspan = 1
    cell.rowspan = 1
    cell.halign = None
    cell.valign = None
    cell.style = "emphasis"
    out = _ser(cell)
    assert "e" in out  # style_map["emphasis"] = "e"


def test_visit_cell_multiple_blocks():
    """Cells with >1 block must visit each block individually (not strip para newline)."""
    cell = TableCell(
        blocks=[
            Paragraph(inlines=[Text("block one")]),
            Paragraph(inlines=[Text("block two")]),
        ]
    )
    cell.colspan = 1
    cell.rowspan = 1
    cell.halign = None
    cell.valign = None
    cell.style = None
    out = _ser(cell)
    assert "block one" in out
    assert "block two" in out
    assert "\n\n" in out  # separator between multiple blocks


# ---------------------------------------------------------------------------
# visit_descriptionlistitem — multiple blocks with '+' continuation
# ---------------------------------------------------------------------------


def test_visit_descriptionlistitem_multiple_blocks():
    term = DescriptionListTerm(inlines=[Text("Term")])
    item = DescriptionListItem(
        terms=[term],
        blocks=[
            Paragraph(inlines=[Text("First block")]),
            Paragraph(inlines=[Text("Second block")]),
        ],
    )
    out = _ser(item)
    assert "Term::\n" in out
    assert "+\n" in out
    assert "Second block" in out


# ---------------------------------------------------------------------------
# generic_visit fallback
# ---------------------------------------------------------------------------


def test_generic_visit_fallback():
    """generic_visit must recurse into child collections."""

    class CustomNode(Node):
        def get_child_collections(self):
            return {"inlines": [Text("child text")]}

    node = CustomNode()
    out = _ser(node)
    assert "child text" in out


# ---------------------------------------------------------------------------
# serialize_to_asciidoc — preprocessed document warning
# ---------------------------------------------------------------------------


def test_serialize_preprocessed_warning():
    import warnings

    doc = Document(blocks=[Paragraph(inlines=[Text("content")])])
    doc.is_preprocessed = True
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        serialize_to_asciidoc(doc)
    assert len(w) == 1
    assert issubclass(w[0].category, UserWarning)
    assert "preprocessed" in str(w[0].message).lower()


# ---------------------------------------------------------------------------
# write_block_metadata — id, role, title branches
# ---------------------------------------------------------------------------


def test_write_block_metadata_id():
    p = Paragraph(inlines=[Text("x")])
    p.attributes["id"] = "my-anchor"
    result = _ser(p)
    assert result.startswith("[[my-anchor]]\n")


def test_write_block_metadata_role():
    p = Paragraph(inlines=[Text("x")])
    p.attributes["role"] = "lead"
    result = _ser(p)
    assert "[.lead]\n" in result


def test_write_block_metadata_title_node():
    from asciidoctrine.nodes import Title

    p = Paragraph(inlines=[Text("body")])
    p.title = Title(inlines=[Text("My Para")])
    result = _ser(p)
    assert result.startswith(".My Para\n")


# ---------------------------------------------------------------------------
# visit_document — with header
# ---------------------------------------------------------------------------


def test_visit_document_with_header():
    from asciidoctrine.nodes import Header, Title

    doc = Document()
    doc.header = Header(title=Title(inlines=[Text("Doc Title")]))
    doc.blocks.append(Paragraph(inlines=[Text("Body.")]))
    v = AsciiDocSerializerVisitor()
    result = v.serialize(doc)
    assert "= Doc Title\n" in result
    assert "Body." in result


def test_visit_document_no_header():
    doc = Document()
    doc.blocks.append(Paragraph(inlines=[Text("Solo.")]))
    v = AsciiDocSerializerVisitor()
    result = v.serialize(doc)
    assert "Solo." in result


# ---------------------------------------------------------------------------
# visit_section
# ---------------------------------------------------------------------------


def test_visit_section_level2():
    from asciidoctrine.nodes import Title

    sec = Section(level=2, title=Title(inlines=[Text("Sub")]))
    sec.blocks.append(Paragraph(inlines=[Text("Content.")]))
    result = _ser(sec)
    assert ".Sub\n" not in result
    assert result.startswith("=== Sub\n")
    assert "Content." in result


def test_visit_section_no_title():
    sec = Section(level=1)
    result = _ser(sec)
    assert result.startswith("== \n")


# ---------------------------------------------------------------------------
# visit_title
# ---------------------------------------------------------------------------


def test_visit_title_renders_inlines():
    from asciidoctrine.nodes import Title

    t = Title(inlines=[Text("Hello "), Text("World")])
    result = _ser(t)
    assert result == "Hello World"


# ---------------------------------------------------------------------------
# visit_paragraph
# ---------------------------------------------------------------------------


def test_visit_paragraph_with_metadata():
    p = Paragraph(inlines=[Text("text")])
    p.attributes["id"] = "p1"
    result = _ser(p)
    assert "[[p1]]\n" in result
    assert result.endswith("text\n")


# ---------------------------------------------------------------------------
# visit_literal — indented already tested, test delimited explicitly
# ---------------------------------------------------------------------------


def test_visit_literal_delimited_form_explicit():
    lit = Literal(form="delimited", delimiter="....", inlines=[Text("x = 1\n")])
    result = _ser(lit)
    assert result.startswith("....\n")
    assert result.endswith("....\n")


# ---------------------------------------------------------------------------
# visit_comment
# ---------------------------------------------------------------------------


def test_visit_comment_block():
    c = Comment(value="internal note\n")
    result = _ser(c)
    assert result == "////\ninternal note\n////\n"


def test_visit_comment_no_trailing_newline():
    c = Comment(value="note")
    result = _ser(c)
    assert result == "////\nnote\n////\n"


# ---------------------------------------------------------------------------
# visit_sidebar, visit_example, visit_quote, visit_open
# ---------------------------------------------------------------------------


def test_visit_sidebar():
    s = Sidebar()
    s.blocks.append(Paragraph(inlines=[Text("side")]))
    result = _ser(s)
    assert result.startswith("****\n")
    assert "side" in result
    assert result.endswith("****\n")


def test_visit_example():
    e = Example()
    e.blocks.append(Paragraph(inlines=[Text("ex")]))
    result = _ser(e)
    assert result.startswith("====\n")
    assert result.endswith("====\n")


def test_visit_quote():
    q = Quote()
    q.blocks.append(Paragraph(inlines=[Text("quote")]))
    result = _ser(q)
    assert result.startswith("____\n")
    assert result.endswith("____\n")


def test_visit_open():
    o = Open()
    o.blocks.append(Paragraph(inlines=[Text("open")]))
    result = _ser(o)
    assert result.startswith("--\n")
    assert result.endswith("--\n")


# ---------------------------------------------------------------------------
# visit_listitem — unchecked (no checked attribute)
# ---------------------------------------------------------------------------


def test_visit_listitem_no_checked():
    item = ListItem(marker="*", principal=[Text("plain")])
    result = _ser(item)
    assert result.startswith("* plain\n")


# ---------------------------------------------------------------------------
# visit_descriptionlist, visit_descriptionlistitem, visit_descriptionlistterm
# ---------------------------------------------------------------------------


def test_visit_descriptionlist():
    term = DescriptionListTerm(inlines=[Text("Term")])
    item = DescriptionListItem(terms=[term], blocks=[Paragraph(inlines=[Text("Desc")])])
    dl = DescriptionList()
    dl.items.append(item)
    result = _ser(dl)
    assert "Term::\n" in result
    assert "Desc" in result


def test_visit_descriptionlistitem_single_block():
    term = DescriptionListTerm(inlines=[Text("Key")])
    item = DescriptionListItem(terms=[term], blocks=[Paragraph(inlines=[Text("Val")])])
    result = _ser(item)
    assert "Key::\n" in result
    assert "Val" in result


def test_visit_descriptionlistitem_no_blocks():
    term = DescriptionListTerm(inlines=[Text("Empty")])
    item = DescriptionListItem(terms=[term], blocks=[])
    result = _ser(item)
    assert "Empty::\n" in result


# ---------------------------------------------------------------------------
# visit_table, visit_row, visit_cell — no-specifier (default) path
# ---------------------------------------------------------------------------


def test_visit_table_basic():
    cell = TableCell()
    cell.blocks.append(Paragraph(inlines=[Text("A")]))
    row = TableRow()
    row.cells.append(cell)
    table = Table()
    table.rows.append(row)
    result = _ser(table)
    assert result.startswith("|===\n")
    assert result.endswith("|===\n")
    assert "| A" in result


def test_visit_row_multiple_cells():
    c1 = TableCell()
    c1.blocks.append(Paragraph(inlines=[Text("X")]))
    c2 = TableCell()
    c2.blocks.append(Paragraph(inlines=[Text("Y")]))
    row = TableRow()
    row.cells.extend([c1, c2])
    result = _ser(row)
    assert "| X" in result
    assert "| Y" in result
    assert result.endswith("\n")


def test_visit_cell_no_specifiers():
    cell = TableCell()
    cell.blocks.append(Paragraph(inlines=[Text("plain")]))
    result = _ser(cell)
    assert result == " | plain"


# ---------------------------------------------------------------------------
# visit_thematic_break, visit_page_break
# ---------------------------------------------------------------------------


def test_visit_thematic_break():
    from asciidoctrine.nodes import ThematicBreak

    result = _ser(ThematicBreak())
    assert result == "'''\n"


def test_visit_page_break():
    from asciidoctrine.nodes import PageBreak

    result = _ser(PageBreak())
    assert result == "<<<\n"


# ---------------------------------------------------------------------------
# visit_attribute_entry
# ---------------------------------------------------------------------------


def test_visit_attribute_entry_with_value():
    from asciidoctrine.nodes import AttributeEntry

    ae = AttributeEntry(name="author", value="Alice")
    result = _ser(ae)
    assert result == ":author: Alice\n"


def test_visit_attribute_entry_no_value():
    from asciidoctrine.nodes import AttributeEntry

    ae = AttributeEntry(name="toc", value="")
    result = _ser(ae)
    assert result == ":toc:\n"


# ---------------------------------------------------------------------------
# visit_include, visit_toc
# ---------------------------------------------------------------------------


def test_visit_include():
    from asciidoctrine.nodes import Include

    inc = Include(filename="sub/chapter.adoc")
    result = _ser(inc)
    assert result == "include::sub/chapter.adoc[]\n"


def test_visit_toc():
    from asciidoctrine.nodes import Toc

    toc = Toc(target="")
    result = _ser(toc)
    assert result == "toc::[]\n"


# ---------------------------------------------------------------------------
# visit_text, visit_break
# ---------------------------------------------------------------------------


def test_visit_text():
    result = _ser(Text("hello"))
    assert result == "hello"


def test_visit_break():

    result = _ser(Break())
    assert result == " +\n"


# ---------------------------------------------------------------------------
# Serializer gap — unquoted attribute value (line 98)
# ---------------------------------------------------------------------------


class TestSerializerUnquotedAttr:
    """Attribute values without spaces/commas are written unquoted (line 98)."""

    def test_unquoted_attribute_value(self):
        """Custom key with simple value (no spaces/commas) rendered as key=val."""
        from asciidoctrine.nodes import Paragraph, Text
        from asciidoctrine.serializer import AsciiDocSerializerVisitor

        p = Paragraph(inlines=[Text("hello")])
        p.attributes = {"custom-key": "simple"}

        vis = AsciiDocSerializerVisitor()
        vis.write_block_metadata(p)
        output = vis.stream.getvalue()
        assert "custom-key=simple" in output
        assert 'custom-key="simple"' not in output

    def test_quoted_attribute_value_with_space(self):
        """Value with a space is quoted."""
        from asciidoctrine.nodes import Paragraph, Text
        from asciidoctrine.serializer import AsciiDocSerializerVisitor

        p = Paragraph(inlines=[Text("hello")])
        p.attributes = {"caption": "My Title Here"}

        vis = AsciiDocSerializerVisitor()
        vis.write_block_metadata(p)
        output = vis.stream.getvalue()
        assert 'caption="My Title Here"' in output


def test_discrete_heading_serialization():
    """Discrete heading serializes as [discrete] attribute followed by heading marker and title."""
    from asciidoctrine.nodes import DiscreteHeading, Document, Text, Title
    from asciidoctrine.serializer import AsciiDocSerializerVisitor

    doc = Document(
        blocks=[
            DiscreteHeading(level=1, title=Title([Text("Discrete Title")])),
            DiscreteHeading(level=2, title=Title([Text("Level Two")])),
        ]
    )
    visitor = AsciiDocSerializerVisitor()
    serialized = visitor.serialize(doc)
    expected = "[discrete]\n== Discrete Title\n\n[discrete]\n=== Level Two\n"
    assert serialized == expected


def test_discrete_heading_with_id_roundtrip():
    """DiscreteHeading carrying an id attribute should emit [[id]] before [discrete]."""
    from asciidoctrine.nodes import DiscreteHeading, Document, Text, Title
    from asciidoctrine.serializer import AsciiDocSerializerVisitor

    heading = DiscreteHeading(level=2, title=Title([Text("Anchored Heading")]))
    heading.attributes["id"] = "custom-id"

    doc = Document(blocks=[heading])
    visitor = AsciiDocSerializerVisitor()
    serialized = visitor.serialize(doc)
    assert "[[custom-id]]" in serialized
    assert "[discrete]" in serialized
    assert "=== Anchored Heading" in serialized
    # anchor must precede [discrete]
    assert serialized.index("[[custom-id]]") < serialized.index("[discrete]")


def test_visit_attributes_unwraps_dict_values():
    from asciidoctrine.nodes import Attributes

    attrs_node = Attributes(
        {
            "author": {"value": "Alice", "location": [{"line": 1, "col": 1}]},
            "toc": {"value": True},
            "empty": {"value": ""},
            "skipped": {"value": None},
            "plain": "raw",
        }
    )
    out = _ser(attrs_node)
    assert out == ":author: Alice\n:toc:\n:empty:\n:plain: raw\n"


# ---------------------------------------------------------------------------
# Phase 1 Task 1.1: Remaining serializer.py branch coverage
# ---------------------------------------------------------------------------


def test_write_block_metadata_title_list_and_str():
    """write_block_metadata handles list-based and string titles."""
    p_list = Paragraph(inlines=[Text("body")])
    p_list.title = [Text("List Title")]  # type: ignore[assignment]
    assert _ser(p_list).startswith(".List Title\n")

    p_str = Paragraph(inlines=[Text("body")])
    p_str.title = "Str Title"  # type: ignore[assignment]
    assert _ser(p_str).startswith(".Str Title\n")


def test_write_block_metadata_list_numeration_start_and_reversed():
    """List metadata serializes style-as-numeration, attr start (incl invalid), and reversed options."""
    lst = ASTList(
        variant="ordered",
        marker=".",
        items=[ListItem(marker=".", principal=[Text("first")])],
    )
    lst.attributes = {
        "style": "loweralpha",
        "start": "5",
        "options": "reversed,step",
    }
    out = _ser(lst)
    assert "loweralpha" in out
    assert "start=5" in out
    assert "%reversed" in out
    assert "options=step" in out

    lst_reversed_style = ASTList(
        variant="ordered",
        marker=".",
        items=[ListItem(marker=".", principal=[Text("item")])],
    )
    lst_reversed_style.attributes = {
        "style": "reversed",
        "start": "not-an-int",
        "options": "reversed",
    }
    out2 = _ser(lst_reversed_style)
    assert "[%reversed]" in out2
    assert "options=" not in out2


def test_write_block_metadata_quote_and_verse_attribution_variants():
    """Quote and Verse emit proper positional slots with commas quoted and missing attribution."""
    from asciidoctrine.nodes import Quote, Verse

    q_both = Quote(
        blocks=[Paragraph(inlines=[Text("Saying")])],
        delimiter="____",
        attribution="Doe, Jane",
        citetitle="Book, Vol. 1",
    )
    assert '[quote, "Doe, Jane", "Book, Vol. 1"]\n' in _ser(q_both)

    q_citetitle_only = Quote(
        blocks=[Paragraph(inlines=[Text("Saying")])],
        delimiter="____",
        citetitle="Standalone Source",
    )
    q_citetitle_only.form = "paragraph"
    q_citetitle_only.delimiter = None  # type: ignore[assignment]
    out_q = _ser(q_citetitle_only)
    assert '[quote, "", Standalone Source]\n' in out_q
    assert "____" not in out_q
    assert "Saying\n" in out_q

    v_citetitle_only = Verse(
        blocks=[Paragraph(inlines=[Text("Line 1")])],
        delimiter="____",
        citetitle="Collected Poems",
    )
    assert '[verse, "", Collected Poems]\n' in _ser(v_citetitle_only)


def test_write_block_metadata_collapsible_extra_options():
    """Collapsible preserves extra options alongside %collapsible."""
    from asciidoctrine.nodes import Collapsible

    col = Collapsible(
        blocks=[Paragraph(inlines=[Text("Details")])],
        attributes={"options": "collapsible,open"},
    )
    out = _ser(col)
    assert "%collapsible" in out
    assert "options=open" in out


def test_header_section_heading_list_and_str_titles_and_role():
    """Header, Section, and DiscreteHeading serialize list/str titles and roles."""
    from asciidoctrine.nodes import DiscreteHeading, Header, Section

    hdr = Header(title=[Text("Doc List")])  # type: ignore[arg-type]
    assert _ser(hdr) == "= Doc List\n"
    hdr_str = Header(title="Doc Str")  # type: ignore[arg-type]
    assert _ser(hdr_str) == "= Doc Str\n"

    sec_list = Section(level=1, title=[Text("Sec List")])  # type: ignore[arg-type]
    assert _ser(sec_list) == "== Sec List\n"
    sec_str = Section(level=1, title="Sec Str")  # type: ignore[arg-type]
    assert _ser(sec_str) == "== Sec Str\n"

    hdg_list = DiscreteHeading(level=1, title=[Text("Hdg List")])  # type: ignore[arg-type]
    hdg_list.attributes["role"] = "lead"
    out_list = _ser(hdg_list)
    assert "[.lead]\n[discrete]\n== Hdg List\n" == out_list

    hdg_str = DiscreteHeading(level=2, title="Hdg Str")  # type: ignore[arg-type]
    assert _ser(hdg_str) == "[discrete]\n=== Hdg Str\n"


def test_delimited_containers_insert_missing_trailing_newline():
    """Delimited containers inject a newline before closing delimiter if child output lacks one."""
    from asciidoctrine.nodes import Collapsible, Example, Open, Quote, Sidebar, Verse

    raw_child = Text("inline without newline")
    for cls, delim in (
        (Sidebar, "****"),
        (Example, "===="),
        (Quote, "____"),
        (Verse, "____"),
        (Open, "--"),
    ):
        node = cls(blocks=[raw_child], delimiter=delim)  # type: ignore[arg-type]
        out = _ser(node)
        assert f"inline without newline\n{delim}\n" in out

    col = Collapsible(blocks=[raw_child])  # type: ignore[list-item]
    assert "inline without newline\n====\n" in _ser(col)

    adm = Admonition(
        variant="tip",
        blocks=[raw_child],  # type: ignore[list-item]
        delimiter="====",
    )
    adm.form = "delimited"
    assert "inline without newline\n====\n" in _ser(adm)


def test_calloutlistitem_fallback_marker_and_continuation():
    """CalloutListItem falls back to <value> when marker is unset and serializes '+' continuations."""
    from asciidoctrine.nodes import CalloutListItem

    item = CalloutListItem(
        number=3,
        principal=[Text("Explanation")],
        blocks=[Paragraph(inlines=[Text("More detail")])],
    )
    item.marker = None  # type: ignore[attr-defined]
    item.value = 3  # type: ignore[attr-defined]
    out = _ser(item)
    assert out == "<3> Explanation\n+\nMore detail\n"


def test_span_single_quote_and_unknown_variant():
    """Span serializes single-quoted typographic spans and falls back to plain children."""
    single = Span(variant="single", form="constrained", inlines=[Text("quoted")])
    assert _ser(single) == "'`quoted`'"

    unknown = Span(variant="unlisted", form="constrained", inlines=[Text("plain")])
    assert _ser(unknown) == "plain"


def test_ref_anchor_and_bibref_without_label():
    """Inline anchors and bibrefs without custom labels emit [[id]] and [[[id]]]."""
    from asciidoctrine.nodes import Ref

    anchor = Ref(variant="anchor", target="sec-anchor", inlines=[])
    assert _ser(anchor) == "[[sec-anchor]]"

    bib = Ref(variant="bibref", target="ref-key", inlines=[])
    assert _ser(bib) == "[[[ref-key]]]"


def test_indexterm_flow_double_terms_fallback_and_docinfo():
    """flow_double IndexTerm falls back to terms[0]; Docinfo serializes as no-op."""
    from asciidoctrine.nodes import Docinfo, IndexTerm

    idx = IndexTerm(variant="flow_double", terms=["Fallback Term"], inlines=[])
    assert _ser(idx) == "((Fallback Term))"

    di = Docinfo(head_content="<!-- meta -->")
    assert _ser(di) == ""


def test_task_2_6_serializer_metadata_and_helpers():
    """Task 2.6: serializer_metadata.py + _render_inlines_to_str + _write_delimited_container."""
    import asciidoctrine.serializer as ser_mod
    from asciidoctrine.nodes import Image, Sidebar, Span
    from asciidoctrine.serializer_metadata import (
        format_block_metadata,
        format_macro_attributes,
    )

    assert not hasattr(ser_mod.AsciiDocSerializerVisitor, "_format_macro_attributes")

    p = Paragraph(
        inlines=[Text("body")],
        attributes={"id": "p1", "role": "lead", "title": "My Title", "custom": "a b"},
    )
    meta = format_block_metadata(p)
    assert "[[p1]]\n" in meta
    assert "[.lead]\n" in meta
    assert ".My Title\n" in meta
    assert '[custom="a b"]\n' in meta

    img = Image(
        target="pic.png",
        attributes={"alt": "A cat", "width": "100", "caption": "Fig 1, top"},
    )
    assert format_macro_attributes(img, default_first_attr="alt") == (
        'A cat, width=100, caption="Fig 1, top"'
    )

    vis = ser_mod.AsciiDocSerializerVisitor()
    rendered = vis._render_inlines_to_str(
        [
            Text("hello "),
            Span(variant="strong", form="constrained", inlines=[Text("world")]),
        ]
    )
    assert rendered == "hello *world*"

    vis2 = ser_mod.AsciiDocSerializerVisitor()
    sb = Sidebar(blocks=[Paragraph(inlines=[Text("inside")])], delimiter="****")
    vis2._write_delimited_container(sb, "****")
    assert vis2.stream.getvalue() == "****\ninside\n****\n"

    # Paragraph-form quote without attribution preserves [quote]
    from asciidoctrine.nodes import Quote

    pq = Quote(blocks=[Paragraph(inlines=[Text("Saying")])], delimiter=None)
    pq.form = "paragraph"
    assert _ser(pq) == "[quote]\nSaying\n"

    # Image with positional + alt does not duplicate alt
    img_pos = Image(
        target="cat.png", attributes={"positional": ["A cat"], "alt": "A cat"}
    )
    assert format_macro_attributes(img_pos, default_first_attr="alt") == "A cat"
