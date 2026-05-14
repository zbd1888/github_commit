from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from git_preflight import run_git_preflight
from models import PublishPlan
from project_context import ProjectContext


class PublishError(RuntimeError):
    pass


@dataclass
class PublishOptions:
    repo_name: str | None = None
    visibility: str | None = None
    commit_message: str = "Safe initial publish"
    dry_run: bool = False
    github_token: str | None = None
    auth_mode: str = "gh"
    publish_mode: str = "first"


@dataclass
class PublishResult:
    repo_name: str
    visibility: str
    dry_run: bool
    commands: list[str] = field(default_factory=list)
    status_lines: list[str] = field(default_factory=list)
    repository_url: str | None = None
    messages: list[str] = field(default_factory=list)


def default_repo_name(ctx: ProjectContext) -> str:
    return sanitize_repo_name(ctx.root.name)


def sanitize_repo_name(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-._" else "-" for ch in name.strip())
    cleaned = cleaned.strip(".-")
    return cleaned or "safe-github-project"


def publish_to_github(ctx: ProjectContext, plan: PublishPlan, options: PublishOptions) -> PublishResult:
    visibility = normalize_visibility(options.visibility)
    repo_name = sanitize_repo_name(options.repo_name or default_repo_name(ctx))
    result = PublishResult(repo_name=repo_name, visibility=visibility, dry_run=options.dry_run)

    validate_unresolved_findings(plan)
    publish_mode = normalize_publish_mode(options.publish_mode)
    commands = planned_commands(ctx, repo_name, visibility, options.commit_message, publish_mode)
    result.commands = [format_command(command) for command in commands]

    if options.dry_run:
        result.messages.append("这是发布演练，没有执行 git commit、创建仓库或推送。")
        return result

    auth_mode = normalize_auth_mode(options.auth_mode)
    github_token = normalize_token(options.github_token)
    if auth_mode == "token" and not github_token:
        raise PublishError("当前认证模式要求输入 GitHub token。请在界面中填写 token，或切换为使用本机 gh 已登录记录。")
    require_command(ctx, ["git", "--version"], "未检测到 Git，请先安装 Git 并确保 git 在 PATH 中。", github_token, auth_mode)
    require_command(ctx, ["gh", "--version"], "未检测到 GitHub CLI，请先安装 gh。", github_token, auth_mode)
    auth = run_command(ctx, ["gh", "auth", "status"], github_token, auth_mode)
    if auth.returncode != 0:
        raise PublishError("GitHub CLI 尚未登录，请先在界面输入 GitHub token，或在终端执行 gh auth login。")

    inside = run_command(ctx, ["git", "rev-parse", "--is-inside-work-tree"], github_token, auth_mode)
    if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
        run_checked(ctx, ["git", "init"], github_token, auth_mode)
        run_checked(ctx, ["git", "branch", "-M", "main"], github_token, auth_mode)
    else:
        branch = run_command(ctx, ["git", "branch", "--show-current"], github_token, auth_mode)
        if branch.returncode == 0 and branch.stdout.strip():
            result.messages.append(f"当前 Git 分支：{branch.stdout.strip()}")

    validate_publish_gate(ctx, plan)
    run_checked(ctx, ["git", "add", "-A"], github_token, auth_mode)
    status = run_checked(ctx, ["git", "status", "--short"], github_token, auth_mode)
    result.status_lines = [line for line in status.stdout.splitlines() if line.strip()]
    if result.status_lines:
        run_checked(ctx, ["git", "commit", "-m", options.commit_message], github_token, auth_mode)
    elif has_local_commit(ctx, github_token, auth_mode):
        result.messages.append("没有新的工作区变更，将继续推送本地已有提交。")
    else:
        raise PublishError("没有可提交或可推送的内容，已停止创建 GitHub 仓库。")

    repo_url = ensure_github_repo(ctx, repo_name, visibility, github_token, auth_mode, publish_mode)
    result.repository_url = repo_url
    set_origin(ctx, repo_url, github_token, auth_mode)
    push = run_command(ctx, ["git", "push", "-u", "origin", "HEAD:main"], github_token, auth_mode)
    if push.returncode != 0:
        detail = push.stderr.strip() or push.stdout.strip()
        raise PublishError(
            "GitHub 仓库已准备好，但推送代码失败。远端仓库可能是空的，请检查网络/代理后重试上传。\n"
            f"仓库地址：{repo_url}\n"
            "失败命令：git push -u origin HEAD:main\n"
            f"{detail}"
        )
    result.messages.append("GitHub 仓库已创建/复用，并推送完成。")
    return result


def validate_publish_gate(ctx: ProjectContext, plan: PublishPlan) -> None:
    validate_unresolved_findings(plan)
    preflight = run_git_preflight(ctx, plan)
    if not preflight.git_available:
        raise PublishError("未检测到 Git，请先安装 Git。")
    if preflight.tracked_sensitive_sources:
        lines = "\n".join(f"- {item}" for item in preflight.tracked_sensitive_sources)
        raise PublishError("真实敏感文件已经被 Git 跟踪，已停止发布。请先人工处理这些文件：\n" + lines)
    if preflight.not_ignored_sensitive_sources:
        lines = "\n".join(f"- {item}" for item in preflight.not_ignored_sensitive_sources)
        raise PublishError("真实敏感文件尚未被 .gitignore 忽略，已停止发布。请先生成安全模板并更新 .gitignore：\n" + lines)


def validate_unresolved_findings(plan: PublishPlan) -> None:
    unresolved = unresolved_high_findings(plan)
    if unresolved:
        lines = "\n".join(f"- {item.path}: {item.title}" for item in unresolved)
        raise PublishError("发现无法自动模板化的高危内容，已停止发布：\n" + lines)


def unresolved_high_findings(plan: PublishPlan):
    handled_sources = {item.source for item in plan.templates_to_create}
    handled_sources.update(plan.sensitive_sources_to_ignore)
    return [item for item in plan.findings if item.severity == "high" and item.path not in handled_sources]


def normalize_visibility(value: str | None) -> str:
    if value not in {"public", "private"}:
        raise PublishError("仓库可见性必须是 public 或 private。")
    return value


def planned_commands(
    ctx: ProjectContext,
    repo_name: str,
    visibility: str,
    commit_message: str,
    publish_mode: str = "first",
) -> list[list[str]]:
    commands: list[list[str]] = []
    commands.append(["git", "--version"])
    commands.append(["gh", "--version"])
    commands.append(["gh", "auth", "status"])
    if not (ctx.root / ".git").exists():
        commands.append(["git", "init"])
        commands.append(["git", "branch", "-M", "main"])
    commands.append(["git", "add", "-A"])
    commands.append(["git", "status", "--short"])
    commands.append(["git", "commit", "-m", commit_message])
    commands.append(["git", "rev-parse", "--verify", "HEAD"])
    commands.append(["gh", "repo", "view", repo_name, "--json", "url"])
    if publish_mode == "first":
        commands.append(["gh", "repo", "create", repo_name, f"--{visibility}", "--confirm"])
    commands.append(["git", "remote", "add", "origin", f"https://github.com/<your-account>/{repo_name}.git"])
    commands.append(["git", "push", "-u", "origin", "HEAD:main"])
    return commands


def ensure_github_repo(
    ctx: ProjectContext,
    repo_name: str,
    visibility: str,
    github_token: str | None,
    auth_mode: str,
    publish_mode: str,
) -> str:
    view = run_command(ctx, ["gh", "repo", "view", repo_name, "--json", "url", "--jq", ".url"], github_token, auth_mode)
    if view.returncode == 0 and view.stdout.strip():
        if publish_mode == "first":
            raise PublishError("GitHub 仓库已存在。首次上传不会覆盖已有仓库；请切换到“更新项目”继续推送。")
        return view.stdout.strip()

    if publish_mode == "update":
        raise PublishError("没有找到这个 GitHub 仓库。更新项目只会推送到已存在的仓库；请先执行首次上传。")

    create = run_checked(ctx, ["gh", "repo", "create", repo_name, f"--{visibility}", "--confirm"], github_token, auth_mode)
    repo_url = extract_repo_url(create.stdout) or extract_repo_url(create.stderr)
    if repo_url:
        return repo_url

    view_after_create = run_command(ctx, ["gh", "repo", "view", repo_name, "--json", "url", "--jq", ".url"], github_token, auth_mode)
    if view_after_create.returncode == 0 and view_after_create.stdout.strip():
        return view_after_create.stdout.strip()
    return f"https://github.com/<your-account>/{repo_name}"


def set_origin(ctx: ProjectContext, repo_url: str, github_token: str | None, auth_mode: str) -> None:
    remote_url = repo_url
    if remote_url.startswith("https://github.com/") and not remote_url.endswith(".git"):
        remote_url = f"{remote_url}.git"

    existing = run_command(ctx, ["git", "remote", "get-url", "origin"], github_token, auth_mode)
    if existing.returncode == 0:
        run_checked(ctx, ["git", "remote", "set-url", "origin", remote_url], github_token, auth_mode)
    else:
        run_checked(ctx, ["git", "remote", "add", "origin", remote_url], github_token, auth_mode)


def has_local_commit(ctx: ProjectContext, github_token: str | None, auth_mode: str) -> bool:
    completed = run_command(ctx, ["git", "rev-parse", "--verify", "HEAD"], github_token, auth_mode)
    return completed.returncode == 0 and bool(completed.stdout.strip())


def normalize_token(token: str | None) -> str | None:
    token = (token or "").strip()
    return token or None


def normalize_auth_mode(auth_mode: str | None) -> str:
    if auth_mode in {"gh", "token"}:
        return auth_mode
    raise PublishError("GitHub 认证模式必须是 gh 或 token。")


def normalize_publish_mode(publish_mode: str | None) -> str:
    if publish_mode in {"first", "update"}:
        return publish_mode
    raise PublishError("发布模式必须是 first 或 update。")


def command_env(github_token: str | None = None, auth_mode: str = "gh") -> dict[str, str]:
    env = os.environ.copy()
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    if auth_mode != "token" or not github_token:
        return env
    env["GH_TOKEN"] = github_token
    env["GITHUB_TOKEN"] = github_token
    return env


def require_command(
    ctx: ProjectContext,
    args: list[str],
    message: str,
    github_token: str | None = None,
    auth_mode: str = "gh",
) -> None:
    completed = run_command(ctx, args, github_token, auth_mode)
    if completed.returncode != 0:
        raise PublishError(message)


def run_checked(
    ctx: ProjectContext,
    args: list[str],
    github_token: str | None = None,
    auth_mode: str = "gh",
) -> subprocess.CompletedProcess[str]:
    completed = run_command(ctx, args, github_token, auth_mode)
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise PublishError(f"命令执行失败：{format_command(args)}\n{detail}")
    return completed


def run_command(
    ctx: ProjectContext,
    args: list[str],
    github_token: str | None = None,
    auth_mode: str = "gh",
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(ctx.root),
        text=True,
        capture_output=True,
        shell=False,
        env=command_env(github_token, auth_mode),
        encoding="utf-8",
        errors="replace",
    )


def format_command(args: list[str]) -> str:
    return " ".join(quote_arg(arg) for arg in args)


def quote_arg(arg: str) -> str:
    if not arg or any(ch.isspace() for ch in arg):
        return '"' + arg.replace('"', '\\"') + '"'
    return arg


def extract_repo_url(text: str) -> str | None:
    for token in text.replace("\n", " ").split():
        if token.startswith("https://github.com/"):
            return token.rstrip(".")
    return None
