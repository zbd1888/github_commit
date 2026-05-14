from __future__ import annotations

from models import GeneratedFile, TemplatePlan
from project_context import ProjectContext


SECTION_MARKER = "<!-- safe-github-publisher:setup -->"


def update_readme(ctx: ProjectContext, generated_files: list[GeneratedFile], project_types: list[str]) -> bool:
    readme = ctx.safe_path("README.md")
    existing = ""
    if readme.exists():
        existing = readme.read_text(encoding="utf-8", errors="ignore")
        if SECTION_MARKER in existing:
            return False

    section = build_readme_section(generated_files, project_types)

    if not existing.strip():
        existing = "# Project\n"
    readme.write_text(existing.rstrip() + section, encoding="utf-8")
    return True


def build_readme_section(generated_files: list[GeneratedFile], project_types: list[str]) -> str:
    install_lines = []
    if "Node.js" in project_types:
        install_lines.append("- Run `npm install` to install dependencies.")
    if "Python" in project_types:
        install_lines.append("- Create a virtual environment and run `pip install -r requirements.txt` when a requirements file is present.")
    if not install_lines:
        install_lines.append("- Install this project's dependencies according to its package or framework documentation.")

    template_lines = []
    for item in generated_files:
        if item.path == ".env.example":
            template_lines.append("- Copy `.env.example` to `.env`, then fill in your own values.")
        elif item.path.startswith(".env.") and item.path.endswith(".example"):
            target = item.path.removesuffix(".example")
            template_lines.append(f"- Copy `{item.path}` to `{target}`, then fill in your own values.")
        else:
            template_lines.append(f"- Copy `{item.path}` to the matching local config file and fill in your own values.")
    if not template_lines:
        template_lines.append("- Create any required local config files from the examples in this repository.")

    return "\n".join(
        [
            "",
            SECTION_MARKER,
            "## Local Setup",
            "",
            "This repository does not include real secrets or local-only credentials.",
            "",
            "### Install",
            *install_lines,
            "",
            "### Configure",
            *template_lines,
            "",
            "Never commit real API keys, passwords, private keys, database files, or local session files.",
            "",
        ]
    )


def preview_readme_section(template_plans: list[TemplatePlan], project_types: list[str], will_update: bool) -> str:
    if not will_update:
        return "README.md 已包含 Safe GitHub Publisher 的本地配置说明，本次不计划追加。\n"
    generated = [GeneratedFile(path=item.target, reason=f"Template for {item.source}") for item in template_plans]
    return build_readme_section(generated, project_types).strip() + "\n"
