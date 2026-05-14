from __future__ import annotations

import argparse
import sys

from github_publisher import PublishError, PublishOptions, publish_to_github
from workflow import apply_plan, build_preview


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare and safely publish a local project to GitHub.")
    parser.add_argument("project_path", help="Folder to scan and prepare. All operations are restricted to this folder.")
    parser.add_argument("--apply", action="store_true", help="Apply the preview plan. Without this flag, no project files are written.")
    parser.add_argument("--git-check", action="store_true", help="Run a read-only Git preflight check after preview.")
    parser.add_argument("--publish", action="store_true", help="Apply the safety plan, commit, create a GitHub repo, and push.")
    parser.add_argument("--repo-name", help="GitHub repository name. Defaults to the selected folder name.")
    parser.add_argument("--visibility", choices=("public", "private"), help="GitHub repository visibility.")
    parser.add_argument("--github-token", help="GitHub token used only for this run. Prefer the GUI field for interactive use.")
    parser.add_argument("--auth-mode", choices=("gh", "token"), default="gh", help="Use saved gh login or require the token supplied for this run.")
    parser.add_argument("--publish-mode", choices=("first", "update"), default="first", help="First upload creates a repo; update pushes to an existing repo.")
    parser.add_argument("--commit-message", default="Safe initial publish", help="Commit message for the safe initial publish.")
    parser.add_argument("--dry-run-publish", action="store_true", help="Show publish steps without committing, creating a repo, or pushing.")
    return parser


def run(
    project_path: str,
    apply: bool = False,
    git_check: bool = False,
    publish: bool = False,
    repo_name: str | None = None,
    visibility: str | None = None,
    github_token: str | None = None,
    auth_mode: str = "gh",
    publish_mode: str = "first",
    commit_message: str = "Safe initial publish",
    dry_run_publish: bool = False,
) -> int:
    ctx, plan = build_preview(project_path)

    print("GitHub 安全发布准备完成。")
    print(f"项目路径：{ctx.root}")
    print(f"运行模式：{mode_label(apply, publish, dry_run_publish)}")
    print(f"项目类型：{', '.join(plan.project_types)}")
    if plan.modules:
        print("识别到的项目模块：")
        for module in plan.modules:
            print(f"- {module.path}：{module.type}（标记文件：{module.marker}）")
    print(f"扫描文件数：{plan.scanned_files}")
    print(f"高危风险数：{sum(1 for item in plan.findings if item.severity == 'high')}")
    print(f"计划生成模板数：{len(plan.templates_to_create)}")
    print(f"README 是否计划更新：{'是' if plan.readme_will_update else '否'}")

    if plan.findings:
        print("")
        print("发现的风险：")
        for item in plan.findings:
            print(f"- [{severity_label(item.severity)}] {item.path}（{location_label(item.line)}）：{title_label(item.title)}")
            if item.excerpt:
                print(f"  脱敏摘录：{item.excerpt}")

    if plan.templates_to_create:
        print("")
        print("计划生成的模板文件：")
        for item in plan.templates_to_create:
            print(f"- {item.target}（来源：{item.source}；原因：{item.reason}）")

    if plan.gitignore_entries_to_add:
        print("")
        print("计划追加到 .gitignore 的规则：")
        for entry in plan.gitignore_entries_to_add:
            print(f"- {entry}")

    if git_check:
        from git_preflight import run_git_preflight

        print("")
        print(run_git_preflight(ctx, plan).to_text())

    if dry_run_publish:
        visibility = visibility or ask_visibility()
        options = PublishOptions(
            repo_name=repo_name,
            visibility=visibility,
            commit_message=commit_message,
            dry_run=True,
            github_token=github_token,
            auth_mode=auth_mode,
            publish_mode=publish_mode,
        )
        try:
            result = publish_to_github(ctx, plan, options)
        except PublishError as exc:
            print(f"发布演练失败：{exc}", file=sys.stderr)
            return 1
        print_publish_result(result)
        return 0

    if not apply and not publish:
        print("")
        print("当前只是预览，没有生成模板，也没有修改 .gitignore 或 README。确认后请使用 --apply。")
        print("如果要安全上传 GitHub，请使用 --publish；首次使用前请安装 GitHub CLI 并执行 gh auth login。")
        return 2 if plan.blocked() else 0

    result, reports = apply_plan(ctx, plan)
    print_apply_result(result, reports)

    if not publish:
        return 2 if result.blocked() else 0

    visibility = visibility or ask_visibility()
    options = PublishOptions(
        repo_name=repo_name,
        visibility=visibility,
        commit_message=commit_message,
        dry_run=False,
        github_token=github_token,
        auth_mode=auth_mode,
        publish_mode=publish_mode,
    )
    try:
        fresh_ctx, fresh_plan = build_preview(project_path)
        publish_result = publish_to_github(fresh_ctx, fresh_plan, options)
    except PublishError as exc:
        print(f"发布失败：{exc}", file=sys.stderr)
        return 1
    print_publish_result(publish_result)
    return 0


def print_apply_result(result, reports) -> None:
    md_report, json_report, html_report = reports
    print("")
    print("已应用修改：")
    for item in result.generated_files:
        print(f"- 生成模板：{item.path}")
    if result.gitignore_entries:
        print(f"- 更新 .gitignore：新增 {len(result.gitignore_entries)} 条规则")
    if result.readme_updated:
        print("- 更新 README.md：新增本地配置说明")
    print(f"中文报告：{md_report}")
    print(f"可视化 HTML 报告：{html_report}")
    print(f"JSON 数据：{json_report}")
    print("状态：已生成安全模板，报告默认只保留在本地并被 .gitignore 忽略。")


def print_publish_result(result) -> None:
    print("")
    print("GitHub 发布计划：" if result.dry_run else "GitHub 发布结果：")
    print(f"仓库名：{result.repo_name}")
    print(f"可见性：{result.visibility}")
    if result.commands:
        print("步骤：")
        for command in result.commands:
            print(f"- {command}")
    if result.status_lines:
        print("提交内容：")
        for line in result.status_lines:
            print(f"- {line}")
    for message in result.messages:
        print(message)
    if result.repository_url:
        print(f"仓库地址：{result.repository_url}")
        print("下载后请复制 example/template 文件为真实配置文件，并替换其中的个人敏感信息。")


def ask_visibility() -> str:
    while True:
        value = input("请选择 GitHub 仓库可见性（public/private）：").strip().lower()
        if value in {"public", "private"}:
            return value
        print("请输入 public 或 private。")


def mode_label(apply: bool, publish: bool, dry_run_publish: bool) -> str:
    if dry_run_publish:
        return "发布演练，不写入 GitHub"
    if publish:
        return "生成安全模板并上传 GitHub"
    if apply:
        return "应用修改"
    return "仅预览，不写入文件"


def severity_label(severity: str) -> str:
    return {"high": "高危", "medium": "中危", "low": "低危"}.get(severity, severity)


def title_label(title: str) -> str:
    mapping = {
        "Sensitive file": "敏感文件",
        "Large file": "大文件",
        "Possible Database URL": "疑似数据库连接字符串",
        "Possible OpenAI API key": "疑似 OpenAI API Key",
        "Possible GitHub token": "疑似 GitHub Token",
        "Possible Stripe live secret key": "疑似 Stripe 生产密钥",
        "Possible AWS access key id": "疑似 AWS Access Key",
        "Possible Private key block": "疑似私钥内容",
    }
    if title in mapping:
        return mapping[title]
    if title.startswith("Possible "):
        return "疑似 " + title.removeprefix("Possible ")
    return title


def reason_label(reason: str) -> str:
    if reason.startswith("Template for "):
        return "用于替代真实配置文件：" + reason.removeprefix("Template for ")
    return reason


def location_label(line: int | None) -> str:
    return "文件级风险" if line is None else f"第 {line} 行"


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return run(
            args.project_path,
            apply=args.apply,
            git_check=args.git_check,
            publish=args.publish,
            repo_name=args.repo_name,
            visibility=args.visibility,
            github_token=args.github_token,
            auth_mode=args.auth_mode,
            publish_mode=args.publish_mode,
            commit_message=args.commit_message,
            dry_run_publish=args.dry_run_publish,
        )
    except KeyboardInterrupt:
        print("\n已取消。", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
