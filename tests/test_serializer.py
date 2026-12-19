import os
import unittest
import warnings

import pytest

from asciidoctrine import parse_to_ast, serialize_to_asciidoc, serialize_to_asg
from asciidoctrine.loader import FileProvider, MemoryLoader

pytestmark = pytest.mark.integration


class TestAsciiDocSerializer(unittest.TestCase):
    def setUp(self) -> None:
        self.assertFalse(
            os.path.exists("otherfile.adoc"),
            "Hermetic test violation: otherfile.adoc must not exist on disk.",
        )

    def tearDown(self) -> None:
        self.assertFalse(
            os.path.exists("otherfile.adoc"),
            "Hermetic test violation: otherfile.adoc must not exist on disk.",
        )

    def _assert_roundtrip(
        self, source: str, loader: FileProvider | None = None
    ) -> None:
        """Helper to verify that serializing the AST yields semantically identical AST."""
        if loader is None:
            loader = MemoryLoader({"otherfile.adoc": "This is include content."})
        # Parse original source
        ast_original = parse_to_ast(source, loader=loader)
        dict_original = serialize_to_asg(ast_original)

        # Serialize
        serialized = serialize_to_asciidoc(ast_original)

        # Re-parse serialized source
        try:
            ast_serialized = parse_to_ast(serialized, loader=loader)
            dict_serialized = serialize_to_asg(ast_serialized)
        except Exception as e:
            print("\n--- Failed to re-parse serialized text ---")
            print(serialized)
            print("------------------------------------------")
            raise e

        # Compare basic structure
        try:
            self.assertEqual(dict_serialized["name"], dict_original["name"])
            self.assertEqual(dict_serialized["type"], dict_original["type"])
            self.assertEqual(
                len(dict_serialized.get("blocks", [])),
                len(dict_original.get("blocks", [])),
            )
            self.assertEqual(
                [b["name"] for b in dict_serialized.get("blocks", [])],
                [b["name"] for b in dict_original.get("blocks", [])],
            )
        except AssertionError as e:
            print("\n--- Assertion Failed ---")
            print("Serialized output was:")
            print(repr(serialized))
            print("Original dict blocks:", len(dict_original.get("blocks", [])))
            print("Serialized dict blocks:", len(dict_serialized.get("blocks", [])))
            print("------------------------")
            raise e

    def test_basic_paragraph(self):
        source = "Hello world! This is a simple paragraph.\n"
        self._assert_roundtrip(source)

    def test_formatting(self):
        source = "This is *bold*, _italic_, and `code` formatting.\n"
        self._assert_roundtrip(source)

    def test_headers_and_sections(self):
        source = """= Document Title
Michael R. Bernstein <michael@example.com>
v1.0, 2026-07-11
:custom-attr: values-only

== First Section
Some content inside section.
"""
        self._assert_roundtrip(source)

    def test_lists_and_checklists(self):
        source = """* List item 1
* List item 2
* [ ] Unchecked item
* [x] Checked item
"""
        self._assert_roundtrip(source)

    def test_ordered_list(self):
        source = """. First
. Second
. Third
"""
        self._assert_roundtrip(source)

    def test_description_list_roundtrip(self):
        source = """Term 1:: Definition of term 1
Term 2::
Definition of term 2
"""
        self._assert_roundtrip(source)

    def test_verbatim_listing(self):
        source = """[source,python]
----
def greet():
    print("Hello")
----
"""
        self._assert_roundtrip(source)

    def test_complex_blocks(self):
        source = """****
This is a sidebar block
****

====
This is an example block
====

[NOTE]
====
This is a delimited admonition note
====
"""
        self._assert_roundtrip(source)

    def test_block_metadata(self):
        source = """[[my-unique-id]]
[.my-custom-role]
.This is a paragraph title
This is the paragraph body.
"""
        self._assert_roundtrip(source)

    def test_tables(self):
        source = """|===
| Cell 1 | Cell 2
| Cell 3 | Cell 4
|===
"""
        self._assert_roundtrip(source)

    def test_breaks_and_macros(self):
        source = """'''
<<<
include::otherfile.adoc[]
toc::[]
:some-body-attr: body-value
"""
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            self._assert_roundtrip(source)

    def test_file_isolation_hermetic(self) -> None:
        self.assertFalse(os.path.exists("otherfile.adoc"))
        source = "include::otherfile.adoc[]\n\n"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            self._assert_roundtrip(source)
        self.assertFalse(os.path.exists("otherfile.adoc"))

    def test_trailing_newline_roundtrip(self):
        # Case 1: No trailing newline
        source1 = "Hello world! This is a simple paragraph."
        ast1 = parse_to_ast(source1)
        serialized1 = serialize_to_asciidoc(ast1)
        self.assertEqual(serialized1, source1)

        # Case 2: Standard trailing newline
        source2 = "Hello world! This is a simple paragraph.\n"
        ast2 = parse_to_ast(source2)
        serialized2 = serialize_to_asciidoc(ast2)
        self.assertEqual(serialized2, source2)

        # Case 3: Multiple trailing newlines (normalized to a single trailing newline by serializer)
        source3 = "Hello world! This is a simple paragraph.\n\n"
        ast3 = parse_to_ast(source3)
        serialized3 = serialize_to_asciidoc(ast3)
        self.assertEqual(serialized3, "Hello world! This is a simple paragraph.\n")

    def test_all_line_ending_combinations_roundtrip(self):
        # Combinations of modern line endings (Unix LF and Windows CRLF)
        combinations = {
            "unix_lf_with": "= Document Title\n\nThis is paragraph content.\n",
            "unix_lf_without": "= Document Title\n\nThis is paragraph content.",
            "windows_crlf_with": "= Document Title\r\n\r\nThis is paragraph content.\r\n",
            "windows_crlf_without": "= Document Title\r\n\r\nThis is paragraph content.",
        }

        for name, source in combinations.items():
            with self.subTest(combination=name):
                ast = parse_to_ast(source)
                serialized = serialize_to_asciidoc(ast)
                self.assertEqual(serialized, source)

    def test_pathological_paste_preserves_original_ending(self):
        # A small CRLF document with a massive LF pasted block below it (with a trailing newline)
        source = (
            "= Document Title\r\n\r\nParagraph 1\r\n\r\n"
            + "\n".join([f"Pasted line {i}" for i in range(50)])
            + "\n"
        )
        ast = parse_to_ast(source)
        serialized = serialize_to_asciidoc(ast)

        # The entire serialized output should use CRLF
        self.assertTrue(serialized.startswith("= Document Title\r\n"))
        self.assertIn("\r\nParagraph 1\r\n", serialized)
        self.assertNotIn("\n", serialized.replace("\r\n", ""))
        self.assertTrue(serialized.endswith("\r\n"))

    def test_footnotes_serialization(self):
        # 1. Standard auto-numbered footnote
        source1 = (
            "This is a paragraph with footnote:[Auto-numbered footnote content].\n"
        )
        ast1 = parse_to_ast(source1)
        serialized1 = serialize_to_asciidoc(ast1)
        self.assertEqual(serialized1, source1)

        # 2. Named footnote definition and subsequent reference
        source2 = "Define here footnoteref:[my-custom-id, Named footnote content], and reference again footnoteref:[my-custom-id].\n"
        ast2 = parse_to_ast(source2)
        serialized2 = serialize_to_asciidoc(ast2)
        self.assertEqual(serialized2, source2)

    def test_preprocessed_ast_serialization_warning(self):
        # Create a document, manually set is_preprocessed = True on it,
        # and verify serialize_to_asciidoc raises a UserWarning.
        source = "This is a simple paragraph.\n"
        ast = parse_to_ast(source)
        ast.is_preprocessed = True

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            serialized = serialize_to_asciidoc(ast)
            self.assertEqual(serialized, source)

            # Verify the warning was raised
            self.assertEqual(len(w), 1)
            self.assertTrue(issubclass(w[0].category, UserWarning))
            self.assertIn("preprocessed AST", str(w[0].message))

    def test_block_metadata_title_and_quoted_attributes(self):
        # Test block metadata title from attribute, boolean attributes, and quoted values with spaces or commas.
        source = """[cols="1,2",options=header]
.My block title
|===
| Cell 1 | Cell 2
|===
"""
        self._assert_roundtrip(source)

    def test_document_header_with_authors_and_revision(self):
        source = """= Document Title
Michael R. Bernstein <zopemaven@gmail.com>
v1.0, 2026-07-14
:my-bool-attr:
:my-val-attr: some value

This is the first paragraph.
"""
        self._assert_roundtrip(source)

    def test_indented_literal_block_form(self):
        # Indented literal block is represented by space-indented lines
        source = " This is a literal line.\n This is another literal line.\n"
        self._assert_roundtrip(source)

    def test_sidebars_examples_and_quotes(self):
        source = """****
This is a sidebar.
****

====
This is an example.
====

____
This is a quote.
____
"""
        self._assert_roundtrip(source)

    def test_admonitions_paragraph_form_and_list_continuation(self):
        source = """NOTE: This is a single-line paragraph-form admonition.

* List item 1
+
This paragraph is part of list item 1.
"""
        self._assert_roundtrip(source)

    def test_description_list_with_continuation_blocks(self):
        source = """Term 1::
First block of Term 1.
+
Second block of Term 1.
"""
        self._assert_roundtrip(source)

    def test_complex_table_cell_specifiers(self):
        source = """|===
| Cell 1 | Cell 2
| 2.2+^.middles| Cell 5
|===
"""
        self._assert_roundtrip(source)

    def test_all_remaining_elements(self):
        # 1. Thematic breaks, page breaks, empty attributes, forced line break, and links/xrefs
        source = """'''
<<<
:empty-attr:

A line with forced line break +
And a link https://google.com[Google, window="_blank"] and xref <<target-anchor, label>>.

image::target.png[Alt text]
image:inline.png[Alt]
audio::sound.mp3[]
video::movie.mp4[]

kbd:[Ctrl+Shift+T]
btn:[Save]
menu:File[New > Project]

[asciimath]
++++
x^2 + y^2 = r^2
++++
"""
        self._assert_roundtrip(source)

    def test_roundtrip_with_preprocess_directives_bypass(self):
        # When preprocess_directives=False is used, include directives remain in the AST
        # as normal paragraphs or other elements, and round-trip successfully.
        # Meanwhile, nested verbatim blocks parse perfectly and round-trip safely.
        source = """include::otherfile.adoc[]

[source,asciidoc]
-----
[source,python]
----
print("inner")
----
-----
"""
        # Parse with preprocess_directives=False
        loader = MemoryLoader({"otherfile.adoc": "This is include content."})
        ast_original = parse_to_ast(source, preprocess_directives=False, loader=loader)
        self.assertFalse(ast_original.is_preprocessed)

        # Serialize
        serialized = serialize_to_asciidoc(ast_original)

        expected = """include::otherfile.adoc[]

[source, asciidoc]
-----
[source,python]
----
print("inner")
----
-----
"""
        self.assertEqual(serialized, expected)

    def test_inline_passthroughs_serialization(self):
        source1 = "This contains pass:[_raw_text_] inside.\n"
        self._assert_roundtrip(source1)

        source2 = "This contains +++<b>bold HTML</b>+++ inside.\n"
        self._assert_roundtrip(source2)

    def test_delimited_comments_serialization(self):
        source = """////
This is a comment block.
It should roundtrip.
////
"""
        self._assert_roundtrip(source)

    def test_ordered_list_attributes_serialization(self):
        # Roundtrip single attributes
        self._assert_roundtrip("[loweralpha]\n. First\n. Second\n")
        self._assert_roundtrip("[start=5]\n. First\n. Second\n")
        self._assert_roundtrip("[%reversed]\n. First\n. Second\n")
        self._assert_roundtrip("[loweralpha, start=3, %reversed]\n. First\n. Second\n")

        # Programmatic List AST node serialization
        from asciidoctrine.nodes import Document, List, ListItem, Text
        from asciidoctrine.serializer import serialize_to_asciidoc

        list_node = List(
            variant="ordered",
            marker=".",
            items=[
                ListItem(marker=".", principal=[Text("Item A")]),
                ListItem(marker=".", principal=[Text("Item B")]),
            ],
            numeration="upperroman",
            start=4,
            reversed=True,
        )
        doc = Document(blocks=[list_node])
        output = serialize_to_asciidoc(doc)
        self.assertEqual(
            output, "[upperroman, start=4, %reversed]\n. Item A\n. Item B\n"
        )

    def test_checklist_items_serialization(self):
        source = "* [ ] Unchecked item\n* [x] Checked item\n"
        self._assert_roundtrip(source)

    def test_indexterm_macro_serialization(self):
        from asciidoctrine.nodes import Document, IndexTerm, Paragraph, Text
        from asciidoctrine.serializer import serialize_to_asciidoc

        # 1 term
        doc1 = Document(
            blocks=[
                Paragraph(
                    inlines=[Text("See "), IndexTerm(terms=["solo"]), Text(" here.")]
                )
            ]
        )
        self.assertEqual(serialize_to_asciidoc(doc1), "See indexterm:[solo] here.\n")

        # 2 terms
        doc2 = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(terms=["first", "second"]),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(
            serialize_to_asciidoc(doc2), "See indexterm:[first,second] here.\n"
        )

        # 3 terms
        doc3 = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(terms=["first", "second", "third"]),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(
            serialize_to_asciidoc(doc3),
            "See indexterm:[first,second,third] here.\n",
        )

        # Quoted comma term
        doc_q = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(terms=["knight", "Arthur, King"]),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(
            serialize_to_asciidoc(doc_q),
            'See indexterm:[knight,"Arthur, King"] here.\n',
        )

    def test_indexterm_flow_double_serialization(self):
        from asciidoctrine.nodes import Document, IndexTerm, Paragraph, Text
        from asciidoctrine.serializer import serialize_to_asciidoc

        doc = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(
                            terms=["visible entry"],
                            variant="flow_double",
                            inlines=[Text("visible entry")],
                        ),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(serialize_to_asciidoc(doc), "See ((visible entry)) here.\n")

    def test_indexterm_flow_triple_serialization(self):
        from asciidoctrine.nodes import Document, IndexTerm, Paragraph, Text
        from asciidoctrine.serializer import serialize_to_asciidoc

        # 1 term
        doc1 = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(terms=["solo"], variant="flow_triple"),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(serialize_to_asciidoc(doc1), "See (((solo))) here.\n")

        # 2 terms
        doc2 = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(terms=["pair", "second"], variant="flow_triple"),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(serialize_to_asciidoc(doc2), "See (((pair, second))) here.\n")

        # 3 terms
        doc3 = Document(
            blocks=[
                Paragraph(
                    inlines=[
                        Text("See "),
                        IndexTerm(terms=["t1", "t2", "t3"], variant="flow_triple"),
                        Text(" here."),
                    ]
                )
            ]
        )
        self.assertEqual(serialize_to_asciidoc(doc3), "See (((t1, t2, t3))) here.\n")

    def test_indexterm_roundtrips(self):
        self._assert_roundtrip("See indexterm:[primary] here.\n")
        self._assert_roundtrip("See indexterm:[primary,secondary] here.\n")
        self._assert_roundtrip("See indexterm:[primary,secondary,tertiary] here.\n")
        self._assert_roundtrip("See ((visible entry)) here.\n")
        self._assert_roundtrip("See (((primary))) here.\n")
        self._assert_roundtrip("See (((primary, secondary, tertiary))) here.\n")

    def test_parse_and_serialize_api(self):
        source = "= My Document\n\nFirst paragraph.\n"
        doc = parse_to_ast(source)
        self.assertEqual(doc.name, "document")
        out = serialize_to_asciidoc(doc)
        self.assertIn("= My Document", out)
        self.assertIn("First paragraph.", out)
        doc2 = parse_to_ast(out)
        self.assertEqual(doc2.name, "document")
        self.assertEqual(len(doc2.blocks), 1)

    def test_verse_roundtrip(self):
        source_delimited = (
            "[verse, Carl Sandburg, Fog]\n"
            "____\n"
            "The fog comes\n"
            "on little cat feet.\n"
            "____\n"
        )
        self._assert_roundtrip(source_delimited)

        source_paragraph = (
            "[verse, Carl Sandburg, Fog]\nThe fog comes\non little cat feet.\n"
        )
        self._assert_roundtrip(source_paragraph)

    def test_collapsible_roundtrip(self):
        source = ".Details\n[%collapsible]\n====\nCollapsible content.\n====\n"
        self._assert_roundtrip(source)

    def test_open_block_tilde_roundtrip(self):
        source = "~~~~\nInside open block.\n~~~~\n"
        self._assert_roundtrip(source)

    def test_callout_list_roundtrip(self):
        source = "[source,python]\n----\nprint('hello') <1>\n----\n<1> Prints hello\n"
        self._assert_roundtrip(source)

    def test_discrete_heading_roundtrip(self):
        source = "= Doc\n\n[discrete]\n== Floating Heading\n\nParagraph.\n"
        self._assert_roundtrip(source)

    def test_block_stem_roundtrip(self):
        self._assert_roundtrip("[stem]\n++++\nx+y\n++++\n")

    def test_block_macros_with_attributes_roundtrip(self):
        source = (
            'image::sunset.jpg[Sunset, 300, 200, title="A sunset"]\n\n'
            "video::movie.mp4[width=640, start=60, options=autoplay]\n\n"
            "audio::sound.mp3[options=autoplay]\n\n"
            "toc::[levels=2]\n"
        )
        self._assert_roundtrip(source)

    def test_inlines_extended_roundtrip(self):
        source = (
            "Formatted: *bold* and **unconstrained**, _italic_ and __unconstrained__,\n"
            "`code` and ``unconstrained``, #mark# and ##unconstrained##,\n"
            "superscript e=mc^2^ and subscript H~2~O,\n"
            "\"`double curved`\" and '`single curved`',\n"
            "links https://example.com[Example] and xref <<my-target, My Target>>.\n"
        )
        self._assert_roundtrip(source)

    def test_corpus_sample_roundtrip(self):
        corpus_path = "vendor/asciidoctor-doctest/CHANGELOG.adoc"
        if os.path.exists(corpus_path):
            with open(corpus_path, encoding="utf-8") as f:
                content = f.read()
            doc = parse_to_ast(content)
            serialized = serialize_to_asciidoc(doc)
            doc2 = parse_to_ast(serialized)
            self.assertEqual(doc2.name, doc.name)
            self.assertEqual(len(doc2.blocks), len(doc.blocks))

    def test_docs_sample_roundtrip(self):
        doc_path = "docs/index.adoc"
        if os.path.exists(doc_path):
            with open(doc_path, encoding="utf-8") as f:
                content = f.read()
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", category=DeprecationWarning)
                doc = parse_to_ast(content)
                serialized = serialize_to_asciidoc(doc)
                doc2 = parse_to_ast(serialized)
            self.assertEqual(doc2.name, doc.name)
            self.assertEqual(len(doc2.blocks), len(doc.blocks))

    def test_section_title_without_duplicate_block_title_and_heading_metadata(self):
        from asciidoctrine.nodes import DiscreteHeading, Document, Section, Text, Title

        list_title_section = Section(
            level=2, title=[Text("My"), Text(" Section")], blocks=[]
        )
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[list_title_section])),
            "=== My Section\n",
        )

        str_title_section = Section(level=2, title="Plain Title", blocks=[])
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[str_title_section])),
            "=== Plain Title\n",
        )

        fallback_section = Section(
            level=None, title=Title([Text("Fallback")]), blocks=[]
        )
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[fallback_section])),
            "== Fallback\n",
        )

        # Parsed section round-trip must not emit duplicate .Title line
        parsed_sec = parse_to_ast("== Section Title\n\nBody.\n")
        self.assertEqual(
            serialize_to_asciidoc(parsed_sec), "== Section Title\n\nBody.\n"
        )

        id_heading = DiscreteHeading(level=2, title=Title([Text("Floating")]))
        id_heading.attributes = {"id": "float-id", "foo": "bar"}
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[id_heading])),
            "[[float-id]]\n[discrete,foo=bar]\n=== Floating\n",
        )

        fallback_heading = DiscreteHeading(level=None, title=Title([Text("Fallback")]))
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[fallback_heading])),
            "[discrete]\n== Fallback\n",
        )

        str_heading = DiscreteHeading(level=2, title="Str Head")
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[str_heading])),
            "[discrete]\n=== Str Head\n",
        )

        bool_heading = DiscreteHeading(level=2, title=Title([Text("Bool")]))
        bool_heading.attributes = {"breakable": True}
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[bool_heading])),
            "[discrete,breakable]\n=== Bool\n",
        )

        quoted_heading = DiscreteHeading(level=2, title=Title([Text("Quoted")]))
        quoted_heading.attributes = {"caption": "Hello World"}
        self.assertEqual(
            serialize_to_asciidoc(Document(blocks=[quoted_heading])),
            '[discrete,caption="Hello World"]\n=== Quoted\n',
        )

    def test_macro_attribute_boolean_positional_and_default_first_attr_serialization(
        self,
    ):
        from asciidoctrine.nodes import Audio, Image, Listing, Toc, Video

        image = Image(target="sunset.jpg", attributes={"width": True})
        self.assertEqual(serialize_to_asciidoc(image), "image::sunset.jpg[width]\n")

        image_positional = Image(
            target="sunset.jpg", attributes={"positional": ["Alt text", "300"]}
        )
        self.assertEqual(
            serialize_to_asciidoc(image_positional),
            "image::sunset.jpg[Alt text, 300]\n",
        )

        image_no_alt = Image(target="sunset.jpg", attributes={"width": "300"})
        self.assertEqual(
            serialize_to_asciidoc(image_no_alt), "image::sunset.jpg[width=300]\n"
        )

        audio = Audio(target="sound.mp3", attributes={"autoplay": True})
        self.assertEqual(serialize_to_asciidoc(audio), "audio::sound.mp3[autoplay]\n")

        video = Video(target="movie.mp4", attributes={"controls": True})
        self.assertEqual(serialize_to_asciidoc(video), "video::movie.mp4[controls]\n")

        toc = Toc(attributes={"levels": True})
        self.assertEqual(serialize_to_asciidoc(toc), "toc::[levels]\n")

        listing = Listing(inlines=[], attributes={"title": "My Code"})
        self.assertEqual(serialize_to_asciidoc(listing), ".My Code\n----\n----\n")

    def test_inline_anchor_and_bibref_roundtrip(self):
        for src in (
            "See [[id, Custom Label]] here.\n",
            "See [[[pp, Pragmatic Programmer]]] here.\n",
            "See anchor:id[] here.\n",
            "See anchor:id[Custom, Label] here.\n",
        ):
            with self.subTest(source=src):
                ast = parse_to_ast(src)
                serialized = serialize_to_asciidoc(ast)
                self.assertEqual(serialized, src)
                self._assert_roundtrip(src)

    def test_sidebar_promotion_roundtrip(self):
        for src in (
            "[sidebar]\n====\nSidebar on example.\n====\n",
            "[sidebar]\n~~~~\nSidebar on open.\n~~~~\n",
            "[sidebar]\nSidebar on paragraph.\n",
            ".Sidebar Title\n[sidebar]\n====\nWith title.\n====\n",
        ):
            with self.subTest(source=src):
                ast = parse_to_ast(src)
                self.assertEqual(ast.blocks[0].name, "sidebar")
                serialized = serialize_to_asciidoc(ast)
                self.assertEqual(serialized, src)
                self._assert_roundtrip(src)

    def test_indented_literal_multiline_verbatim_and_listing_paragraph_roundtrip(self):
        cases = (
            ("  line 1\n    line 2\n", ["literal"]),
            ("  *verbatim* _text_\n", ["literal"]),
            ("  indented\n\nNormal\n", ["literal", "paragraph"]),
            ("----\ncode\n----\n\nLine 1\nLine 2\n", ["listing", "paragraph"]),
        )
        for src, expected_names in cases:
            with self.subTest(source=src):
                ast = parse_to_ast(src)
                self.assertEqual([b.name for b in ast.blocks], expected_names)
                self._assert_roundtrip(src)
