import os
import tempfile

import pytest

from asciidoctrine import serialize_to_asg
from asciidoctrine.lark_parser import parse_ast
from asciidoctrine.loader import FsLoader
from asciidoctrine.resolver import SemanticResolver

pytestmark = pytest.mark.integration


def test_docinfo_shared_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        head_path = os.path.join(tmpdir, "docinfo.html")
        footer_path = os.path.join(tmpdir, "docinfo-footer.html")
        with open(head_path, "w", encoding="utf-8", newline="\n") as f:
            f.write('<meta name="keywords" content="AsciiDoc">\n')
        with open(footer_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("<script>console.log('footer');</script>\n")

        doc_source = ":docinfo: shared\n\nHello World\n"
        doc = parse_ast(doc_source, base_dir=tmpdir)
        asg = serialize_to_asg(SemanticResolver().resolve(doc))

        assert "docinfo" in asg
        assert asg["docinfo"]["name"] == "docinfo"
        assert (
            '<meta name="keywords" content="AsciiDoc">'
            in asg["docinfo"]["head_content"]
        )
        assert (
            "<script>console.log('footer');</script>"
            in asg["docinfo"]["footer_content"]
        )


def test_docinfo_private_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        head_path = os.path.join(tmpdir, "testdoc-docinfo.html")
        with open(head_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("<style>body { color: red; }</style>\n")

        doc_source = ":docname: testdoc\n:docinfo: private\n\nHello World\n"
        doc = parse_ast(doc_source, base_dir=tmpdir)
        asg = serialize_to_asg(
            SemanticResolver(current_file_id="testdoc.adoc").resolve(doc)
        )

        assert "docinfo" in asg
        assert "<style>body { color: red; }</style>" in asg["docinfo"]["head_content"]


def test_docinfo_attribute_substitution():
    with tempfile.TemporaryDirectory() as tmpdir:
        head_path = os.path.join(tmpdir, "docinfo.html")
        with open(head_path, "w", encoding="utf-8", newline="\n") as f:
            f.write('<meta name="author" content="{author}">\n')

        doc_source = ":docinfo: shared\n:author: Jane Doe\n\nHello World\n"
        doc = parse_ast(doc_source, base_dir=tmpdir)
        asg = serialize_to_asg(SemanticResolver().resolve(doc))

        assert "docinfo" in asg
        assert (
            '<meta name="author" content="Jane Doe">' in asg["docinfo"]["head_content"]
        )


def test_docinfo_confined_traversal_prevention():
    with tempfile.TemporaryDirectory() as tmpdir:
        sub_dir = os.path.join(tmpdir, "sub")
        os.makedirs(sub_dir)
        secret_path = os.path.join(tmpdir, "docinfo.html")
        with open(secret_path, "w", encoding="utf-8", newline="\n") as f:
            f.write('<meta name="secret" content="leaked">\n')

        doc_source = ":docinfo: shared\n:docinfodir: ..\n\nHello World\n"
        # confined=True should block reading outside sub_dir
        loader = FsLoader(sub_dir, confined=True)
        doc = parse_ast(
            doc_source,
            base_dir=sub_dir,
            loader=loader,
        )
        with pytest.raises(PermissionError):
            SemanticResolver(loader=loader).resolve(doc)


def test_docinfo_asg_resolution():
    with tempfile.TemporaryDirectory() as tmpdir:
        head_path = os.path.join(tmpdir, "docinfo.html")
        footer_path = os.path.join(tmpdir, "docinfo-footer.html")
        with open(head_path, "w", encoding="utf-8", newline="\n") as f:
            f.write('<meta name="custom-docinfo" content="active">\n')
        with open(footer_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("<script>console.log('footer-rendered');</script>\n")

        doc_source = ":docinfo: shared\n\nHello World\n"
        ast = parse_ast(doc_source, base_dir=tmpdir)
        asg = serialize_to_asg(SemanticResolver().resolve(ast))

        assert "custom-docinfo" in asg["docinfo"]["head_content"]
        assert "footer-rendered" in asg["docinfo"]["footer_content"]
