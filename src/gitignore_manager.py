from __future__ import annotations

from project_context import ProjectContext


BASE_IGNORE_RULES = {
    "Node.js": ["node_modules/", "dist/", "build/", ".next/", ".nuxt/"],
    "Python": [".venv/", "venv/", "__pycache__/", "*.pyc"],
    "Rust": ["target/"],
    "Go": ["bin/"],
    "Java Maven": ["target/"],
    "Java Gradle": [".gradle/", "build/"],
}


ALWAYS_IGNORE = [
    ".env",
    ".env.*",
    "!.env.example",
    "!.env.*.example",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.sqlite",
    "*.db",
    "cookies.txt",
    "session.json",
    ".npmrc",
    ".pypirc",
    "id_rsa",
    "id_ed25519",
    "safe-publish-report.json",
    "safe-publish-report.md",
    "safe-publish-report.html",
]


def desired_gitignore_entries(project_types: list[str], extra_entries: set[str]) -> list[str]:
    entries: list[str] = []
    entries.extend(ALWAYS_IGNORE)
    for project_type in project_types:
        entries.extend(BASE_IGNORE_RULES.get(project_type, []))
    entries.extend(sorted(extra_entries))

    deduped: list[str] = []
    for entry in entries:
        if entry and entry not in deduped:
            deduped.append(entry)
    return deduped


def update_gitignore(ctx: ProjectContext, project_types: list[str], extra_entries: set[str]) -> list[str]:
    path = ctx.safe_path(".gitignore")
    existing = ""
    if path.exists():
        existing = path.read_text(encoding="utf-8", errors="ignore")
    existing_lines = {line.strip() for line in existing.splitlines() if line.strip()}

    missing = [entry for entry in desired_gitignore_entries(project_types, extra_entries) if entry not in existing_lines]
    if not missing:
        return []

    addition = gitignore_addition_lines(missing)
    new_text = existing.rstrip() + "\n" + "\n".join(addition).rstrip() + "\n"
    path.write_text(new_text.lstrip("\n"), encoding="utf-8")
    return missing


def preview_gitignore_entries(ctx: ProjectContext, project_types: list[str], extra_entries: set[str]) -> list[str]:
    path = ctx.safe_path(".gitignore")
    existing = ""
    if path.exists():
        existing = path.read_text(encoding="utf-8", errors="ignore")
    existing_lines = {line.strip() for line in existing.splitlines() if line.strip()}
    return [entry for entry in desired_gitignore_entries(project_types, extra_entries) if entry not in existing_lines]


def preview_gitignore_addition(entries: list[str]) -> str:
    if not entries:
        return "没有计划新增 .gitignore 规则。\n"
    return "\n".join(gitignore_addition_lines(entries)).strip() + "\n"


def gitignore_addition_lines(entries: list[str]) -> list[str]:
    return ["", "# Added by Safe GitHub Publisher", *entries]
