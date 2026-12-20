from pathlib import Path

import pytest

from asciidoctrine.loader import FsLoader, MemoryLoader

pytestmark = pytest.mark.unit


def test_memory_loader_basic_crud():
    files = {
        "main.adoc": "= Main Document\n\ninclude::chapter1.adoc[]",
        "chapter1.adoc": "== Chapter 1\n\nContent here.",
        "subdir/nested.adoc": "== Nested\n\nDeep content.",
    }
    loader = MemoryLoader(files, base_dir="/my/workspace", confined=True)

    assert loader.exists("main.adoc")
    assert loader.is_file("main.adoc")
    assert (
        loader.read_text("main.adoc") == "= Main Document\n\ninclude::chapter1.adoc[]"
    )

    assert loader.exists("subdir/nested.adoc")
    assert loader.is_file("subdir/nested.adoc")
    assert loader.read_text("subdir/nested.adoc") == "== Nested\n\nDeep content."

    # Virtual directory existence check
    assert loader.exists("subdir")

    # Non-existent file
    assert not loader.exists("nonexistent.adoc")
    assert not loader.is_file("nonexistent.adoc")
    with pytest.raises(FileNotFoundError):
        loader.read_text("nonexistent.adoc")


def test_memory_loader_put_and_find_files():
    loader = MemoryLoader(base_dir="/workspace")
    loader.put("doc1.adoc", "Text 1")
    loader.put("sub/doc2.adoc", "Text 2")
    loader.put("sub/image.png", "binary data")

    assert loader.exists("doc1.adoc")
    assert loader.read_text("doc1.adoc") == "Text 1"

    adoc_files = loader.find_files("*.adoc")
    assert len(adoc_files) == 2
    assert "/workspace/doc1.adoc" in adoc_files
    assert "/workspace/sub/doc2.adoc" in adoc_files
    assert "/workspace/sub/image.png" not in adoc_files

    sub_adoc_files = loader.find_files("*.adoc", base_dir="sub")
    assert len(sub_adoc_files) == 1
    assert "/workspace/sub/doc2.adoc" in sub_adoc_files


def test_memory_loader_confined():
    loader = MemoryLoader(base_dir="/workspace", confined=True)
    loader.put("allowed.adoc", "Allowed")

    # Traversal out of base_dir should raise PermissionError
    with pytest.raises(PermissionError):
        loader.read_text("../outside.adoc")

    with pytest.raises(PermissionError):
        loader.resolve_path("/etc/passwd")


def test_fs_loader_real_disk(tmp_path: Path):
    doc1 = tmp_path / "doc1.adoc"
    doc1.write_text("Hello Disk", encoding="utf-8")

    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()
    doc2 = sub_dir / "doc2.adoc"
    doc2.write_text("Nested Disk", encoding="utf-8")

    loader = FsLoader(base_dir=str(tmp_path), confined=True)

    assert loader.exists("doc1.adoc")
    assert loader.is_file("doc1.adoc")
    assert loader.read_text("doc1.adoc") == "Hello Disk"

    assert loader.exists("sub/doc2.adoc")
    assert loader.read_text("sub/doc2.adoc") == "Nested Disk"

    files = loader.find_files("*.adoc")
    assert len(files) == 2
    assert str(doc1.resolve()) in files
    assert str(doc2.resolve()) in files

    # Security check: outside base_dir
    with pytest.raises(PermissionError):
        loader.read_text("../outside.adoc")


def test_fs_loader_unconfined(tmp_path: Path):
    doc = tmp_path / "outside.adoc"
    doc.write_text("Unsafe Content", encoding="utf-8")

    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()

    loader = FsLoader(base_dir=str(sub_dir), confined=False)
    # With confined=False, accessing parent path is permitted
    assert loader.exists(str(doc))
    assert loader.is_file(str(doc))
    assert loader.read_text(str(doc)) == "Unsafe Content"


def test_fs_loader_find_files_empty_and_missing(tmp_path: Path):
    loader = FsLoader(base_dir=str(tmp_path), confined=True)
    assert loader.find_files("*.adoc") == []
    assert loader.find_files("*.adoc", base_dir="nonexistent_subdir") == []


def test_fs_loader_default_cwd():
    loader = FsLoader()
    assert loader.base_dir == Path.cwd().resolve().as_posix() or loader.base_dir == str(
        Path.cwd()
    )


def test_fs_loader_exists_and_is_file_permission_error(tmp_path: Path):
    loader = FsLoader(base_dir=str(tmp_path), confined=True)
    # Traversal returns False instead of crashing for exists() and is_file()
    assert not loader.exists("../outside.adoc")
    assert not loader.is_file("../outside.adoc")


def test_memory_loader_unconfined():
    loader = MemoryLoader(base_dir="/workspace", confined=False)
    loader.put("/outside/doc.adoc", "Outside Content")

    assert loader.exists("/outside/doc.adoc")
    assert loader.is_file("/outside/doc.adoc")
    assert loader.read_text("/outside/doc.adoc") == "Outside Content"


def test_memory_loader_windows_path_normalization():
    loader = MemoryLoader(base_dir=r"C:\workspace", confined=False)
    loader.put(r"subdir\file.adoc", "Normalized")

    assert loader.exists("subdir/file.adoc")
    assert loader.read_text("subdir/file.adoc") == "Normalized"


def test_memory_loader_exists_and_is_file_permission_error():
    loader = MemoryLoader(base_dir="/workspace", confined=True)
    assert not loader.exists("../outside.adoc")
    assert not loader.is_file("../outside.adoc")


def test_parse_file_and_parse_ast_file_with_loaders(tmp_path: Path):
    from asciidoctrine import (
        AsciiDocConfinementError,
        WorkspaceCatalog,
        parse_ast_file,
        parse_file,
    )

    mem_loader = MemoryLoader(
        {
            "chapters/intro.adoc": "= Intro\n\ninclude::snippet.adoc[]\n",
            "chapters/snippet.adoc": "[#snip]\n== Snippet\n\nFrom memory.\n",
            "chapters/overview.adoc": "= Overview\n\n[#ov]\n== Top\n\nOverview body.\n",
        },
        base_dir="/workspace",
        confined=True,
    )
    ast_doc = parse_ast_file("chapters/intro.adoc", loader=mem_loader)
    assert ast_doc.base_dir == "/workspace/chapters"
    assert ast_doc.is_preprocessed is True
    assert not hasattr(ast_doc, "loader")

    catalog = WorkspaceCatalog()
    resolved_doc = parse_file(
        "chapters/intro.adoc",
        loader=mem_loader,
        catalog=catalog,
    )
    assert "intro.adoc#" in catalog.by_fqid
    assert resolved_doc.blocks[0].blocks[0].plain_text == "From memory."

    resolved_overview = parse_file(
        "chapters/overview.adoc",
        base_dir="/workspace",
        loader=mem_loader,
        catalog=catalog,
    )
    assert "chapters/overview.adoc#" in catalog.by_fqid
    assert resolved_overview.blocks[0].blocks[0].plain_text == "Overview body."

    inside = tmp_path / "inside"
    inside.mkdir()
    outside = tmp_path / "secret.adoc"
    outside.write_text("= Secret\n\nOutside.\n", encoding="utf-8")

    fs_loader = FsLoader(base_dir=inside, confined=True)
    with pytest.raises(AsciiDocConfinementError):
        parse_ast_file(outside, loader=fs_loader)
    with pytest.raises(AsciiDocConfinementError):
        parse_file("../secret.adoc", loader=fs_loader)


def test_custom_virtual_file_provider_uses_posix_parent_dir() -> None:
    """Custom FileProvider subclasses inherit POSIX parent_dir() without MemoryLoader checks."""
    import fnmatch
    import os
    import posixpath

    from asciidoctrine import FileProvider, WorkspaceBuilder, parse_file

    class DictVirtualProvider(FileProvider):
        def __init__(self, files: dict[str, str], root: str = "/virt") -> None:
            self._root = root.rstrip("/") or "/"
            self._files = {
                posixpath.normpath(posixpath.join(self._root, k.lstrip("/"))): v
                for k, v in files.items()
            }

        def resolve_path(
            self,
            path: str | os.PathLike[str],
            base_dir: str | os.PathLike[str] | None = None,
        ) -> str:
            raw = os.fspath(path)
            if "\\" in raw:
                raise AssertionError(f"Unexpected backslash path: {raw!r}")
            if raw.startswith("/"):
                return posixpath.normpath(raw)
            base = os.fspath(base_dir) if base_dir is not None else self._root
            if "\\" in base:
                raise AssertionError(f"Unexpected backslash base_dir: {base!r}")
            return posixpath.normpath(posixpath.join(base, raw))

        def read_text(self, path: str | os.PathLike[str]) -> str:
            resolved = self.resolve_path(path)
            if resolved not in self._files:
                raise FileNotFoundError(resolved)
            return self._files[resolved]

        def exists(self, path: str | os.PathLike[str]) -> bool:
            return self.resolve_path(path) in self._files

        def is_file(self, path: str | os.PathLike[str]) -> bool:
            return self.resolve_path(path) in self._files

        def find_files(
            self,
            pattern: str = "*.adoc",
            base_dir: str | os.PathLike[str] | None = None,
        ) -> list[str]:
            root = self.resolve_path(base_dir or self._root)
            prefix = root if root.endswith("/") else root + "/"
            return sorted(
                p
                for p in self._files
                if p.startswith(prefix)
                and fnmatch.fnmatch(posixpath.basename(p), pattern)
            )

    provider = DictVirtualProvider(
        {
            "guide/index.adoc": "= Guide\n\ninclude::part.adoc[]\n",
            "guide/part.adoc": "Included virtual content.\n",
        }
    )

    doc = parse_file("guide/index.adoc", loader=provider)
    assert doc.base_dir == "/virt/guide"
    assert "Included virtual content." in doc.plain_text

    ws = WorkspaceBuilder(workspace_root="/virt", loader=provider)
    docs = ws.build()
    assert "guide/index.adoc" in docs
    assert docs["guide/index.adoc"].base_dir == "/virt/guide"
    assert "Included virtual content." in docs["guide/index.adoc"].plain_text
