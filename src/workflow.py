from __future__ import annotations

from pathlib import Path

from gitignore_manager import preview_gitignore_addition, preview_gitignore_entries, update_gitignore
from git_preflight import run_git_preflight
from models import PublishPlan, ScanResult
from project_context import ProjectContext
from readme_manager import SECTION_MARKER, preview_readme_section, update_readme
from report_writer import write_reports
from sanitizer import apply_template_plans, build_template_plans
from scanner import scan_project


def build_preview(project_path: str | Path) -> tuple[ProjectContext, PublishPlan]:
    ctx = ProjectContext(Path(project_path))
    scan = scan_project(ctx)
    template_plans = build_template_plans(ctx)
    sensitive_sources = collect_sensitive_sources(scan.findings)
    extra_ignore = {plan.source for plan in template_plans}
    extra_ignore.update(sensitive_sources)
    gitignore_entries = preview_gitignore_entries(ctx, scan.project_types, extra_ignore)
    readme_will_update = will_update_readme(ctx)

    plan = PublishPlan(
        project_root=str(ctx.root),
        project_types=scan.project_types,
        modules=scan.modules,
        scanned_files=scan.scanned_files,
        findings=scan.findings,
        large_files=scan.skipped_large_files,
        templates_to_create=template_plans,
        sensitive_sources_to_ignore=sorted(sensitive_sources),
        gitignore_entries_to_add=gitignore_entries,
        readme_will_update=readme_will_update,
        gitignore_preview=preview_gitignore_addition(gitignore_entries),
        readme_preview=preview_readme_section(template_plans, scan.project_types, readme_will_update),
    )
    return ctx, plan


def apply_plan(ctx: ProjectContext, plan: PublishPlan) -> tuple[ScanResult, tuple[str, str, str]]:
    result = ScanResult(
        project_root=plan.project_root,
        project_types=plan.project_types,
        modules=plan.modules,
        scanned_files=plan.scanned_files,
        skipped_large_files=plan.large_files,
        findings=plan.findings,
    )
    result.generated_files = apply_template_plans(ctx, plan.templates_to_create)
    extra_ignore = {item.source for item in plan.templates_to_create}
    extra_ignore.update(plan.sensitive_sources_to_ignore)
    result.gitignore_entries = update_gitignore(ctx, plan.project_types, extra_ignore)
    result.readme_updated = update_readme(ctx, result.generated_files, result.project_types)
    reports = write_reports(ctx, result)
    return result, reports


def will_update_readme(ctx: ProjectContext) -> bool:
    readme = ctx.safe_path("README.md")
    if not readme.exists():
        return True
    text = readme.read_text(encoding="utf-8", errors="ignore")
    return SECTION_MARKER not in text


def build_git_preflight(project_path: str | Path):
    ctx, plan = build_preview(project_path)
    return ctx, plan, run_git_preflight(ctx, plan)


def collect_sensitive_sources(findings) -> set[str]:
    return {item.path for item in findings if item.severity == "high" and item.title == "Sensitive file"}
