"""
Tests for block-level parsing in AsciiDoc.
"""

import os
import tempfile
import unittest

import pytest

from asciidoctrine import SourceSpan, serialize_to_asg
from asciidoctrine.lark_parser import parse_ast

pytestmark = pytest.mark.integration


class TestBlocks(unittest.TestCase):
    def setUp(self):
        self._temp_dir_obj = tempfile.TemporaryDirectory()
        self.base_dir = self._temp_dir_obj.name
        with open(os.path.join(self.base_dir, "included.adoc"), "w") as f:
            f.write("This is an *included* file.\n\n* With a list item.\n")

    def tearDown(self):
        self._temp_dir_obj.cleanup()

    def _strip_locations(self, node):
        """Recursively strip 'location' from ASG dict."""
        if isinstance(node, dict):
            node.pop("location", None)
            for value in node.values():
                self._strip_locations(value)
        elif isinstance(node, list):
            for item in node:
                self._strip_locations(item)
        return node

    def test_paragraph(self):
        source = "Hello, world.\n"
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        expected_ast = {
            "name": "document",
            "type": "block",
            "blocks": [
                {
                    "name": "paragraph",
                    "type": "block",
                    "inlines": [
                        {"name": "text", "type": "string", "value": "Hello, world."}
                    ],
                }
            ],
        }
        self.assertEqual(ast, expected_ast)

    def test_listing_delimiters_parameterized(self):
        cases = [
            ("----", "This is a literal block.\n"),
            ("-----", "listing\n"),
            ("------", "Another listing.\n"),
        ]
        for delimiter, content in cases:
            with self.subTest(delimiter=delimiter):
                source = f"{delimiter}\n{content}{delimiter}\n"
                ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
                listing = ast["blocks"][0]
                self.assertEqual(listing["name"], "listing")
                self.assertEqual(listing["form"], "delimited")
                self.assertEqual(listing["delimiter"], delimiter)
                self.assertEqual(listing["inlines"][0]["value"], content.strip())

    def test_ulist(self):
        source = "* one\n* two\n* three\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "list")
        self.assertEqual(ast["blocks"][0]["variant"], "unordered")
        self.assertEqual(len(ast["blocks"][0]["items"]), 3)

    def test_olist(self):
        source = "1. one\n2. two\n3. three\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "list")
        self.assertEqual(ast["blocks"][0]["variant"], "ordered")
        self.assertEqual(len(ast["blocks"][0]["items"]), 3)

    def test_list_continuation_parsing(self):
        source = (
            "* List item 1\n"
            "+\n"
            "This paragraph is continued under list item 1\n"
            "+\n"
            "This second paragraph is also continued!\n"
            "* List item 2\n"
            "** Nested list item 2a\n"
            "+\n"
            "This paragraph continues under 2a\n"
        )
        doc = parse_ast(source)
        ast = serialize_to_asg(doc)

        blocks = ast["blocks"]
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["name"], "list")

        items = blocks[0]["items"]
        self.assertEqual(len(items), 2)

        item1 = items[0]
        self.assertEqual(len(item1["blocks"]), 2)
        self.assertEqual(item1["blocks"][0]["name"], "paragraph")
        self.assertEqual(
            item1["blocks"][0]["inlines"][0]["value"],
            "This paragraph is continued under list item 1",
        )
        self.assertEqual(item1["blocks"][1]["name"], "paragraph")
        self.assertEqual(
            item1["blocks"][1]["inlines"][0]["value"],
            "This second paragraph is also continued!",
        )

        item2 = items[1]
        self.assertEqual(len(item2["blocks"]), 1)
        nested_list = item2["blocks"][0]
        self.assertEqual(nested_list["name"], "list")
        nested_item = nested_list["items"][0]
        self.assertEqual(nested_item["marker"], "**")

        self.assertEqual(len(nested_item["blocks"]), 1)
        self.assertEqual(nested_item["blocks"][0]["name"], "paragraph")
        self.assertEqual(
            nested_item["blocks"][0]["inlines"][0]["value"],
            "This paragraph continues under 2a",
        )

    def test_source_block_attributes(self):
        source = "[source,python]\n----\ndef foo(): pass\n----\n"
        ast = serialize_to_asg(parse_ast(source))
        literal = ast["blocks"][0]
        self.assertEqual(literal["name"], "listing")
        self.assertEqual(
            literal["attributes"],
            {
                "style": "source",
                "language": "python",
                "1": "source",
                "2": "python",
                "positional": ["source", "python"],
            },
        )

    def test_listing_metadata_properties(self):
        # 1. Inline title and attributes
        source = '[#my-id,source,python,title="My Title",doctest=True]\n----\ndef foo(): pass\n----\n'
        ast = parse_ast(source)
        node = ast.blocks[0]

        # Verify block type
        from asciidoctrine.nodes import Listing

        self.assertTrue(isinstance(node, Listing))

        # Verify programmatic properties
        self.assertEqual(node.id, "my-id")
        self.assertEqual(node.language, "python")
        self.assertEqual(node.style, "source")
        self.assertEqual(node.title_text, "My Title")
        self.assertEqual(node.attributes.get("doctest"), "True")

        # 2. Block-level title line style
        source_with_title_line = (
            ".Line Title\n[#my-id,source,python]\n----\ndef foo(): pass\n----\n"
        )
        ast_with_title_line = parse_ast(source_with_title_line)
        node_with_title_line = ast_with_title_line.blocks[0]
        self.assertEqual(node_with_title_line.title_text, "Line Title")

        # 3. Mutability of properties
        node.id = "new-id"
        node.language = "ruby"
        node.style = "listing"
        self.assertEqual(node.attributes.get("id"), "new-id")
        self.assertEqual(node.attributes.get("language"), "ruby")
        self.assertEqual(node.attributes.get("style"), "listing")

    def test_section_parsing(self):
        source = "== Section 1\n\nThis is the first section.\n"
        ast = serialize_to_asg(parse_ast(source))
        section = ast["blocks"][0]
        self.assertEqual(section["name"], "section")
        self.assertEqual(section["title"][0]["value"], "Section 1")

    def test_nested_lists(self):
        source = "* level 1\n** level 2\n* back to 1\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "list")

    def test_admonitions_parameterized(self):
        cases = [
            ("NOTE", "note", "This is a note."),
            ("TIP", "tip", "Here's a helpful tip."),
            ("IMPORTANT", "important", "Pay attention to this."),
            ("WARNING", "warning", "Be careful here."),
            ("CAUTION", "caution", "Proceed with caution."),
            ("  NOTE  ", "note", "Content with whitespace in label."),
        ]
        for label, variant, content in cases:
            with self.subTest(variant=variant):
                source = f"[{label}]\n====\n{content}\n====\n"
                ast = serialize_to_asg(parse_ast(source))
                self.assertEqual(ast["blocks"][0]["name"], "admonition")
                self.assertEqual(ast["blocks"][0]["variant"], variant)

    def test_admonition_with_list(self):
        source = (
            "[NOTE]\n====\nConsider these points:\n\n"
            "- First point\n- Second point\n====\n"
        )
        ast = serialize_to_asg(parse_ast(source))
        admonition = ast["blocks"][0]
        child_names = [c["name"] for c in admonition["blocks"]]
        self.assertIn("paragraph", child_names)
        self.assertIn("list", child_names)

    def test_admonition_empty(self):
        source = "[NOTE]\n====\n====\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "admonition")

    def test_admonition_nesting_parameterized(self):
        cases = [
            (
                "paragraphs",
                "[NOTE]\n====\nFirst paragraph.\n\nSecond paragraph.\n====\n",
                lambda self, ast: self.assertGreaterEqual(
                    len(
                        [
                            c
                            for c in ast["blocks"][0]["blocks"]
                            if c["name"] == "paragraph"
                        ]
                    ),
                    2,
                ),
            ),
            (
                "multiple",
                "[NOTE]\n====\nFirst note.\n====\n\n[WARNING]\n====\nA warning.\n====\n",
                lambda self, ast: self.assertEqual(
                    len([c for c in ast["blocks"] if c["name"] == "admonition"]), 2
                ),
            ),
            (
                "nested_admonition",
                "****\n[NOTE]\n====\nNote inside sidebar\n====\n****\n",
                lambda self, ast: self.assertEqual(
                    ast["blocks"][0]["blocks"][0]["name"], "admonition"
                ),
            ),
            (
                "nested_sidebar",
                "[TIP]\n====\n****\nSidebar inside tip\n****\n====\n",
                lambda self, ast: self.assertEqual(
                    ast["blocks"][0]["blocks"][0]["name"], "sidebar"
                ),
            ),
        ]
        for name, source, validator in cases:
            with self.subTest(case=name):
                ast = serialize_to_asg(parse_ast(source))
                validator(self, ast)

    def test_admonition_with_literal_block(self):
        source = (
            "[TIP]\n====\nHere's some code:\n\n----\ndef hello():\n"
            '    print("world")\n----\n====\n'
        )
        ast = serialize_to_asg(parse_ast(source))
        admonition = ast["blocks"][0]
        child_names = [c["name"] for c in admonition["blocks"]]
        self.assertIn("paragraph", child_names)
        self.assertIn("listing", child_names)

    def test_admonition_in_section(self):
        source = "== Section Title\n\n[NOTE]\n====\nNote in a section.\n====\n"
        ast = serialize_to_asg(parse_ast(source))
        section = ast["blocks"][0]
        admonitions = [c for c in section["blocks"] if c["name"] == "admonition"]
        self.assertGreaterEqual(len(admonitions), 1)

    def test_sidebar_basic(self):
        source = "****\nThis is a sidebar.\n****\n"
        ast = serialize_to_asg(parse_ast(source))
        sidebar = ast["blocks"][0]
        self.assertEqual(sidebar["name"], "sidebar")
        self.assertEqual(
            sidebar["blocks"][0]["inlines"][0]["value"], "This is a sidebar."
        )

    def test_sidebar_nested_content(self):
        source = "****\nSidebar paragraph.\n\n- List item\n\n----\ncode\n----\n****\n"
        ast = serialize_to_asg(parse_ast(source))
        sidebar = ast["blocks"][0]
        self.assertEqual(sidebar["name"], "sidebar")
        child_names = [c["name"] for c in sidebar["blocks"]]
        self.assertIn("paragraph", child_names)
        self.assertIn("list", child_names)
        self.assertIn("listing", child_names)

    def test_sidebar_empty(self):
        source = "****\n****\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "sidebar")

    def test_sidebar_multiple(self):
        source = "****\nContent 1\n****\n\n****\nContent 2\n****\n"
        ast = serialize_to_asg(parse_ast(source))
        sidebars = [c for c in ast["blocks"] if c["name"] == "sidebar"]
        self.assertEqual(len(sidebars), 2)

    def test_example_block_basic(self):
        source = "====\nThis is an example block.\n====\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "example")

    def test_example_block_nesting(self):
        source = "====\n****\nSidebar in example\n****\n====\n"
        ast = serialize_to_asg(parse_ast(source))
        example = ast["blocks"][0]
        self.assertEqual(example["blocks"][0]["name"], "sidebar")

    def test_nested_examples_variable_length(self):
        source = "=====\n====\nnested\n====\n=====\n"
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(ast["blocks"][0]["name"], "example")
        self.assertEqual(ast["blocks"][0]["blocks"][0]["name"], "example")

    def test_admonition_vs_example(self):
        source_adm = "[NOTE]\n====\nNote content\n====\n"
        ast_adm = serialize_to_asg(parse_ast(source_adm))
        self.assertEqual(ast_adm["blocks"][0]["name"], "admonition")

        source_ex = "====\nExample content\n====\n"
        ast_ex = serialize_to_asg(parse_ast(source_ex))
        self.assertEqual(ast_ex["blocks"][0]["name"], "example")

    def test_attribute_entry(self):
        source = ":author: Michael Bernstein\n\n"
        ast = serialize_to_asg(parse_ast(source))
        attr = ast["blocks"][0]
        self.assertEqual(attr["name"], "attribute_entry")
        self.assertEqual(attr["attribute_name"], "author")
        self.assertEqual(attr["value"], "Michael Bernstein")

    def test_attribute_entry_empty(self):
        source = ":myattr:\n\n"
        ast = serialize_to_asg(parse_ast(source))
        attr = ast["blocks"][0]
        self.assertEqual(attr["name"], "attribute_entry")
        self.assertEqual(attr["attribute_name"], "myattr")
        self.assertEqual(attr["value"], "")

    def test_nested_description_list(self):
        source = "Operating Systems::\n  Linux:::\n    Fedora::\n      Desktop\n"
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        expected = {
            "name": "document",
            "type": "block",
            "blocks": [
                {
                    "name": "descriptionList",
                    "type": "block",
                    "items": [
                        {
                            "name": "descriptionListItem",
                            "type": "block",
                            "terms": [
                                {
                                    "name": "descriptionListTerm",
                                    "type": "inline",
                                    "inlines": [
                                        {
                                            "name": "text",
                                            "type": "string",
                                            "value": "Operating Systems",
                                        }
                                    ],
                                }
                            ],
                            "blocks": [
                                {
                                    "name": "descriptionList",
                                    "type": "block",
                                    "items": [
                                        {
                                            "name": "descriptionListItem",
                                            "type": "block",
                                            "terms": [
                                                {
                                                    "name": "descriptionListTerm",
                                                    "type": "inline",
                                                    "inlines": [
                                                        {
                                                            "name": "text",
                                                            "type": "string",
                                                            "value": "Linux",
                                                        }
                                                    ],
                                                }
                                            ],
                                            "blocks": [
                                                {
                                                    "name": "descriptionList",
                                                    "type": "block",
                                                    "items": [
                                                        {
                                                            "name": "descriptionListItem",
                                                            "type": "block",
                                                            "terms": [
                                                                {
                                                                    "name": "descriptionListTerm",
                                                                    "type": "inline",
                                                                    "inlines": [
                                                                        {
                                                                            "name": "text",
                                                                            "type": "string",
                                                                            "value": "Fedora",
                                                                        }
                                                                    ],
                                                                }
                                                            ],
                                                            "blocks": [
                                                                {
                                                                    "name": "paragraph",
                                                                    "type": "block",
                                                                    "inlines": [
                                                                        {
                                                                            "name": "text",
                                                                            "type": "string",
                                                                            "value": "Desktop",
                                                                        }
                                                                    ],
                                                                }
                                                            ],
                                                        }
                                                    ],
                                                }
                                            ],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        self.assertEqual(ast, expected)

    def test_advanced_table_cells(self):
        source = """
[cols="1,1"]
|===
| cell 1 | cell 2
2+^s| merged bold
|===
"""
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        table = ast["blocks"][0]
        self.assertEqual(table["name"], "table")

        # Row 1
        row1 = table["rows"][0]
        self.assertEqual(len(row1["cells"]), 2)
        cell1 = row1["cells"][0]
        self.assertEqual(cell1.get("colspan", 1), 1)
        self.assertEqual(cell1.get("rowspan", 1), 1)

        # Row 2
        row2 = table["rows"][1]
        self.assertEqual(len(row2["cells"]), 1)
        merged_cell = row2["cells"][0]
        self.assertEqual(merged_cell["colspan"], 2)
        self.assertEqual(merged_cell.get("rowspan", 1), 1)
        self.assertEqual(merged_cell["halign"], "center")
        self.assertEqual(merged_cell["halign"], "center")
        self.assertEqual(merged_cell["style"], "s")

    def test_block_positional_attributes(self):
        source = """
[source,python,my-custom-test]
----
print("hello")
----
"""
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "listing")
        # Legacy mappings
        self.assertEqual(block["attributes"]["style"], "source")
        self.assertEqual(block["attributes"]["language"], "python")
        # 1-based string keys
        self.assertEqual(block["attributes"]["1"], "source")
        self.assertEqual(block["attributes"]["2"], "python")
        self.assertEqual(block["attributes"]["3"], "my-custom-test")
        # Positional list key
        self.assertEqual(
            block["attributes"]["positional"], ["source", "python", "my-custom-test"]
        )

    def test_block_positional_attributes_with_empty_slots(self):
        source = """
[, ,third-val]
====
Empty slots test
====
"""
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        block = ast["blocks"][0]
        self.assertEqual(block["attributes"]["3"], "third-val")
        self.assertNotIn("1", block["attributes"])
        self.assertNotIn("2", block["attributes"])
        self.assertEqual(block["attributes"]["positional"], ["third-val"])

    def test_block_positional_attributes_mixed(self):
        source = """
[source,foo=bar,python]
----
print("mixed")
----
"""
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        block = ast["blocks"][0]
        self.assertEqual(block["attributes"]["1"], "source")
        self.assertEqual(block["attributes"]["foo"], "bar")
        self.assertEqual(block["attributes"]["3"], "python")
        self.assertNotIn("2", block["attributes"])
        self.assertEqual(block["attributes"]["positional"], ["source", "python"])

    def test_consecutive_block_attributes_merging(self):
        source = """
[.role-one]
[source,python]
----
print("test")
----
"""
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "listing")
        self.assertEqual(block["attributes"]["role"], "role-one")
        self.assertEqual(block["attributes"]["style"], "source")
        self.assertEqual(block["attributes"]["language"], "python")

    def test_consecutive_block_attributes_merging_three_lines(self):
        source = """
[#my-id]
[.role-one]
[source,python]
----
print("test")
----
"""
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "listing")
        self.assertEqual(block["attributes"]["id"], "my-id")
        self.assertEqual(block["attributes"]["role"], "role-one")
        self.assertEqual(block["attributes"]["style"], "source")
        self.assertEqual(block["attributes"]["language"], "python")

    def test_missing_trailing_newline(self):
        # Paragraph lacking trailing newline
        source1 = "= Document\n\nParagraph content"
        ast1 = self._strip_locations(serialize_to_asg(parse_ast(source1)))
        self.assertEqual(ast1["blocks"][0]["name"], "paragraph")
        self.assertEqual(ast1["blocks"][0]["inlines"][0]["value"], "Paragraph content")

        # Listing block lacking trailing newline
        source2 = "= Document\n\n[source,python]\n----\nx = 1\n----"
        ast2 = self._strip_locations(serialize_to_asg(parse_ast(source2)))
        self.assertEqual(ast2["blocks"][0]["name"], "listing")

    def test_invalid_syntax_raises_asciidoc_syntax_error(self):
        from unittest.mock import patch

        from lark.exceptions import UnexpectedInput

        from asciidoctrine import AsciiDocSyntaxError, parse_ast

        # Create a mock UnexpectedInput exception
        class MockUnexpectedInput(UnexpectedInput):
            def __init__(self):
                self.line = 5
                self.column = 10

            def get_context(self, text, span=40):
                return "mock_context_info"

        with patch("lark.Lark.parse", side_effect=MockUnexpectedInput()):
            with self.assertRaises(AsciiDocSyntaxError) as context:
                parse_ast("== dummy source\n")

        err = context.exception
        self.assertEqual(err.line, 5)
        self.assertEqual(err.column, 10)
        self.assertEqual(err.context, "mock_context_info")
        self.assertIn("Syntax error at line 5, column 10", str(err))

    def test_inline_colons_not_dlist(self):
        source = "A node representing an `include::` directive.\n"
        ast = self._strip_locations(serialize_to_asg(parse_ast(source)))
        expected_ast = {
            "name": "document",
            "type": "block",
            "blocks": [
                {
                    "name": "paragraph",
                    "type": "block",
                    "inlines": [
                        {
                            "name": "text",
                            "type": "string",
                            "value": "A node representing an ",
                        },
                        {
                            "name": "span",
                            "type": "inline",
                            "variant": "code",
                            "form": "constrained",
                            "inlines": [
                                {"name": "text", "type": "string", "value": "include::"}
                            ],
                        },
                        {"name": "text", "type": "string", "value": " directive."},
                    ],
                }
            ],
        }
        self.assertEqual(ast, expected_ast)

    def test_open_blocks_parsing(self):
        import warnings

        # 1. Legacy open block
        legacy_source = "--\nLegacy open block content.\n--\n"
        with self.assertWarns(DeprecationWarning):
            legacy_ast = serialize_to_asg(parse_ast(legacy_source))
        self.assertEqual(legacy_ast["blocks"][0]["name"], "open")
        self.assertEqual(legacy_ast["blocks"][0]["delimiter"], "--")
        self.assertEqual(legacy_ast["blocks"][0]["blocks"][0]["name"], "paragraph")

        # 2. Standard SDR-1 open block (4 tildes)
        standard_source = "~~~~\nStandard open block content.\n~~~~\n"
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            standard_ast = serialize_to_asg(parse_ast(standard_source))
            deprecation_warnings = [
                warn
                for warning in w
                if (warn := getattr(warning, "message", warning))
                and issubclass(warning.category, DeprecationWarning)
            ]
            self.assertEqual(len(deprecation_warnings), 0)
        self.assertEqual(standard_ast["blocks"][0]["name"], "open")
        self.assertEqual(standard_ast["blocks"][0]["delimiter"], "~~~~")

        # 3. Long SDR-1 open block (7 tildes)
        long_source = "~~~~~~~\nLong open block.\n~~~~~~~\n"
        long_ast = serialize_to_asg(parse_ast(long_source))
        self.assertEqual(long_ast["blocks"][0]["name"], "open")
        self.assertEqual(long_ast["blocks"][0]["delimiter"], "~~~~~~~")

        # 4. Nested open blocks of varying length
        nested_source = "~~~~~~\n~~~~\nNested content\n~~~~\n~~~~~~\n"
        nested_ast = serialize_to_asg(parse_ast(nested_source))
        self.assertEqual(nested_ast["blocks"][0]["name"], "open")
        self.assertEqual(nested_ast["blocks"][0]["delimiter"], "~~~~~~")
        inner_open = nested_ast["blocks"][0]["blocks"][0]
        self.assertEqual(inner_open["name"], "open")
        self.assertEqual(inner_open["delimiter"], "~~~~")
        self.assertEqual(inner_open["blocks"][0]["name"], "paragraph")

        # 5. Nesting legacy inside standard and vice-versa
        mixed_nest_source = "~~~~\n--\nMixed nesting\n--\n~~~~\n"
        with self.assertWarns(DeprecationWarning):
            mixed_nest_ast = serialize_to_asg(parse_ast(mixed_nest_source))
        self.assertEqual(mixed_nest_ast["blocks"][0]["name"], "open")
        self.assertEqual(mixed_nest_ast["blocks"][0]["delimiter"], "~~~~")
        self.assertEqual(mixed_nest_ast["blocks"][0]["blocks"][0]["name"], "open")
        self.assertEqual(mixed_nest_ast["blocks"][0]["blocks"][0]["delimiter"], "--")

    def test_complex_code_listing_block(self):
        """
        Verify that a listing block containing complex python code with backticks,
        underscores, and asterisks is parsed as a single listing block,
        and is NOT split into normal paragraph/literal blocks.
        """
        source = """[source,python]
----
import sys
from typing import Dict, List, Any
from asciidoctrine import parse_to_ast
from asciidoctrine.resolver import ASGResolver

class MarkdownRenderer:
    \"\"\"
    A custom visitor class that traverses an AsciiDoctrine ASG dictionary
    and compiles it into standard Markdown.
    \"\"\"

    def render(self, node: Dict[str, Any]) -> str:
        if not node:
            return ""

        node_name = node.get("name", "")
        # Dynamically dispatch to render_<node_name> if it exists
        method_name = f"render_{node_name}"
        visitor = getattr(self, method_name, self.generic_render)
        return visitor(node)

    def generic_render(self, node: Dict[str, Any]) -> str:
        # Fallback for unhandled nodes: render child blocks if present
        result = []
        for block in node.get("blocks", []):
            result.append(self.render(block))
        return "\\n\\n".join(result)

    def render_document(self, node: Dict[str, Any]) -> str:
        # Render all children blocks in the document
        blocks = [self.render(b) for b in node.get("blocks", [])]
        return "\\n\\n".join(b for b in blocks if b)

    def render_section(self, node: Dict[str, Any]) -> str:
        # ASG sections have a "level" integer and a "title" list of inline nodes
        level = node.get("level", 1)
        # Markdown headings use '#' prefixes matching the level
        header_prefix = "#" * level

        # Render the section title inlines
        title_inlines = node.get("title", [])
        title_text = "".join(self.render(inline) for inline in title_inlines)

        # Render child blocks of this section
        child_blocks = [self.render(b) for b in node.get("blocks", [])]
        rendered_children = "\\n\\n".join(b for b in child_blocks if b)

        return f"{header_prefix} {title_text}\\n\\n{rendered_children}".strip()

    def render_paragraph(self, node: Dict[str, Any]) -> str:
        # Render all inline children inside the paragraph
        inlines = [self.render(i) for i in node.get("inlines", [])]
        return "".join(inlines)

    def render_text(self, node: Dict[str, Any]) -> str:
        # Simple leaf text node
        return node.get("value", "")

    def render_span(self, node: Dict[str, Any]) -> str:
        # Spans represent formatting wraps like bold, italic, or monospace
        variant = node.get("variant", "text")
        inlines = [self.render(i) for i in node.get("inlines", [])]
        content = "".join(inlines)

        if variant == "strong":
            return f"**{content}**"
        elif variant == "emphasis":
            return f"*{content}*"
        elif variant == "code":
            return f"`{content}`"
        return content

    def render_listing(self, node: Dict[str, Any]) -> str:
        # Listing/source block representation
        lang = node.get("attributes", {}).get("language", "")
        # Listing contents are list of inline text nodes
        inlines = [self.render(i) for i in node.get("inlines", [])]
        code_content = "".join(inlines).strip()
        return f"```{lang}\\n{code_content}\\n```"

    def render_list(self, node: Dict[str, Any]) -> str:
        # Unordered or ordered list container
        variant = node.get("variant", "unordered")
        items = [self.render_list_item(item, variant, i) for i, item in enumerate(node.get("items", []))]
        return "\\n".join(items)

    def render_list_item(self, item: Dict[str, Any], variant: str, index: int) -> str:
        # Render principal text content of list item
        principal_nodes = item.get("principal", [])
        principal_text = "".join(self.render(p) for principal_nodes in principal_nodes for p in (principal_nodes if isinstance(principal_nodes, list) else [principal_nodes]))
        
        # Render any nested sub-blocks inside list item
        sub_blocks = [self.render(b) for b in item.get("blocks", [])]
        rendered_sub = "\\n  ".join(b for b in sub_blocks if b)
        
        prefix = "1." if variant == "ordered" else "*"
        item_text = f"{prefix} {principal_text}"
        if rendered_sub:
            item_text += f"\\n  {rendered_sub}"
        return item_text
----
"""
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(len(ast["blocks"]), 1)
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "listing")
        self.assertEqual(block["form"], "delimited")
        self.assertEqual(block["attributes"]["language"], "python")

    def test_nested_listing_different_lengths(self) -> None:
        source = """[source,asciidoc]
-----
[source,python]
----
print("inner")
----
-----"""
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(len(ast["blocks"]), 1)
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "listing")
        self.assertEqual(block["attributes"]["style"], "source")
        self.assertEqual(block["attributes"]["language"], "asciidoc")
        self.assertEqual(block["delimiter"], "-----")
        self.assertIn(
            '[source,python]\n----\nprint("inner")\n----', block["inlines"][0]["value"]
        )

    def test_nested_literal_different_lengths(self) -> None:
        source = """[style=literal]
.....
[style=another]
....
inner literal
....
....."""
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(len(ast["blocks"]), 1)
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "literal")
        self.assertEqual(block["delimiter"], ".....")
        self.assertIn(
            "[style=another]\n....\ninner literal\n....", block["inlines"][0]["value"]
        )

    def test_nested_passthrough_different_lengths(self) -> None:
        source = """+++++
++++
inner passthrough
++++
+++++"""
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(len(ast["blocks"]), 1)
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "passthrough")
        self.assertEqual(block["delimiter"], "+++++")
        self.assertIn("++++\ninner passthrough\n++++", block["inlines"][0]["value"])

    def test_delimited_comments(self) -> None:
        # 1. Basic parsing
        source = """////
This is a comment.
It should be parsed.
////"""
        doc = parse_ast(source)
        ast = serialize_to_asg(doc)
        self.assertEqual(len(ast["blocks"]), 1)
        comment_block = ast["blocks"][0]
        self.assertEqual(comment_block["name"], "comment")
        self.assertEqual(comment_block["type"], "block")
        self.assertEqual(
            comment_block["value"], "This is a comment.\nIt should be parsed."
        )

        # 2. ASG resolution (comments should be filtered out)
        from asciidoctrine.resolver import SemanticResolver

        resolved_ast = serialize_to_asg(SemanticResolver().resolve(doc))
        self.assertEqual(len(resolved_ast["blocks"]), 0)

    def test_collapsible_block(self) -> None:
        source = """.Summary Title
[%collapsible]
====
This content is collapsible.
====
"""
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(len(ast["blocks"]), 1)
        block = ast["blocks"][0]
        self.assertEqual(block["name"], "collapsible")
        self.assertEqual(block["type"], "block")
        self.assertIsInstance(block["title"], list)
        self.assertEqual(block["title"][0]["value"], "Summary Title")
        self.assertEqual(block["blocks"][0]["name"], "paragraph")
        self.assertEqual(
            block["blocks"][0]["inlines"][0]["value"], "This content is collapsible."
        )

        # Test alternative syntax: style="collapsible"
        source2 = """[collapsible]
====
Alternative collapsible.
====
"""
        ast2 = serialize_to_asg(parse_ast(source2))
        self.assertEqual(ast2["blocks"][0]["name"], "collapsible")

    def test_extended_delimiters_parsing(self):
        source = """*****
Sidebar with 5 asterisks
*****

______
Quote with 6 underscores
______

~~~~~
Open block with 5 tildes
~~~~~
"""
        ast = serialize_to_asg(parse_ast(source))
        self.assertEqual(len(ast["blocks"]), 3)

        sb = ast["blocks"][0]
        self.assertEqual(sb["name"], "sidebar")
        self.assertEqual(sb["delimiter"], "*****")

        q = ast["blocks"][1]
        self.assertEqual(q["name"], "quote")
        self.assertEqual(q["delimiter"], "______")

        op = ast["blocks"][2]
        self.assertEqual(op["name"], "open")
        self.assertEqual(op["delimiter"], "~~~~~")

    def test_page_break(self):
        source = """First paragraph.

<<<

Second paragraph.
"""
        doc = parse_ast(source)
        ast = self._strip_locations(serialize_to_asg(doc))
        self.assertEqual(len(ast["blocks"]), 3)
        self.assertEqual(ast["blocks"][0]["name"], "paragraph")
        self.assertEqual(ast["blocks"][1]["name"], "page_break")
        self.assertEqual(ast["blocks"][1]["type"], "block")
        self.assertEqual(ast["blocks"][2]["name"], "paragraph")

        # Standalone page break
        source_standalone = "<<<\n"
        doc_standalone = parse_ast(source_standalone)
        ast_standalone = self._strip_locations(serialize_to_asg(doc_standalone))
        self.assertEqual(len(ast_standalone["blocks"]), 1)
        self.assertEqual(ast_standalone["blocks"][0]["name"], "page_break")
        self.assertEqual(ast_standalone["blocks"][0]["type"], "block")

        # Page break with longer delimiter (e.g. <<<<)
        source_long = "Para 1\n\n<<<<\n\nPara 2\n"
        doc_long = parse_ast(source_long)
        ast_long = self._strip_locations(serialize_to_asg(doc_long))
        self.assertEqual(len(ast_long["blocks"]), 3)
        self.assertEqual(ast_long["blocks"][1]["name"], "page_break")

        # Page break location tracking
        pb_node = doc.blocks[1]
        self.assertIsNotNone(pb_node.location)
        self.assertEqual(pb_node.location.start_line, 3)

        # ASG Resolver preserves page break
        from asciidoctrine.resolver import SemanticResolver

        resolved = serialize_to_asg(SemanticResolver().resolve(doc))
        self.assertEqual(len(resolved["blocks"]), 3)
        self.assertEqual(resolved["blocks"][1]["name"], "page_break")

    def test_quote_and_verse_attribution_and_citetitle(self):
        from asciidoctrine.resolver import SemanticResolver

        # 1. Delimited quote with positional attributes [quote, author, title]
        source_quote_pos = (
            '[quote, Antoine de Saint-Exupéry, "Airman\'s Odyssey"]\n'
            "____\n"
            "It is in the compelling zest of high adventure...\n"
            "____\n"
        )
        doc = parse_ast(source_quote_pos)
        ast = self._strip_locations(serialize_to_asg(doc))
        quote_node = ast["blocks"][0]
        self.assertEqual(quote_node["name"], "quote")
        self.assertEqual(quote_node["attribution"], "Antoine de Saint-Exupéry")
        self.assertEqual(quote_node["citetitle"], "Airman's Odyssey")

        asg = serialize_to_asg(SemanticResolver().resolve(doc))
        asg_quote = asg["blocks"][0]
        self.assertEqual(asg_quote["name"], "quote")
        self.assertEqual(asg_quote["attribution"], "Antoine de Saint-Exupéry")
        self.assertEqual(asg_quote["citetitle"], "Airman's Odyssey")

        # 2. Delimited quote with named attributes [attribution="...", citetitle="..."]
        source_quote_named = (
            '[attribution="Albert Einstein", citetitle="Relativity"]\n'
            "____\n"
            "Imagination is more important than knowledge.\n"
            "____\n"
        )
        doc_named = parse_ast(source_quote_named)
        asg_named = serialize_to_asg(SemanticResolver().resolve(doc_named))
        quote_named = asg_named["blocks"][0]
        self.assertEqual(quote_named["name"], "quote")
        self.assertEqual(quote_named["attribution"], "Albert Einstein")
        self.assertEqual(quote_named["citetitle"], "Relativity")

        # 3. Delimited verse with positional attributes [verse, author, title]
        source_verse_pos = (
            '[verse, Carl Sandburg, "Fog"]\n'
            "____\n"
            "The fog comes\n"
            "on little cat feet.\n"
            "____\n"
        )
        doc_verse = parse_ast(source_verse_pos)
        asg_verse = serialize_to_asg(SemanticResolver().resolve(doc_verse))
        verse_node = asg_verse["blocks"][0]
        self.assertEqual(verse_node["name"], "verse")
        self.assertEqual(verse_node["attribution"], "Carl Sandburg")
        self.assertEqual(verse_node["citetitle"], "Fog")

        # 4. Paragraph quote with positional attributes
        source_para_quote = (
            "[quote, Douglas Adams, The Hitchhiker's Guide to the Galaxy]\n"
            "Don't Panic.\n"
        )
        doc_pq = parse_ast(source_para_quote)
        asg_pq = serialize_to_asg(SemanticResolver().resolve(doc_pq))
        pq_node = asg_pq["blocks"][0]
        self.assertEqual(pq_node["name"], "quote")
        self.assertEqual(pq_node["attribution"], "Douglas Adams")
        self.assertEqual(pq_node["citetitle"], "The Hitchhiker's Guide to the Galaxy")

    def test_dlist_continuation_multiple_blocks(self):
        source = (
            "AST (Abstract Syntax Tree)::\n"
            "Raw hierarchical parse tree generated directly by Lark grammar rules.\n"
            "+\n"
            "It preserves concrete syntax tokens and source offsets before resolution.\n"
        )
        doc = parse_ast(source)
        ast = serialize_to_asg(doc)
        self.assertEqual(ast["blocks"][0]["name"], "descriptionList")
        item = ast["blocks"][0]["items"][0]
        self.assertEqual(len(item["blocks"]), 2)
        self.assertEqual(item["blocks"][0]["name"], "paragraph")
        self.assertEqual(
            item["blocks"][0]["inlines"][0]["value"],
            "Raw hierarchical parse tree generated directly by Lark grammar rules.",
        )
        self.assertEqual(item["blocks"][1]["name"], "paragraph")
        self.assertEqual(
            item["blocks"][1]["inlines"][0]["value"],
            "It preserves concrete syntax tokens and source offsets before resolution.",
        )

    def test_listing_block_inline_callouts_explicit(self):
        source = "[source,python]\n----\nimport os # <1>\nsys.exit(0) # <2> <3>\n----\n"
        doc = parse_ast(source)
        ast = self._strip_locations(serialize_to_asg(doc))
        listing = ast["blocks"][0]
        self.assertEqual(listing["name"], "listing")
        expected_inlines = [
            {"name": "text", "type": "string", "value": "import os"},
            {"name": "callout", "type": "inline", "value": 1},
            {"name": "text", "type": "string", "value": "\nsys.exit(0)"},
            {"name": "callout", "type": "inline", "value": 2},
            {"name": "callout", "type": "inline", "value": 3},
        ]
        self.assertEqual(listing["inlines"], expected_inlines)

    def test_listing_block_inline_callouts_auto_and_comments(self):
        source = (
            "----\n"
            "line 1 // <.>\n"
            "line 2 /* <5> */\n"
            "line 3 <!-- <.> -->\n"
            "line 4 <!--7-->\n"
            "----\n"
        )
        doc = parse_ast(source)
        ast = self._strip_locations(serialize_to_asg(doc))
        listing = ast["blocks"][0]
        self.assertEqual(listing["name"], "listing")
        expected_inlines = [
            {"name": "text", "type": "string", "value": "line 1"},
            {"name": "callout", "type": "inline", "value": 1},
            {"name": "text", "type": "string", "value": "\nline 2"},
            {"name": "callout", "type": "inline", "value": 5},
            {"name": "text", "type": "string", "value": "\nline 3"},
            {"name": "callout", "type": "inline", "value": 6},
            {"name": "text", "type": "string", "value": "\nline 4"},
            {"name": "callout", "type": "inline", "value": 7},
        ]
        self.assertEqual(listing["inlines"], expected_inlines)

    def test_table_with_asciidoc_cells_containing_listing_blocks(self):
        source = """[cols="1,1"]
|===
| Problematic | Correct

a|
[source,python]
----
def foo():
    pass
----

a|
[source,python]
----
def bar():
    pass
----
|===
"""
        doc = parse_ast(source)
        ast = self._strip_locations(serialize_to_asg(doc))
        self.assertEqual(len(ast["blocks"]), 1)
        table = ast["blocks"][0]
        self.assertEqual(table["name"], "table")
        self.assertEqual(len(table["rows"]), 2)
        # Row 1 has 2 header/text cells
        row1 = table["rows"][0]
        self.assertEqual(len(row1["cells"]), 2)
        # Row 2 has 2 AsciiDoc cells containing listing blocks
        row2 = table["rows"][1]
        self.assertEqual(len(row2["cells"]), 2)
        cell1 = row2["cells"][0]
        self.assertEqual(cell1["style"], "a")
        self.assertEqual(len(cell1["blocks"]), 1)
        self.assertEqual(cell1["blocks"][0]["name"], "listing")
        cell2 = row2["cells"][1]
        self.assertEqual(cell2["style"], "a")
        self.assertEqual(len(cell2["blocks"]), 1)
        self.assertEqual(cell2["blocks"][0]["name"], "listing")


if __name__ == "__main__":
    unittest.main()


def test_parsed_listing_block_callouts():
    """Integration: callout markers inside a real parsed listing block are correctly split."""
    source = (
        "[source,ruby]\n"
        "----\n"
        "require 'json' # <1>\n"
        "puts JSON.generate({ok: true}) # <2>\n"
        "----\n"
    )
    doc = parse_ast(source)
    listing = doc.blocks[0]
    assert len(listing.inlines) == 4
    assert listing.inlines[0].value == "require 'json'"
    assert listing.inlines[1].value == 1
    assert listing.inlines[2].value == "\nputs JSON.generate({ok: true})"
    assert listing.inlines[3].value == 2
    assert listing.callouts == {1: [1], 2: [2]}
    assert listing.stripped_code == "require 'json'\nputs JSON.generate({ok: true})"


def test_table_inside_listing_block_remains_literal():
    from asciidoctrine.nodes import Listing

    content = """[source,asciidoc]
----
[cols="1,2"]
|===
| A | B
| 1 | 2
|===
----"""
    doc = parse_ast(content)
    assert len(doc.blocks) == 1
    assert isinstance(doc.blocks[0], Listing)
    assert "|===" in doc.blocks[0].code
    assert "ASCIIDOCTRINE_OUTER" not in doc.blocks[0].code


def test_table_inside_literal_block_remains_literal():
    from asciidoctrine.nodes import Literal

    content = """....
|===
| A | B
|===
...."""
    doc = parse_ast(content)
    assert len(doc.blocks) == 1
    assert isinstance(doc.blocks[0], Literal)
    assert "|===" in doc.blocks[0].code
    assert "ASCIIDOCTRINE_OUTER" not in doc.blocks[0].code


def test_table_inside_passthrough_block_remains_literal():
    from asciidoctrine.nodes import Passthrough

    content = """++++
|===
| A | B
|===
++++"""
    doc = parse_ast(content)
    assert len(doc.blocks) == 1
    assert isinstance(doc.blocks[0], Passthrough)
    assert "|===" in doc.blocks[0].inlines[0].value
    assert "ASCIIDOCTRINE_OUTER" not in doc.blocks[0].inlines[0].value


def test_two_tables_separated_by_sections_not_merged():
    from asciidoctrine.nodes import Section, Table

    content = """|===
| A | B
| 1 | 2
|===

== Middle Section

Some prose without pipes.

|===
| C | D
| 3 | 4
|===
"""
    doc = parse_ast(content)
    assert len(doc.blocks) == 2
    assert isinstance(doc.blocks[0], Table)
    assert len(doc.blocks[0].rows) == 2
    assert isinstance(doc.blocks[1], Section)
    assert any(isinstance(b, Table) for b in doc.blocks[1].blocks)


def test_table_cell_unescapes_escaped_pipe():
    from asciidoctrine.nodes import Table

    content = """|===
| Type | Desc
| `str \\| None` | Optional string
|===
"""
    doc = parse_ast(content)
    assert isinstance(doc.blocks[0], Table)
    cell = doc.blocks[0].rows[1].cells[0]
    code_node = cell.blocks[0].inlines[0]
    assert code_node.inlines[0].value == "str | None"


def test_ordered_list_with_leading_dots_not_eaten_as_titles():
    text = ". Item 1\n. Item 2\n. Item 3\n. Item 4\n"
    ast = parse_ast(text)
    assert len(ast.blocks) == 1
    assert ast.blocks[0].name == "list"
    assert ast.blocks[0].variant == "ordered"
    assert len(ast.blocks[0].items) == 4
    assert ast.blocks[0].title is None
    for item in ast.blocks[0].items:
        assert item.title is None


def test_indented_continuation_merged_into_unordered_list_item_principal():
    """Contiguous indented line directly following a ulist marker is folded
    into the list item's principal text (AsciiDoc spec: Multiline principal text)."""
    text = "* Item 1\n  continuation of item 1\n* Item 2\n"
    ast = parse_ast(text)
    # List is intact — not broken into multiple top-level lists
    assert len(ast.blocks) == 1
    assert ast.blocks[0].name == "list"
    assert len(ast.blocks[0].items) == 2
    item1 = ast.blocks[0].items[0]
    # Continuation line is in principal, NOT in blocks
    assert item1.blocks == []
    principal_text = "".join(n.value for n in item1.principal if hasattr(n, "value"))
    assert "Item 1" in principal_text
    assert "continuation of item 1" in principal_text


def test_indented_continuation_merged_into_ordered_list_item_principal():
    """Contiguous indented line directly following an olist marker is folded
    into the list item's principal text."""
    text = ". Item 1\n  continuation of item 1\n. Item 2\n"
    ast = parse_ast(text)
    assert len(ast.blocks) == 1
    assert ast.blocks[0].name == "list"
    assert ast.blocks[0].variant == "ordered"
    assert len(ast.blocks[0].items) == 2
    item1 = ast.blocks[0].items[0]
    assert item1.blocks == []
    principal_text = "".join(n.value for n in item1.principal if hasattr(n, "value"))
    assert "Item 1" in principal_text
    assert "continuation of item 1" in principal_text


def test_multiple_indented_continuations_merged_into_list_item_principal():
    """Multiple consecutive indented continuation lines are all folded into
    principal, joined by newline characters."""
    text = "* Item 1\n  line 1\n  line 2\n* Item 2\n"
    ast = parse_ast(text)
    assert len(ast.blocks) == 1
    assert ast.blocks[0].name == "list"
    assert len(ast.blocks[0].items) == 2
    item1 = ast.blocks[0].items[0]
    assert item1.blocks == []
    principal_text = "".join(n.value for n in item1.principal if hasattr(n, "value"))
    assert "Item 1" in principal_text
    assert "line 1" in principal_text
    assert "line 2" in principal_text


def test_checkbox_list_item_with_indented_continuation_in_principal():
    """Indented continuation line after a checkbox list item is folded into
    the item's principal text, not placed in blocks."""
    text = "* [*] Item 1\n  continuation\n* [ ] Item 2\n"
    ast = parse_ast(text)
    assert len(ast.blocks) == 1
    assert ast.blocks[0].name == "list"
    assert len(ast.blocks[0].items) == 2
    item1 = ast.blocks[0].items[0]
    assert item1.checked is True
    assert item1.blocks == []
    principal_text = "".join(n.value for n in item1.principal if hasattr(n, "value"))
    assert "Item 1" in principal_text
    assert "continuation" in principal_text


def test_callout_list_item_with_indented_continuation_in_principal():
    """Indented continuation line after a callout list item is folded into
    the item's principal text, not placed in blocks."""
    text = "<1> Item 1\n  continuation\n<2> Item 2\n"
    ast = parse_ast(text)
    assert len(ast.blocks) == 1
    assert ast.blocks[0].name == "calloutList"
    assert len(ast.blocks[0].items) == 2
    item1 = ast.blocks[0].items[0]
    assert item1.value == 1
    assert item1.blocks == []
    principal_text = "".join(n.value for n in item1.principal if hasattr(n, "value"))
    assert "Item 1" in principal_text
    assert "continuation" in principal_text


def test_indented_literal_with_blank_line_not_attached_to_list_item():
    """An indented literal separated by a blank line is not attached to the list item;
    the list closes and the literal is a top-level block."""
    text = "* Item 1\n\n  indented literal\n* Item 2\n"
    ast = parse_ast(text)
    # List is broken by the blank line + indented literal
    assert len(ast.blocks) == 3
    assert ast.blocks[0].name == "list"
    assert len(ast.blocks[0].items) == 1
    assert ast.blocks[1].name == "literal"
    assert ast.blocks[2].name == "list"
    assert len(ast.blocks[2].items) == 1


def test_discrete_heading_parsing():
    """Verify that a [discrete] heading produces a DiscreteHeading node with correct attributes and to_dict serialization."""
    from asciidoctrine.nodes import DiscreteHeading, Text, Title

    source = "[discrete]\n== Discrete Heading\n"
    doc = parse_ast(source)
    assert len(doc.blocks) == 1
    heading = doc.blocks[0]
    assert isinstance(heading, DiscreteHeading)
    assert heading.name == "heading"
    assert heading.level == 1

    d = serialize_to_asg(heading)
    assert d["name"] == "heading"
    assert d["type"] == "block"
    assert d["level"] == 1
    assert "inlines" not in d
    assert d["title"][0]["value"] == "Discrete Heading"

    # Also verify isolated serialization matches ASG schema exactly
    standalone = DiscreteHeading(level=2, title=Title([Text("Standalone")]))
    assert serialize_to_asg(standalone) == {
        "name": "heading",
        "type": "block",
        "level": 2,
        "title": [{"name": "text", "type": "string", "value": "Standalone"}],
    }


def test_discrete_heading_inside_section():
    """A [discrete] heading inside a section must not split the section or steal content."""
    src = (
        "== My Section\n\n[discrete]\n=== A Floating Heading\n\nFollowing paragraph.\n"
    )
    doc = parse_ast(src)

    # Document should contain exactly one Section at level 1
    sections = [b for b in doc.blocks if b.name == "section"]
    assert len(sections) == 1, f"Expected 1 section, got {len(sections)}"

    section = sections[0]
    assert section.level == 1

    # DiscreteHeading (name="heading") should be inside the section
    headings = [b for b in section.blocks if b.name == "heading"]
    assert len(headings) == 1, (
        f"Expected 1 discrete heading in section, got {len(headings)}"
    )
    assert headings[0].level == 2

    # Following paragraph should also be inside the section (not stolen)
    paragraphs = [b for b in section.blocks if b.name == "paragraph"]
    assert len(paragraphs) == 1, (
        f"Expected following paragraph to remain in section, got {len(paragraphs)} paragraphs"
    )


def test_image_block_macro_parsing_and_asg():
    """Verify image:: block macro emits form='macro' and preserves target/attributes in ASG."""
    from asciidoctrine.nodes import Image
    from asciidoctrine.resolver import SemanticResolver

    src = "image::sunset.jpg[Sunset, width=400, height=300]\n"
    doc = parse_ast(src)
    assert len(doc.blocks) == 1
    node = doc.blocks[0]
    assert isinstance(node, Image)
    assert node.name == "image"
    assert node.type == "block"
    assert node.form == "macro"
    assert node.target == "sunset.jpg"
    assert Image.form == "macro"

    # Direct to_dict() check on raw AST
    d = serialize_to_asg(node)
    assert d["name"] == "image"
    assert d["type"] == "block"
    assert d["form"] == "macro"
    assert d["target"] == "sunset.jpg"
    assert d["attributes"]["alt"] == "Sunset"
    assert d["attributes"]["width"] == "400"
    assert d["attributes"]["height"] == "300"

    # Resolver round-trip check
    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))
    asg_block = asg["blocks"][0]
    assert asg_block["name"] == "image"
    assert asg_block["type"] == "block"
    assert asg_block["form"] == "macro"
    assert asg_block["target"] == "sunset.jpg"
    assert asg_block["attributes"] == {"alt": "Sunset", "width": "400", "height": "300"}


def test_audio_block_macro_parsing_and_asg():
    """Verify audio:: block macro emits form='macro' and preserves target/attributes in ASG."""
    from asciidoctrine.nodes import Audio
    from asciidoctrine.resolver import SemanticResolver

    src = 'audio::podcast.mp3[autoplay=true, title="Episode 1"]\n'
    doc = parse_ast(src)
    assert len(doc.blocks) == 1
    node = doc.blocks[0]
    assert isinstance(node, Audio)
    assert node.name == "audio"
    assert node.type == "block"
    assert node.form == "macro"
    assert node.target == "podcast.mp3"
    assert Audio.form == "macro"

    # Direct to_dict() check
    d = serialize_to_asg(node)
    assert d["name"] == "audio"
    assert d["type"] == "block"
    assert d["form"] == "macro"
    assert d["target"] == "podcast.mp3"
    assert d["attributes"] == {"autoplay": "true", "title": "Episode 1"}

    # Resolver round-trip check
    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))
    asg_block = asg["blocks"][0]
    assert asg_block["name"] == "audio"
    assert asg_block["type"] == "block"
    assert asg_block["form"] == "macro"
    assert asg_block["target"] == "podcast.mp3"
    assert asg_block["attributes"] == {"autoplay": "true", "title": "Episode 1"}


def test_video_block_macro_parsing_and_asg():
    """Verify video:: block macro emits form='macro' and preserves target/attributes in ASG."""
    from asciidoctrine.nodes import Video
    from asciidoctrine.resolver import SemanticResolver

    src = "video::screencast.mp4[width=640, height=360, controls=true]\n"
    doc = parse_ast(src)
    assert len(doc.blocks) == 1
    node = doc.blocks[0]
    assert isinstance(node, Video)
    assert node.name == "video"
    assert node.type == "block"
    assert node.form == "macro"
    assert node.target == "screencast.mp4"
    assert Video.form == "macro"

    # Direct to_dict() check
    d = serialize_to_asg(node)
    assert d["name"] == "video"
    assert d["type"] == "block"
    assert d["form"] == "macro"
    assert d["target"] == "screencast.mp4"
    assert d["attributes"] == {"width": "640", "height": "360", "controls": "true"}

    # Resolver round-trip check
    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))
    asg_block = asg["blocks"][0]
    assert asg_block["name"] == "video"
    assert asg_block["type"] == "block"
    assert asg_block["form"] == "macro"
    assert asg_block["target"] == "screencast.mp4"
    assert asg_block["attributes"] == {
        "width": "640",
        "height": "360",
        "controls": "true",
    }


def test_toc_block_macro_parsing_and_asg():
    """Verify toc:: block macro emits form='macro' and preserves target/attributes in ASG."""
    from asciidoctrine.nodes import Toc
    from asciidoctrine.resolver import SemanticResolver

    src = 'toc::[levels=3, title="Table of Contents"]\n'
    doc = parse_ast(src)
    assert len(doc.blocks) == 1
    node = doc.blocks[0]
    assert isinstance(node, Toc)
    assert node.name == "toc"
    assert node.type == "block"
    assert node.form == "macro"
    assert node.target == ""
    assert Toc.form == "macro"

    # Direct to_dict() check
    d = serialize_to_asg(node)
    assert d["name"] == "toc"
    assert d["type"] == "block"
    assert d["form"] == "macro"
    assert d["target"] == ""
    assert d["attributes"] == {"levels": "3", "title": "Table of Contents"}

    # Resolver round-trip check
    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))
    asg_block = asg["blocks"][0]
    assert asg_block["name"] == "toc"
    assert asg_block["type"] == "block"
    assert asg_block["form"] == "macro"
    assert asg_block["target"] == ""
    assert asg_block["attributes"] == {"levels": "3", "title": "Table of Contents"}


def test_block_macros_class_attributes_and_isolated_to_dict():
    """Verify Image, Audio, Video, Toc class attributes and isolated to_dict conform to blockMacro schema."""
    from asciidoctrine.nodes import Audio, Image, Toc, Video

    assert Image.form == "macro"
    assert Audio.form == "macro"
    assert Video.form == "macro"
    assert Toc.form == "macro"

    img = Image(target="sun.png", alt="Sun", attributes={"width": "200"})
    assert serialize_to_asg(img) == {
        "name": "image",
        "type": "block",
        "form": "macro",
        "target": "sun.png",
        "attributes": {"alt": "Sun", "width": "200"},
    }

    audio = Audio(target="song.ogg", attributes={"autoplay": "true"})
    assert serialize_to_asg(audio) == {
        "name": "audio",
        "type": "block",
        "form": "macro",
        "target": "song.ogg",
        "attributes": {"autoplay": "true"},
    }

    video = Video(target="movie.webm", attributes={"controls": "true"})
    assert serialize_to_asg(video) == {
        "name": "video",
        "type": "block",
        "form": "macro",
        "target": "movie.webm",
        "attributes": {"controls": "true"},
    }

    toc = Toc(target="", attributes={"levels": "2"})
    assert serialize_to_asg(toc) == {
        "name": "toc",
        "type": "block",
        "form": "macro",
        "target": "",
        "attributes": {"levels": "2"},
    }


def test_block_macros_form_invariance():
    """Verify Image, Audio, Video, and Toc instances reject form in constructor and emit form='macro'."""
    import pytest

    from asciidoctrine.nodes import Audio, Image, Toc, Video

    # Constructor rejection of mutable form parameter
    with pytest.raises(TypeError):
        Image(target="img.png", form="inline")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Audio(target="audio.mp3", form="inline")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Video(target="video.mp4", form="inline")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Toc(target="", form="inline")  # type: ignore[call-arg]

    # Verification of class and instance invariant form="macro"
    for cls, inst in [
        (Image, Image(target="img.png")),
        (Audio, Audio(target="audio.mp3")),
        (Video, Video(target="video.mp4")),
        (Toc, Toc()),
    ]:
        assert cls.form == "macro"
        assert inst.form == "macro"
        assert serialize_to_asg(inst)["form"] == "macro"


def test_macro_target_attribute_substitution():
    """Verify target attribute substitution in generic_visit when resolving block macros via SemanticResolver."""
    from asciidoctrine.nodes import Audio, Image, Video
    from asciidoctrine.resolver import SemanticResolver

    src = (
        ":imagesdir: photos\n"
        ":audiodir: sounds\n"
        ":videodir: movies\n"
        "\n"
        "image::{imagesdir}/photo.jpg[Alt text]\n"
        "\n"
        "audio::{audiodir}/song.mp3[]\n"
        "\n"
        "video::{videodir}/movie.mp4[]\n"
    )
    doc = parse_ast(src)

    # Pre-resolution checks: raw AST retains attribute reference syntax
    macro_blocks = [b for b in doc.blocks if isinstance(b, (Image, Audio, Video))]
    assert len(macro_blocks) == 3
    img_node, audio_node, video_node = macro_blocks
    assert img_node.target == "{imagesdir}/photo.jpg"
    assert audio_node.target == "{audiodir}/song.mp3"
    assert video_node.target == "{videodir}/movie.mp4"

    # Resolve via SemanticResolver
    resolver = SemanticResolver()
    asg = serialize_to_asg(resolver.resolve(doc))

    resolved_macros = [
        b for b in asg["blocks"] if b.get("name") in ("image", "audio", "video")
    ]
    assert len(resolved_macros) == 3
    assert resolved_macros[0]["name"] == "image"
    assert resolved_macros[0]["target"] == "photos/photo.jpg"
    assert resolved_macros[0]["form"] == "macro"
    assert resolved_macros[1]["name"] == "audio"
    assert resolved_macros[1]["target"] == "sounds/song.mp3"
    assert resolved_macros[1]["form"] == "macro"
    assert resolved_macros[2]["name"] == "video"
    assert resolved_macros[2]["target"] == "movies/movie.mp4"
    assert resolved_macros[2]["form"] == "macro"


def test_ordered_list_numeration_styles():
    """Verify ordered lists parse [loweralpha], [upperalpha], [lowerroman], [upperroman], and [arabic]."""
    for style in ("loweralpha", "upperalpha", "lowerroman", "upperroman", "arabic"):
        src = f"[{style}]\n. First\n. Second\n"
        doc = parse_ast(src)
        olist = doc.blocks[0]
        assert getattr(olist, "name", "") == "list"
        assert getattr(olist, "variant", "") == "ordered"
        assert getattr(olist, "numeration", None) == style
        d = serialize_to_asg(olist)
        assert d["numeration"] == style


def test_ordered_list_start_offset():
    """Verify ordered lists parse start=N attribute and set List.start."""
    src = "[start=5]\n. First\n. Second\n"
    doc = parse_ast(src)
    olist = doc.blocks[0]
    assert getattr(olist, "start", None) == 5
    d = serialize_to_asg(olist)
    assert d["start"] == 5


def test_ordered_list_reversed_option():
    """Verify ordered lists parse %reversed option and set List.reversed."""
    for header in ("[%reversed]", "[reversed]", "[options=reversed]"):
        src = f"{header}\n. First\n. Second\n"
        doc = parse_ast(src)
        olist = doc.blocks[0]
        assert getattr(olist, "reversed", False) is True
        d = serialize_to_asg(olist)
        assert d.get("reversed") is True


def test_ordered_list_combined_attributes():
    """Verify combined style, start offset, and %reversed on an ordered list."""
    src = "[loweralpha, start=3, %reversed]\n. Gamma\n. Beta\n. Alpha\n"
    doc = parse_ast(src)
    olist = doc.blocks[0]
    assert getattr(olist, "numeration", None) == "loweralpha"
    assert getattr(olist, "start", None) == 3
    assert getattr(olist, "reversed", False) is True
    d = serialize_to_asg(olist)
    assert d["numeration"] == "loweralpha"
    assert d["start"] == 3
    assert d.get("reversed") is True


def test_checklist_item_checked_attribute_in_asg():
    """Verify checklist items carry checked boolean in ASG to_dict()."""
    src = "* [ ] Unchecked\n* [x] Checked x\n* [*] Checked star\n* [X] Checked upper X\n* Plain item\n"
    doc = parse_ast(src)
    ulist = doc.blocks[0]
    items = ulist.items
    assert len(items) == 5

    assert items[0].checked is False
    assert serialize_to_asg(items[0])["checked"] is False

    assert items[1].checked is True
    assert serialize_to_asg(items[1])["checked"] is True

    assert items[2].checked is True
    assert serialize_to_asg(items[2])["checked"] is True

    assert items[3].checked is True
    assert serialize_to_asg(items[3])["checked"] is True

    assert items[4].checked is None
    assert "checked" not in serialize_to_asg(items[4])


def test_ordered_list_with_checklist():
    """Verify checklist syntax works on ordered list items as well."""
    src = ". [ ] Step 1\n. [x] Step 2\n"
    doc = parse_ast(src)
    olist = doc.blocks[0]
    assert len(olist.items) == 2
    assert olist.items[0].checked is False
    assert serialize_to_asg(olist.items[0])["checked"] is False
    assert olist.items[1].checked is True
    assert serialize_to_asg(olist.items[1])["checked"] is True


def test_list_and_listitem_nodes_isolated_to_dict():
    """Verify List and ListItem class attributes and isolated ASG serialization conform to specs."""
    from asciidoctrine.nodes import List, ListItem, Text

    item1 = ListItem(marker=".", principal=[Text("Item 1")], checked=False)
    item2 = ListItem(marker=".", principal=[Text("Item 2")], checked=True)
    item3 = ListItem(marker=".", principal=[Text("Plain item")])

    assert serialize_to_asg(item1)["checked"] is False
    assert serialize_to_asg(item2)["checked"] is True
    assert "checked" not in serialize_to_asg(item3)

    olist = List(
        variant="ordered",
        marker=".",
        items=[item1, item2],
        numeration="lowerroman",
        start=4,
        reversed=True,
    )
    assert olist.numeration == "lowerroman"
    assert olist.start == 4
    assert olist.reversed is True

    d = serialize_to_asg(olist)
    assert d["name"] == "list"
    assert d["type"] == "block"
    assert d["variant"] == "ordered"
    assert d["marker"] == "."
    assert d["numeration"] == "lowerroman"
    assert d["start"] == 4
    assert d["reversed"] is True


def test_section_and_discrete_heading_absolute_level_attribute():
    """Verify Section and DiscreteHeading accept absolute_level and serialize it to 'absolute-level' in ASG."""
    from asciidoctrine.nodes import DiscreteHeading, Section, Text, Title

    # Section with absolute_level
    sec = Section(level=1, title=Title([Text("Section Title")]), absolute_level=3)
    assert sec.absolute_level == 3
    d_sec = serialize_to_asg(sec)
    assert d_sec["absolute-level"] == 3
    assert d_sec["level"] == 1

    # DiscreteHeading with absolute_level
    heading = DiscreteHeading(
        level=2, title=Title([Text("Floating Title")]), absolute_level=5
    )
    assert heading.absolute_level == 5
    d_heading = serialize_to_asg(heading)
    assert d_heading["absolute-level"] == 5
    assert d_heading["level"] == 2

    # Absence of absolute_level preserves existing behaviour
    sec_plain = Section(level=1, title=Title([Text("Plain Section")]))
    assert sec_plain.absolute_level is None
    assert "absolute-level" not in serialize_to_asg(sec_plain)

    heading_plain = DiscreteHeading(level=2, title=Title([Text("Plain Heading")]))
    assert heading_plain.absolute_level is None
    assert "absolute-level" not in serialize_to_asg(heading_plain)


def test_absolute_level_parsing_and_depth_contexts():
    """Verify absolute-level parsing in depth-1, depth-3, and depth-5 contexts."""
    from asciidoctrine.nodes import DiscreteHeading, Section

    # Depth-1 context
    src1 = "[absolute-level=4]\n== Depth 1 Section\n"
    doc1 = parse_ast(src1)
    sec1 = doc1.blocks[0]
    assert isinstance(sec1, Section)
    assert sec1.level == 1
    assert sec1.absolute_level == 4
    assert serialize_to_asg(sec1)["absolute-level"] == 4

    # Depth-3 context (Section at level 3, absolute-level=2)
    src3 = (
        "== Level 1\n\n"
        "=== Level 2\n\n"
        "[absolute-level=2]\n"
        "==== Depth 3 Section\n\n"
        "Content here.\n"
    )
    doc3 = parse_ast(src3)
    sec_lvl1 = doc3.blocks[0]
    assert isinstance(sec_lvl1, Section)
    sec_lvl2 = sec_lvl1.blocks[0]
    assert isinstance(sec_lvl2, Section)
    sec_lvl3 = sec_lvl2.blocks[0]
    assert isinstance(sec_lvl3, Section)
    assert sec_lvl3.level == 3
    assert sec_lvl3.absolute_level == 2
    assert serialize_to_asg(sec_lvl3)["absolute-level"] == 2

    # Depth-5 context (Section at level 5, absolute-level=1)
    src5 = (
        "== Level 1\n\n"
        "=== Level 2\n\n"
        "==== Level 3\n\n"
        "===== Level 4\n\n"
        "[absolute-level=1]\n"
        "====== Depth 5 Section\n"
    )
    doc5 = parse_ast(src5)
    s1 = doc5.blocks[0]
    s2 = s1.blocks[0]
    s3 = s2.blocks[0]
    s4 = s3.blocks[0]
    s5 = s4.blocks[0]
    assert isinstance(s5, Section)
    assert s5.level == 5
    assert s5.absolute_level == 1
    assert serialize_to_asg(s5)["absolute-level"] == 1

    # Discrete heading with absolute-level
    src_dh = "[discrete, absolute-level=3]\n=== Floating Heading\n"
    doc_dh = parse_ast(src_dh)
    dh = doc_dh.blocks[0]
    assert isinstance(dh, DiscreteHeading)
    assert dh.level == 2
    assert dh.absolute_level == 3
    assert serialize_to_asg(dh)["absolute-level"] == 3


def test_absolute_level_validation_strict_mode():
    """Verify out-of-range values raise AsciiDocSyntaxError in strict mode."""
    import pytest

    from asciidoctrine.errors import AsciiDocSyntaxError
    from asciidoctrine.nodes import DiscreteHeading, Section

    # Parser in strict mode (strict=True)
    with pytest.raises(AsciiDocSyntaxError):
        parse_ast("[absolute-level=0]\n== Section\n", strict=True)

    with pytest.raises(AsciiDocSyntaxError):
        parse_ast("[absolute-level=7]\n== Section\n", strict=True)

    with pytest.raises(AsciiDocSyntaxError):
        parse_ast("[discrete, absolute-level=0]\n== Heading\n", strict=True)

    with pytest.raises(AsciiDocSyntaxError):
        parse_ast("[discrete, absolute-level=8]\n== Heading\n", strict=True)

    # Node constructors in strict mode
    with pytest.raises(AsciiDocSyntaxError):
        Section(level=1, absolute_level=0, strict=True)

    with pytest.raises(AsciiDocSyntaxError):
        Section(level=1, absolute_level=7, strict=True)

    with pytest.raises(AsciiDocSyntaxError):
        DiscreteHeading(level=1, absolute_level=0, strict=True)

    with pytest.raises(AsciiDocSyntaxError):
        DiscreteHeading(level=1, absolute_level=9, strict=True)

    # Setter in strict mode
    sec = Section(level=1)
    with pytest.raises(AsciiDocSyntaxError):
        sec.set_absolute_level(7, strict=True)


def test_absolute_level_validation_default_mode():
    """Verify out-of-range values clamp to [1, 6] and emit UserWarning in default mode."""
    import warnings

    from asciidoctrine.nodes import DiscreteHeading, Section

    # Parse in default/permissive mode (strict=False)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc_low = parse_ast("[absolute-level=0]\n== Low Section\n", strict=False)
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) >= 1
        assert doc_low.blocks[0].absolute_level == 1

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        doc_high = parse_ast(
            "[discrete, absolute-level=10]\n== High Heading\n", strict=False
        )
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) >= 1
        assert doc_high.blocks[0].absolute_level == 6

    # Node constructors in default mode
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        sec_low = Section(level=1, absolute_level=0)
        assert sec_low.absolute_level == 1
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) == 1
        assert user_warnings[0].filename.endswith("test_blocks_parsing.py")

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        heading_high = DiscreteHeading(level=2, absolute_level=9)
        assert heading_high.absolute_level == 6
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) == 1
        assert user_warnings[0].filename.endswith("test_blocks_parsing.py")

    # Property assignment in default mode
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        sec = Section(level=1)
        sec.absolute_level = 8
        assert sec.absolute_level == 6
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) == 1
        assert user_warnings[0].filename.endswith("test_blocks_parsing.py")

    # Method call in default mode
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        sec_method = Section(level=1)
        sec_method.set_absolute_level(8)
        assert sec_method.absolute_level == 6
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) == 1
        assert user_warnings[0].filename.endswith("test_blocks_parsing.py")

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        dh_method = DiscreteHeading(level=2)
        dh_method.set_absolute_level(0)
        assert dh_method.absolute_level == 1
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) == 1
        assert user_warnings[0].filename.endswith("test_blocks_parsing.py")

    # Direct call to validate_absolute_level with custom stacklevel
    from asciidoctrine.nodes import validate_absolute_level

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        clamped = validate_absolute_level(7, strict=False, stacklevel=2)
        assert clamped == 6
        user_warnings = [item for item in w if issubclass(item.category, UserWarning)]
        assert len(user_warnings) == 1
        assert user_warnings[0].filename.endswith("test_blocks_parsing.py")


def test_resolver_preserves_absolute_level():
    """Verify SemanticResolver preserves absolute-level through resolution passes without dropping it."""
    from asciidoctrine.nodes import DiscreteHeading, Document, Section, Text, Title
    from asciidoctrine.resolver import SemanticResolver, resolve

    sec = Section(level=1, title=Title([Text("Section 1")]), absolute_level=3)
    dh = DiscreteHeading(level=2, title=Title([Text("Discrete 1")]), absolute_level=5)
    doc = Document(blocks=[sec, dh])

    # 1. SemanticResolver().resolve() + serialize_to_asg()
    asg = serialize_to_asg(SemanticResolver().resolve(doc))
    assert asg["blocks"][0]["absolute-level"] == 3
    assert asg["blocks"][1]["absolute-level"] == 5

    # 2. resolve() on AST
    resolved_doc = resolve(doc)
    assert resolved_doc.blocks[0].absolute_level == 3
    assert resolved_doc.blocks[1].absolute_level == 5


def test_sidebar_style_promotion_on_example_open_and_paragraph():
    """Verify [sidebar] promotes Example (====), Open (~~~~/--), and Paragraph to Sidebar."""
    import warnings

    ex_doc = parse_ast("[sidebar]\n====\nSidebar on example\n====\n")
    assert ex_doc.blocks[0].name == "sidebar"
    assert ex_doc.blocks[0].delimiter == "===="
    assert ex_doc.blocks[0].form == "delimited"

    open_doc = parse_ast("[sidebar]\n~~~~\nSidebar on open\n~~~~\n")
    assert open_doc.blocks[0].name == "sidebar"
    assert open_doc.blocks[0].delimiter == "~~~~"
    assert open_doc.blocks[0].form == "delimited"

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        legacy_doc = parse_ast("[sidebar]\n--\nSidebar on legacy open\n--\n")
    assert legacy_doc.blocks[0].name == "sidebar"
    assert legacy_doc.blocks[0].delimiter == "--"
    assert legacy_doc.blocks[0].form == "delimited"

    para_doc = parse_ast(".Para Sidebar\n[sidebar]\nSidebar on paragraph\n")
    assert para_doc.blocks[0].name == "sidebar"
    assert para_doc.blocks[0].form == "paragraph"
    assert para_doc.blocks[0].delimiter is None
    assert para_doc.blocks[0].title is not None
    assert para_doc.blocks[0].blocks[0].name == "paragraph"
    assert para_doc.blocks[0].blocks[0].title is None


def test_issue_141_multiline_paragraph_after_listing():
    """Issue #141: A multi-line paragraph following a Listing block must not split."""
    src = "----\ncode\n----\n\nLine 1\nLine 2\n"
    doc = parse_ast(src)
    assert len(doc.blocks) == 2
    assert doc.blocks[0].name == "listing"
    assert doc.blocks[1].name == "paragraph"
    assert doc.blocks[1].inlines[0].value == "Line 1\nLine 2"


def test_indented_literal_multiline_relative_indent_tabs_and_verbatim():
    """Verify multi-line indented_literal, relative indent stripping, tabs, verbatim text, and Text.location."""
    doc2 = parse_ast("  line 1\n  line 2\n")
    assert len(doc2.blocks) == 1
    assert doc2.blocks[0].name == "literal"
    assert doc2.blocks[0].form == "indented"
    assert doc2.blocks[0].inlines[0].value == "line 1\nline 2"

    doc_rel = parse_ast("    line 1\n      line 2\n")
    assert len(doc_rel.blocks) == 1
    assert doc_rel.blocks[0].name == "literal"
    assert doc_rel.blocks[0].inlines[0].value == "line 1\n  line 2"
    assert doc_rel.blocks[0].inlines[0].location == SourceSpan(
        start_line=1, start_col=5, end_line=2, end_col=12
    )

    doc_tab = parse_ast("\tline 1\n\t  line 2\n")
    assert len(doc_tab.blocks) == 1
    assert doc_tab.blocks[0].name == "literal"
    assert doc_tab.blocks[0].inlines[0].value == "line 1\n  line 2"
    assert doc_tab.blocks[0].inlines[0].location == SourceSpan(
        start_line=1, start_col=2, end_line=2, end_col=9
    )

    doc_verb = parse_ast("  *bold* and _italic_\n")
    assert len(doc_verb.blocks) == 1
    assert doc_verb.blocks[0].name == "literal"
    assert len(doc_verb.blocks[0].inlines) == 1
    assert doc_verb.blocks[0].inlines[0].name == "text"
    assert doc_verb.blocks[0].inlines[0].value == "*bold* and _italic_"


def test_indented_then_normal_split_and_whitespace_blank_lines():
    """Indented literal followed by unindented line splits; whitespace-only lines act as blank lines."""
    doc_split = parse_ast("  indented\nNormal\n")
    assert [b.name for b in doc_split.blocks] == ["literal", "paragraph"]
    assert doc_split.blocks[0].inlines[0].value == "indented"
    assert doc_split.blocks[1].inlines[0].value == "Normal"

    doc_ws = parse_ast("Para 1\n   \nPara 2\n")
    assert [b.name for b in doc_ws.blocks] == ["paragraph", "paragraph"]
    assert doc_ws.blocks[0].inlines[0].value == "Para 1"
    assert doc_ws.blocks[1].inlines[0].value == "Para 2"

    doc_ws_lit = parse_ast("  lit 1\n   \n  lit 2\n")
    assert [b.name for b in doc_ws_lit.blocks] == ["literal", "literal"]


def test_quote_paragraph_form_and_metadata():
    """Paragraph-form [quote] emits form='paragraph', delimiter=None, and preserves metadata (#143)."""
    doc = parse_ast(
        ".Famous Saying\n[#q1]\n[quote, Jane Doe, On Writing]\nWords matter.\n"
    )
    assert len(doc.blocks) == 1
    q = doc.blocks[0]
    assert q.name == "quote"
    assert q.form == "paragraph"
    assert q.delimiter is None
    assert q.attribution == "Jane Doe"
    assert q.citetitle == "On Writing"
    assert q.attributes.get("style") == "quote"
    assert q.attributes.get("id") == "q1"
    assert q.title is not None
    assert q.blocks[0].title is None
    assert q.blocks[0].attributes == {}


def test_combined_style_id_role_shorthand_issue_176():
    """Combined <style>#<id>.<role> shorthand parses style, id, and roles (#176)."""
    doc_adm = parse_ast("[NOTE.versionadded]\n====\nAdded in 1.0.\n====\n")
    adm = doc_adm.blocks[0]
    assert adm.name == "admonition"
    assert adm.variant == "note"
    assert adm.has_role("versionadded")

    doc_src = parse_ast("[source.test.fast,python]\n----\nprint(1)\n----\n")
    lst = doc_src.blocks[0]
    assert lst.name == "listing"
    assert lst.style == "source"
    assert lst.language == "python"
    assert lst.roles == ("test", "fast")

    doc_sb = parse_ast("[sidebar#summary.highlight]\n****\nKey points.\n****\n")
    sb = doc_sb.blocks[0]
    assert sb.name == "sidebar"
    assert sb.attributes.get("id") == "summary"
    assert sb.has_role("highlight")

    doc_img = parse_ast("image::sunset.jpg[sunset.jpg]\n")
    img = doc_img.blocks[0]
    assert img.name == "image"
    assert img.attributes.get("alt") == "sunset.jpg"
    assert not img.roles


def test_node_markers_and_has_marker_issue_175():
    """Node.markers and has_marker unify role, style, positional, options, and bool flags (#175)."""
    doc = parse_ast(
        "[source,python,test]\n----\nassert True\n----\n\n[Parameters]\nitem:: desc\n"
    )
    lst = doc.blocks[0]
    assert lst.has_marker("test")
    assert lst.has_marker("TEST")
    assert lst.has_marker("source")
    assert lst.has_marker("python")
    assert lst.has_role("test", include_positional=True)
    assert not lst.has_role("test")
    assert "test" in lst.markers

    dl = doc.blocks[1]
    assert dl.has_marker("parameters")
    assert dl.has_marker("Parameters", case_sensitive=True)
    assert not dl.has_marker("parameters", case_sensitive=True)


def test_multiline_attribute_entry_continuations_issue_174():
    """Multiline attribute entries support soft wrap (' \\') and hard wrap ('+ \\') (#174)."""
    src_soft = (
        ":description: This is a long \\\n"
        "    attribute value \\\n"
        "  across lines.\n\n"
        "Body paragraph.\n"
    )
    doc_soft = parse_ast(src_soft)
    assert len(doc_soft.blocks) == 2
    assert doc_soft.blocks[0].name == "attribute_entry"
    assert doc_soft.blocks[0].value == "This is a long attribute value across lines."
    assert doc_soft.blocks[1].name == "paragraph"

    src_hard = ":poem: Line one + \\\n  Line two\n"
    doc_hard = parse_ast(src_hard)
    assert len(doc_hard.blocks) == 1
    assert doc_hard.blocks[0].name == "attribute_entry"
    assert doc_hard.blocks[0].value == "Line one\nLine two"

    doc_lead_hard = parse_ast(":poem: + \\\nLine 2\n")
    assert doc_lead_hard.blocks[0].value == "Line 2"
    assert doc_lead_hard.attributes["poem"][0].value == "\n"

    doc_trailing = parse_ast(":attr: foo \\\n\nBody\n")
    assert doc_trailing.blocks[0].value == "foo"
    assert [n.value for n in doc_trailing.attributes["attr"]] == ["foo"]


def test_implicit_table_header_row_promotion() -> None:
    """First row immediately after |=== followed by a blank line promotes 'header' option."""
    from asciidoctrine import parse_ast
    from asciidoctrine.nodes import Table

    # 1. Implicit header: first row on line after |===, blank line before row 2
    doc = parse_ast("|===\n| Col A | Col B\n\n| val 1 | val 2\n|===\n")
    tbl = doc.blocks[0]
    assert isinstance(tbl, Table)
    assert tbl.has_option("header")
    header_rows, body_rows, footer_rows = tbl.partition_rows()
    assert len(header_rows) == 1
    assert len(body_rows) == 1
    assert footer_rows == []

    # 2. No blank line after first row -> no implicit header
    doc_no_blank = parse_ast("|===\n| Col A | Col B\n| val 1 | val 2\n|===\n")
    tbl_no_blank = doc_no_blank.blocks[0]
    assert isinstance(tbl_no_blank, Table)
    assert not tbl_no_blank.has_option("header")

    # 3. Blank line immediately after |=== -> no implicit header
    doc_lead_blank = parse_ast("|===\n\n| Col A | Col B\n\n| val 1 | val 2\n|===\n")
    tbl_lead = doc_lead_blank.blocks[0]
    assert isinstance(tbl_lead, Table)
    assert not tbl_lead.has_option("header")

    # 4. Explicit %noheader suppresses implicit header
    doc_noheader = parse_ast(
        "[%noheader]\n|===\n| Col A | Col B\n\n| val 1 | val 2\n|===\n"
    )
    tbl_nh = doc_noheader.blocks[0]
    assert isinstance(tbl_nh, Table)
    assert not tbl_nh.has_option("header")

    # 5. Explicit options="noheader" suppresses implicit header
    doc_opt_nh = parse_ast(
        '[options="noheader"]\n|===\n| Col A | Col B\n\n| val 1 | val 2\n|===\n'
    )
    tbl_opt_nh = doc_opt_nh.blocks[0]
    assert isinstance(tbl_opt_nh, Table)
    assert not tbl_opt_nh.has_option("header")

    # 6. Other options like %autowidth preserve implicit header
    doc_auto = parse_ast(
        "[%autowidth]\n|===\n| Col A | Col B\n\n| val 1 | val 2\n|===\n"
    )
    tbl_auto = doc_auto.blocks[0]
    assert isinstance(tbl_auto, Table)
    assert tbl_auto.has_option("header")
    assert tbl_auto.has_option("autowidth")


def test_table_partition_rows_footer_and_header_noheader() -> None:
    """Table.partition_rows() honors %footer and %header,%noheader."""
    from asciidoctrine.nodes import Table, TableSections

    doc_hf = parse_ast(
        "[%header,%footer]\n|===\n| H1 | H2\n| B1 | B2\n| B3 | B4\n| F1 | F2\n|===\n"
    )
    tbl_hf = doc_hf.blocks[0]
    assert isinstance(tbl_hf, Table)
    sections_hf = tbl_hf.partition_rows()
    assert isinstance(sections_hf, TableSections)
    assert len(sections_hf.header) == 1
    assert len(sections_hf.body) == 2
    assert len(sections_hf.footer) == 1
    assert sections_hf.header[0].cells[0].plain_text == "H1"
    assert sections_hf.body[0].cells[0].plain_text == "B1"
    assert sections_hf.body[1].cells[0].plain_text == "B3"
    assert sections_hf.footer[0].cells[0].plain_text == "F1"

    doc_hnh = parse_ast("[%header,%noheader]\n|===\n| R1 | R2\n| R3 | R4\n|===\n")
    tbl_hnh = doc_hnh.blocks[0]
    assert isinstance(tbl_hnh, Table)
    sections_hnh = tbl_hnh.partition_rows()
    assert sections_hnh.header == []
    assert len(sections_hnh.body) == 2
    assert sections_hnh.footer == []

    doc_f_only = parse_ast("[%footer]\n|===\n| B1\n| F1\n|===\n")
    tbl_f_only = doc_f_only.blocks[0]
    assert isinstance(tbl_f_only, Table)
    sections_f = tbl_f_only.partition_rows()
    assert sections_f.header == []
    assert len(sections_f.body) == 1
    assert len(sections_f.footer) == 1
    assert sections_f.footer[0].cells[0].plain_text == "F1"


def test_author_revision_properties_and_image_icon_alt() -> None:
    """Author/Revision expose typed properties and Image/InlineImage/Icon expose .alt."""
    from asciidoctrine import Icon, InlineImage
    from asciidoctrine.nodes import Author, Image, Revision, Text

    doc = parse_ast(
        "= Doc Title\n"
        "Alice Marie Smith <alice@example.com>; Bob Jones\n"
        "v2.1, 2026-03-15: Hardening pass\n\n"
        "See image:logo.png[Company Logo] and icon:heart[alt=Favorite].\n"
    )
    assert doc.header is not None
    a1, a2 = doc.header.authors
    assert isinstance(a1, Author)
    assert a1.fullname == "Alice Marie Smith"
    assert a1.firstname == "Alice"
    assert a1.middlename == "Marie"
    assert a1.lastname == "Smith"
    assert a1.initials == "AMS"
    assert a1.address == "alice@example.com"
    assert not hasattr(a1, "to_asg_dict")

    assert a2.fullname == "Bob Jones"
    assert a2.firstname == "Bob"
    assert a2.middlename == ""
    assert a2.lastname == "Jones"
    assert a2.initials == "BJ"
    assert a2.address == ""

    rev = doc.header.revision
    assert isinstance(rev, Revision)
    assert rev.revnumber == "2.1"
    assert rev.revdate == "2026-03-15"
    assert rev.revremark == "Hardening pass"

    empty_rev = Revision([Text("")])
    assert empty_rev.revnumber == ""
    assert empty_rev.revdate == ""
    assert empty_rev.revremark == ""

    img_block = Image(target="hero.png", alt="Hero")
    assert img_block.alt == "Hero"
    assert Image(target="hero.png").alt == ""

    para = doc.blocks[0]
    inline_img = para.find_first(InlineImage)
    assert inline_img is not None
    assert inline_img.alt == "Company Logo"

    icon = para.find_first(Icon)
    assert icon is not None
    assert icon.name == "icon"
    assert icon.type == "inline"
    assert icon.form == "macro"
    assert icon.target == "heart"
    assert icon.alt == "Favorite"
    assert Icon(target="star").alt == ""
