from __future__ import annotations

from pathlib import Path

from models import Finding, ProjectModule, ScanResult
from project_context import ProjectContext
from secret_rules import SECRET_RULES, SENSITIVE_FILENAMES, SENSITIVE_SUFFIXES, TEXT_FILENAMES, TEXT_SUFFIXES


PROJECT_MARKERS = {
    "package.json": "Node.js",
    "requirements.txt": "Python",
    "pyproject.toml": "Python",
    "Cargo.toml": "Rust",
    "go.mod": "Go",
    "CMakeLists.txt": "C/C++ CMake",
    "Makefile": "C/C++ Make",
    "pom.xml": "Java Maven",
    "build.gradle": "Java Gradle",
    "settings.gradle": "Java Gradle",
}


def detect_project_types(ctx: ProjectContext) -> list[str]:
    return sorted({module.type for module in detect_project_modules(ctx)}) or ["Unknown"]


def detect_project_modules(ctx: ProjectContext) -> list[ProjectModule]:
    modules: list[ProjectModule] = []
    for path in ctx.iter_files():
        marker = path.name
        project_type = PROJECT_MARKERS.get(marker)
        if not project_type:
            continue
        rel = ctx.relative(path)
        if "/node_modules/" in f"/{rel}":
            continue
        module_dir = path.parent
        module_path = "." if module_dir == ctx.root else ctx.relative(module_dir)
        modules.append(ProjectModule(path=module_path, type=project_type, marker=rel))

    deduped: dict[tuple[str, str], ProjectModule] = {}
    for module in modules:
        deduped[(module.path, module.type)] = module
    return sorted(deduped.values(), key=lambda item: (item.path, item.type))


def is_text_candidate(path: Path) -> bool:
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_FILENAMES or path.name.startswith(".env")


def scan_project(ctx: ProjectContext) -> ScanResult:
    modules = detect_project_modules(ctx)
    project_types = sorted({module.type for module in modules}) or ["Unknown"]
    result = ScanResult(project_root=str(ctx.root), project_types=project_types, modules=modules)

    for path in ctx.iter_files():
        result.scanned_files += 1
        rel = ctx.relative(path)
        lowered_name = path.name.lower()
        suffix = path.suffix.lower()
        size = path.stat().st_size

        if lowered_name in SENSITIVE_FILENAMES or suffix in SENSITIVE_SUFFIXES:
            result.findings.append(
                Finding(
                    severity="high",
                    path=rel,
                    title="Sensitive file",
                    detail="This file name or extension commonly contains secrets, credentials, sessions, or local data.",
                    recommendation="Keep the real file local, add it to .gitignore, and provide a safe example/template file when needed.",
                )
            )

        if size >= ctx.large_file_bytes:
            result.skipped_large_files.append(
                Finding(
                    severity="medium",
                    path=rel,
                    title="Large file",
                    detail=f"File size is {size / 1024 / 1024:.1f} MB.",
                    recommendation="Avoid committing large generated assets or data files. Consider Git LFS, Releases, or external storage.",
                )
            )

        if size > ctx.max_text_scan_bytes or not is_text_candidate(path):
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        for rule in SECRET_RULES:
            match = rule.pattern.search(text)
            if match:
                line_number, excerpt = locate_match(text, match.start(), match.end(), rule.placeholder)
                result.findings.append(
                    Finding(
                        severity="high",
                        path=rel,
                        title=f"Possible {rule.name}",
                        detail="A value matching a known sensitive pattern was found.",
                        recommendation="Move the value into a local-only config file and publish only a placeholder example.",
                        line=line_number,
                        excerpt=excerpt,
                    )
                )
                break

    return result


def locate_match(text: str, start: int, end: int, placeholder: str) -> tuple[int, str]:
    line_number = text.count("\n", 0, start) + 1
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end == -1:
        line_end = len(text)
    line = text[line_start:line_end]
    local_start = max(0, start - line_start)
    local_end = max(local_start, end - line_start)
    redacted = line[:local_start] + placeholder + line[local_end:]
    redacted = redacted.strip()
    if len(redacted) > 180:
        redacted = redacted[:177] + "..."
    return line_number, redacted
