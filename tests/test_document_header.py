import pytest

from asciidoctrine import parse_to_ast, serialize_to_asg

pytestmark = pytest.mark.integration


def _strip_locations(node):
    """Recursively strip 'location' from ASG dict."""
    if isinstance(node, dict):
        node.pop("location", None)
        for value in node.values():
            _strip_locations(value)
    elif isinstance(node, list):
        for item in node:
            _strip_locations(item)
    return node


def test_document_title():
    source = "= My Document Title\n\n"
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" in ast
    assert ast["header"]["title"][0]["value"] == "My Document Title"
    assert "blocks" not in ast or not ast["blocks"]


def test_document_title_with_author():
    source = """= My Document Title
John Doe

"""
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" in ast
    header = ast["header"]
    assert header["title"][0]["value"] == "My Document Title"
    assert "authors" in header
    assert header["authors"][0]["fullname"] == "John Doe"


def test_document_title_with_author_and_revision():
    source = """= My Document Title
John Doe
v1.0, 2023-01-01

"""
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" in ast
    header = ast["header"]
    assert header["title"][0]["value"] == "My Document Title"
    assert header["authors"][0] == {
        "fullname": "John Doe",
        "initials": "JD",
        "firstname": "John",
        "lastname": "Doe",
    }
    assert "revision" not in header
    assert ast["attributes"]["revnumber"] == "1.0"
    assert ast["attributes"]["revdate"] == "2023-01-01"
    assert ast["attributes"]["author"] == "John Doe"
    assert ast["attributes"]["authorinitials"] == "JD"


def test_header_multiple_authors_email_compound_and_revision_remark():
    """Header parses multi-author emails, name parts, compound names, and revision attributes (#142)."""
    from asciidoctrine.serializer import serialize_to_asciidoc

    source = (
        "= My Doc\n"
        "Alice R. Smith <alice@example.com>; Mara_Moss Wirribi\n"
        "v2.1, 2024-01-15: Initial release\n\n"
        "Body.\n"
    )
    doc = parse_to_ast(source)
    asg = _strip_locations(serialize_to_asg(doc))
    header = asg["header"]
    assert "revision" not in header
    assert header["authors"] == [
        {
            "fullname": "Alice R. Smith",
            "initials": "ARS",
            "firstname": "Alice",
            "middlename": "R.",
            "lastname": "Smith",
            "address": "alice@example.com",
        },
        {
            "fullname": "Mara Moss Wirribi",
            "initials": "MW",
            "firstname": "Mara Moss",
            "lastname": "Wirribi",
        },
    ]
    attrs = asg["attributes"]
    assert attrs["author"] == "Alice R. Smith"
    assert attrs["firstname"] == "Alice"
    assert attrs["middlename"] == "R."
    assert attrs["lastname"] == "Smith"
    assert attrs["authorinitials"] == "ARS"
    assert attrs["email"] == "alice@example.com"
    assert attrs["author_2"] == "Mara Moss Wirribi"
    assert attrs["firstname_2"] == "Mara Moss"
    assert attrs["lastname_2"] == "Wirribi"
    assert attrs["authorinitials_2"] == "MW"
    assert attrs["authors"] == "Alice R. Smith, Mara Moss Wirribi"
    assert attrs["revnumber"] == "2.1"
    assert attrs["revdate"] == "2024-01-15"
    assert attrs["revremark"] == "Initial release"

    # Round-trip serialization preserves author & revision lines without duplicating implicit attrs
    serialized = serialize_to_asciidoc(doc)
    assert ":author:" not in serialized
    assert ":revnumber:" not in serialized
    assert "Alice R. Smith <alice@example.com>; Mara_Moss Wirribi\n" in serialized
    assert "v2.1, 2024-01-15: Initial release\n" in serialized


def test_header_with_attributes():
    source = """= My Document Title
:my-attr: my-value
:another: another-value

This is a paragraph.
"""
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" in ast

    attributes = ast["attributes"]
    assert attributes["my-attr"] == "my-value"
    assert attributes["another"] == "another-value"

    assert "blocks" in ast and len(ast["blocks"]) == 1
    assert ast["blocks"][0]["name"] == "paragraph"


def test_header_only_attributes():
    source = """:my-attr: my-value

This is a paragraph.
"""
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" not in ast
    assert ast["blocks"][0]["name"] == "attribute_entry"
    assert ast["blocks"][1]["name"] == "paragraph"


def test_no_header():
    source = "Just a paragraph.\n"
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" not in ast
    assert ast["blocks"][0]["name"] == "paragraph"


def test_header_followed_by_section():
    source = """= My Document Title

== Section 1
"""
    ast = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert ast["name"] == "document"
    assert "header" in ast
    assert "blocks" in ast and len(ast["blocks"]) == 1
    assert ast["blocks"][0]["name"] == "section"
    # Concatenate all title inlines for verification
    actual_title = "".join([n["value"] for n in ast["blocks"][0]["title"]])
    assert actual_title == "Section 1"


@pytest.mark.parametrize(
    "author_line,expected_author",
    [
        (
            "Mary Jane Smith",
            {
                "fullname": "Mary Jane Smith",
                "initials": "MJS",
                "firstname": "Mary",
                "middlename": "Jane",
                "lastname": "Smith",
            },
        ),
        (
            "Billy-Bob Blacksheep",
            {
                "fullname": "Billy-Bob Blacksheep",
                "initials": "BB",
                "firstname": "Billy-Bob",
                "lastname": "Blacksheep",
            },
        ),
        (
            "Alastair Smyth-Wolverton",
            {
                "fullname": "Alastair Smyth-Wolverton",
                "initials": "AS",
                "firstname": "Alastair",
                "lastname": "Smyth-Wolverton",
            },
        ),
        (
            "Sammy-Joe Gates-Crockett",
            {
                "fullname": "Sammy-Joe Gates-Crockett",
                "initials": "SG",
                "firstname": "Sammy-Joe",
                "lastname": "Gates-Crockett",
            },
        ),
        (
            "Verucca-Hilde Fremont Royce-Rothschild",
            {
                "fullname": "Verucca-Hilde Fremont Royce-Rothschild",
                "initials": "VFR",
                "firstname": "Verucca-Hilde",
                "middlename": "Fremont",
                "lastname": "Royce-Rothschild",
            },
        ),
    ],
)
def test_header_author_middle_and_hyphenated_names(author_line, expected_author):
    """Middle names, hyphenated first/last names, and combinations parse cleanly (#142)."""
    source = f"= Doc Title\n{author_line}\n\nBody.\n"
    asg = _strip_locations(serialize_to_asg(parse_to_ast(source)))
    assert asg["header"]["authors"] == [expected_author]
    attrs = asg["attributes"]
    assert attrs["author"] == expected_author["fullname"]
    assert attrs["firstname"] == expected_author["firstname"]
    assert attrs["lastname"] == expected_author["lastname"]
    assert attrs["authorinitials"] == expected_author["initials"]
    if "middlename" in expected_author:
        assert attrs["middlename"] == expected_author["middlename"]
    else:
        assert "middlename" not in attrs
