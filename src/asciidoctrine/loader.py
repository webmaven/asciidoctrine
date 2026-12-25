"""
File and resource loading abstractions for AsciiDoctrine.

This module decouples document parsing and preprocessing from physical disk I/O,
enabling hermetic in-memory execution, browser-based Pyodide sandboxing,
and customizable resource providers.
"""

from __future__ import annotations

import fnmatch
import os
import posixpath
from abc import ABC, abstractmethod
from pathlib import Path

from .errors import AsciiDocConfinementError

__all__ = [
    "FileProvider",
    "FsLoader",
    "MemoryLoader",
    "derive_file_id",
    "read_via_loader_or_path",
]


class FileProvider(ABC):
    """
    Abstract resource loader interface for resolving and reading document sources.

    `FileProvider` provides a standardized interface for file reading, path resolution,
    and document discovery across different storage media (local filesystem, in-memory
    virtual dictionaries, network streams, etc.).
    """

    @abstractmethod
    def read_text(self, path: str | os.PathLike[str]) -> str:
        """
        Reads and returns the complete text content of a target document.

        `path`::
          Canonical or relative path identifier for the file to read.

        [NOTE]
        Must raise `FileNotFoundError` or `PermissionError` if the file cannot be accessed.
        """
        pass

    @abstractmethod
    def exists(self, path: str | os.PathLike[str]) -> bool:
        """
        Checks whether the specified path exists in the provider.

        `path`::
          The file or directory path identifier to check.
        """
        pass

    @abstractmethod
    def is_file(self, path: str | os.PathLike[str]) -> bool:
        """
        Checks whether the specified path points to a readable file.

        `path`::
          The path identifier to check.
        """
        pass

    @abstractmethod
    def resolve_path(
        self,
        path: str | os.PathLike[str],
        base_dir: str | os.PathLike[str] | None = None,
    ) -> str:
        """
        Resolves a path relative to a base directory or workspace root.

        `path`::
          The relative or absolute path to resolve.
        `base_dir`::
          Optional reference directory for relative resolution. Defaults to the provider's root.
        """
        pass

    @abstractmethod
    def find_files(
        self,
        pattern: str = "*.adoc",
        base_dir: str | os.PathLike[str] | None = None,
    ) -> list[str]:
        """
        Discovers all files matching a glob pattern within the target directory.

        `pattern`::
          Glob pattern to match against (e.g. `"*.adoc"`).
        `base_dir`::
          Optional sub-directory to start discovery from.
        """
        pass

    def parent_dir(self, path: str | os.PathLike[str]) -> str:
        """
        Returns the parent directory of *path* in this provider's path convention.

        Defaults to POSIX-style `/` directory resolution so virtual providers work
        identically across Windows and POSIX hosts; OS-backed providers such as
        `FsLoader` override this to use host `Path` semantics.

        `path`::
          Path identifier whose parent directory should be returned.
        """
        return posixpath.dirname(os.fspath(path).replace("\\", "/")) or "/"


class FsLoader(FileProvider):
    """
    Concrete filesystem provider backed by the host operating system.

    `FsLoader` reads files from the local disk and enforces path traversal security
    constraints when `confined=True` is enabled.

    *Example:*

    [source,python]
    ----
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from asciidoctrine.loader import FsLoader

    with TemporaryDirectory() as tmp:
        (Path(tmp) / "intro.adoc").write_text("= Intro\\n", encoding="utf-8")
        loader = FsLoader(base_dir=tmp, confined=True)
        assert loader.read_text("intro.adoc") == "= Intro\\n"
    ----
    """

    def __init__(
        self,
        base_dir: str | os.PathLike[str] | None = None,
        confined: bool = True,
    ) -> None:
        """
        Initializes the filesystem loader.

        `base_dir`::
          Root directory against which relative paths are resolved. Defaults to current working directory.
        `confined`::
          If True, restricts file access to paths strictly contained inside `base_dir`.
        """
        self.base_dir = (
            os.path.realpath(os.fspath(base_dir))
            if base_dir is not None
            else os.path.realpath(os.getcwd())
        )
        self.confined = bool(confined)

    def _validate_safe_path(self, target_abs_path: str) -> None:
        """Enforces that target_abs_path resides within base_dir when confined."""
        if not self.confined:
            return
        try:
            common = os.path.commonpath([target_abs_path, self.base_dir])
            if common != self.base_dir:
                raise AsciiDocConfinementError(
                    f"Security error: path '{target_abs_path}' attempts to access files outside base directory '{self.base_dir}'."
                )
        except ValueError as exc:
            raise AsciiDocConfinementError(
                f"Security error: path '{target_abs_path}' is on a different drive or outside base directory '{self.base_dir}'."
            ) from exc

    def read_text(self, path: str | os.PathLike[str]) -> str:
        resolved = self.resolve_path(path)
        with open(resolved, encoding="utf-8") as f:
            return f.read()

    def exists(self, path: str | os.PathLike[str]) -> bool:
        try:
            resolved = self.resolve_path(path)
            return os.path.exists(resolved)
        except PermissionError:
            return False

    def is_file(self, path: str | os.PathLike[str]) -> bool:
        try:
            resolved = self.resolve_path(path)
            return os.path.isfile(resolved)
        except PermissionError:
            return False

    def resolve_path(
        self,
        path: str | os.PathLike[str],
        base_dir: str | os.PathLike[str] | None = None,
    ) -> str:
        root = (
            os.path.realpath(os.fspath(base_dir))
            if base_dir is not None
            else self.base_dir
        )
        path_str = os.fspath(path)
        if os.path.isabs(path_str):
            resolved = os.path.realpath(path_str)
        else:
            resolved = os.path.realpath(os.path.join(root, path_str))
        self._validate_safe_path(resolved)
        return resolved

    def find_files(
        self,
        pattern: str = "*.adoc",
        base_dir: str | os.PathLike[str] | None = None,
    ) -> list[str]:
        search_root = Path(
            self.resolve_path(base_dir if base_dir is not None else self.base_dir)
        )
        if not search_root.is_dir():
            return []
        matches: list[str] = []
        for p in search_root.rglob(pattern):
            if p.is_file():
                resolved_p = os.path.realpath(os.fspath(p))
                try:
                    self._validate_safe_path(resolved_p)
                except AsciiDocConfinementError:
                    continue
                matches.append(resolved_p)
        return sorted(matches)

    def parent_dir(self, path: str | os.PathLike[str]) -> str:
        """Returns the host filesystem parent directory for *path*."""
        return str(Path(os.fspath(path)).parent)


class MemoryLoader(FileProvider):
    """
    In-memory virtual filesystem loader backed by a dictionary.

    `MemoryLoader` stores file contents in a Python dictionary mapping POSIX-style relative
    paths to file content strings. It enables 100% hermetic unit testing, instant AST fixture
    assembly, and browser-native execution without touching the disk.

    *Example:*
    [source,python]
    ----
    from asciidoctrine.loader import MemoryLoader

    files = {
        "main.adoc": "= Title\\n\\ninclude::chapter1.adoc[]",
        "chapter1.adoc": "== Chapter 1\\n\\nContent text."
    }
    loader = MemoryLoader(files, base_dir="/workspace")
    content = loader.read_text("main.adoc")
    ----
    """

    def __init__(
        self,
        files: dict[str, str] | None = None,
        base_dir: str | os.PathLike[str] = "/workspace",
        confined: bool = True,
    ) -> None:
        """
        Initializes the in-memory loader.

        `files`::
          Dictionary mapping relative path strings to source text strings.
        `base_dir`::
          Canonical root prefix for virtual file resolution (e.g. `"/workspace"`).
        `confined`::
          If True, restricts virtual file resolution to within `base_dir`.
        """
        self.base_dir = self._normalize_posix_path(os.fspath(base_dir))
        self.confined = bool(confined)
        self._files: dict[str, str] = {}
        if files:
            for k, v in files.items():
                norm_k = self.resolve_path(k)
                self._files[norm_k] = v

    @staticmethod
    def _normalize_posix_path(path: str | os.PathLike[str]) -> str:
        p = os.fspath(path).replace("\\", "/")
        norm = posixpath.normpath(p)
        if not norm.startswith("/"):
            norm = "/" + norm
        return norm

    def put(self, path: str | os.PathLike[str], content: str) -> None:
        """
        Adds or updates a virtual file in the in-memory filesystem.

        `path`::
          Relative or absolute path for the file.
        `content`::
          String content of the document.
        """
        resolved = self.resolve_path(path)
        self._files[resolved] = content

    def resolve_path(
        self,
        path: str | os.PathLike[str],
        base_dir: str | os.PathLike[str] | None = None,
    ) -> str:
        p_str = str(path).replace("\\", "/")
        if p_str.startswith("/"):
            resolved = posixpath.normpath(p_str)
        else:
            root = self._normalize_posix_path(base_dir or self.base_dir)
            resolved = posixpath.normpath(posixpath.join(root, p_str))

        if self.confined:
            prefix = (
                self.base_dir if self.base_dir.endswith("/") else self.base_dir + "/"
            )
            if not (resolved == self.base_dir or resolved.startswith(prefix)):
                raise AsciiDocConfinementError(
                    f"Security error: virtual path '{path}' attempts to access files outside base directory '{self.base_dir}'."
                )
        return resolved

    def read_text(self, path: str | os.PathLike[str]) -> str:
        resolved = self.resolve_path(path)
        if resolved not in self._files:
            raise FileNotFoundError(
                f"Virtual file not found: '{path}' (resolved: '{resolved}')"
            )
        return self._files[resolved]

    def exists(self, path: str | os.PathLike[str]) -> bool:
        try:
            resolved = self.resolve_path(path)
            if resolved in self._files:
                return True
            prefix = resolved + "/"
            return any(k.startswith(prefix) for k in self._files)
        except PermissionError:
            return False

    def is_file(self, path: str | os.PathLike[str]) -> bool:
        try:
            resolved = self.resolve_path(path)
            return resolved in self._files
        except PermissionError:
            return False

    def find_files(
        self,
        pattern: str = "*.adoc",
        base_dir: str | os.PathLike[str] | None = None,
    ) -> list[str]:
        root = self.resolve_path(base_dir or self.base_dir)
        prefix = root if root.endswith("/") else root + "/"
        matches: list[str] = []
        for file_path in self._files:
            if file_path == root or file_path.startswith(prefix):
                filename = posixpath.basename(file_path)
                if fnmatch.fnmatch(filename, pattern):
                    matches.append(file_path)
        return sorted(matches)

    def parent_dir(self, path: str | os.PathLike[str]) -> str:
        """Returns the POSIX-style parent directory for a virtual path."""
        return posixpath.dirname(os.fspath(path).replace("\\", "/")) or "/"


def read_via_loader_or_path(
    path: str | os.PathLike[str],
    *,
    base_dir: str | os.PathLike[str] | None = None,
    loader: FileProvider | None = None,
) -> tuple[str, str, str]:
    """Return `(source, effective_base, display_filepath)` using `loader` if provided."""
    if loader is not None:
        resolved = loader.resolve_path(path, base_dir=base_dir)
        source = loader.read_text(resolved)
        if base_dir is not None:
            effective_base = os.fspath(base_dir)
        else:
            effective_base = loader.parent_dir(resolved)
        return source, effective_base, resolved

    file_path = Path(os.fspath(path))
    source = file_path.read_text(encoding="utf-8")
    effective_base = (
        os.fspath(base_dir) if base_dir is not None else str(file_path.parent)
    )
    return source, effective_base, str(file_path)


def derive_file_id(filepath: str, base_dir: str) -> str:
    """Derive a stable POSIX-style file identifier relative to *base_dir*."""
    norm_file = filepath.replace("\\", "/")
    norm_base = base_dir.replace("\\", "/").rstrip("/")
    if norm_base and norm_file.startswith(norm_base + "/"):
        return norm_file[len(norm_base) + 1 :]
    try:
        return Path(filepath).resolve().relative_to(Path(base_dir).resolve()).as_posix()
    except ValueError:
        return Path(filepath).name
