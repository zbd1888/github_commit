from __future__ import annotations

import subprocess

from models import GitPreflightResult, PublishPlan
from project_context import ProjectContext


def run_git_preflight(ctx: ProjectContext, plan: PublishPlan) -> GitPreflightResult:
    result = GitPreflightResult(project_root=str(ctx.root))
    sensitive_sources = sorted({item.source for item in plan.templates_to_create}.union(plan.sensitive_sources_to_ignore))

    git_version = run_git(ctx, ["--version"])
    if git_version.returncode != 0:
        result.git_available = False
        result.messages.append("未检测到 Git，无法进行提交前检查。")
        return result

    inside = run_git(ctx, ["rev-parse", "--is-inside-work-tree"])
    result.is_git_repo = inside.returncode == 0 and inside.stdout.strip().lower() == "true"
    if not result.is_git_repo:
        result.messages.append("当前目录还不是 Git 仓库。后续执行 git init 后，请再次运行提交前检查。")
        result.not_ignored_sensitive_sources.extend(sensitive_sources)
        return result

    status = run_git(ctx, ["status", "--short"])
    if status.returncode == 0:
        result.status_lines = [line for line in status.stdout.splitlines() if line.strip()]

    for source in sensitive_sources:
        tracked = run_git(ctx, ["ls-files", "--error-unmatch", "--", source])
        if tracked.returncode == 0:
            result.tracked_sensitive_sources.append(source)
            continue

        ignored = run_git(ctx, ["check-ignore", "-q", "--", source])
        if ignored.returncode == 0:
            result.ignored_sensitive_sources.append(source)
        else:
            result.not_ignored_sensitive_sources.append(source)

    if result.tracked_sensitive_sources:
        result.messages.append("有敏感源文件已经被 Git 跟踪，单靠 .gitignore 无法阻止继续提交。需要人工从索引中移除跟踪。")
    if result.not_ignored_sensitive_sources:
        result.messages.append("有敏感源文件尚未被 .gitignore 忽略，请先生成安全模板并更新 .gitignore。")
    if result.ok():
        result.messages.append("没有发现敏感源文件被跟踪或遗漏忽略规则。")
    return result


def run_git(ctx: ProjectContext, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(ctx.root),
        text=True,
        capture_output=True,
        shell=False,
    )
