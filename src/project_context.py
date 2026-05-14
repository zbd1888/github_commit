from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


DEFAULT_SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".cache",
    ".next",
    ".nuxt",
    "target",
    ".idea",
    ".vscode",
}


@dataclass
class ProjectContext:
    root: Path
    max_files: int = 20_000
    max_text_scan_bytes: int = 5 * 1024 * 1024
    large_file_bytes: int = 50 * 1024 * 1024
    skip_dirs: set[str] = field(default_factory=lambda: set(DEFAULT_SKIP_DIRS))

    def __post_init__(self) -> None:
        self.root = self.root.expanduser().resolve()
        if not self.root.exists():
            raise ValueError(f"Project path does not exist: {self.root}")
        if not self.root.is_dir():
            raise ValueError(f"Project path must be a directory: {self.root}")
        if self.root == Path(self.root.anchor):
            raise ValueError("Refusing to use a filesystem root as the project folder.")
        if self.root == Path.home().resolve():
            raise ValueError("Refusing to use the user home directory as the project folder.")

    def ensure_inside(self, path: Path) -> Path:
        candidate = path.expanduser().resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"Refusing to access path outside project root: {candidate}") from exc
        return candidate

    def safe_path(self, relative_path: str | Path) -> Path:
        if Path(relative_path).is_absolute():
            return self.ensure_inside(Path(relative_path))
        return self.ensure_inside(self.root / relative_path)

    def relative(self, path: Path) -> str:
        return self.ensure_inside(path).relative_to(self.root).as_posix()

    def iter_files(self) -> Iterable[Path]:
        seen = 0
        stack = [self.root]
        while stack:
            directory = stack.pop()
            try:
                items = list(directory.iterdir())
            except OSError:
                continue
            for item in items:
                item = self.ensure_inside(item)
                if item.is_dir():
                    if item.name in self.skip_dirs:
                        continue
                    stack.append(item)
                    continue
                if item.is_file():
                    seen += 1
                    if seen > self.max_files:
                        return
                    yield item
