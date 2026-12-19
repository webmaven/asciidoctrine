import pytest

from asciidoctrine.asg_serializer import serialize_to_asg
from asciidoctrine.lark_parser import parse_ast
from asciidoctrine.resolver import SemanticResolver

pytestmark = pytest.mark.integration


def test_full_pipeline_with_locations():
    """End-to-end: attribute substitution + location coordinates survive parse→resolve."""
    source = """= Title
:name: World

Hello {name}!
"""
    ast = parse_ast(source)
    resolver = SemanticResolver()
    resolved_doc = resolver.resolve(ast)
    resolved = serialize_to_asg(resolved_doc)

    assert resolved["name"] == "document"
    assert resolved["header"]["title"][0]["value"] == "Title"
    assert resolved["header"]["title"][0]["location"] == [
        {"line": 1, "col": 3},
        {"line": 1, "col": 7},
    ]

    para = resolved["blocks"][0]
    assert para["name"] == "paragraph"
    assert para["inlines"][0]["value"] == "Hello World!"
    assert para["inlines"][0]["location"] == [
        {"line": 4, "col": 1},
        {"line": 4, "col": 13},
    ]
    assert para["location"] == [{"line": 4, "col": 1}, {"line": 4, "col": 13}]


def test_resolver_non_destructive():
    """Resolving an AST must not mutate the original AST by default."""
    source = ":my-attr: my-value\n\n[my-block-attribute=my-val]\nThis is a paragraph.\n"
    ast = parse_ast(source)

    ast_blocks_before = [b.name for b in ast.blocks]
    assert "attribute_entry" in ast_blocks_before

    resolver = SemanticResolver()
    resolved_doc = resolver.resolve(ast)
    asg = serialize_to_asg(resolved_doc)
    assert asg.get("name") == "document"

    ast_blocks_after = [b.name for b in ast.blocks]
    assert "attribute_entry" in ast_blocks_after

    p_node = [b for b in ast.blocks if b.name == "paragraph"][0]
    assert p_node.attributes.get("my-block-attribute") == "my-val"
