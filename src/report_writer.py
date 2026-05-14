from __future__ import annotations

import json

from models import Finding, ScanResult
from project_context import ProjectContext


def write_reports(ctx: ProjectContext, result: ScanResult) -> tuple[str, str, str]:
    json_path = ctx.safe_path("safe-publish-report.json")
    md_path = ctx.safe_path("safe-publish-report.md")
    html_path = ctx.safe_path("safe-publish-report.html")

    json_path.write_text(json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown(result), encoding="utf-8")
    html_path.write_text(render_html(result), encoding="utf-8")
    return ctx.relative(md_path), ctx.relative(json_path), ctx.relative(html_path)


def render_markdown(result: ScanResult) -> str:
    lines = [
        "# GitHub 安全发布检查报告",
        "",
        f"- 项目路径：`{result.project_root}`",
        f"- 项目类型：{', '.join(result.project_types)}",
        f"- 扫描文件数：{result.scanned_files}",
        f"- 是否阻止直接发布：{'是' if result.blocked() else '否'}",
        "",
        "## 项目模块",
        "",
    ]
    if result.modules:
        for module in result.modules:
            lines.append(f"- `{module.path}`：{module.type}（标记文件：`{module.marker}`）")
    else:
        lines.append("未识别到明确的项目模块。")

    lines.extend(["", "## 风险项", ""])
    if result.findings:
        for finding in result.findings:
            lines.extend(
                [
                    f"### {severity_label(finding.severity)}：{translate_title(finding.title)}",
                    f"- 文件：`{finding.path}`",
                    f"- 位置：{format_location(finding)}",
                    f"- 说明：{translate_detail(finding.detail)}",
                    f"- 建议：{translate_recommendation(finding.recommendation)}",
                ]
            )
            if finding.excerpt:
                lines.extend(["- 脱敏摘录：", "", f"```text\n{finding.excerpt}\n```"])
            lines.append("")
    else:
        lines.append("未发现敏感风险。")

    lines.extend(["", "## 大文件", ""])
    if result.skipped_large_files:
        for item in result.skipped_large_files:
            lines.append(f"- `{item.path}`：{translate_detail(item.detail)} {translate_recommendation(item.recommendation)}")
    else:
        lines.append("未发现大文件。")

    lines.extend(["", "## 已生成的模板文件", ""])
    if result.generated_files:
        for item in result.generated_files:
            lines.append(f"- `{item.path}`：{translate_reason(item.reason)}")
    else:
        lines.append("没有生成 example/template 文件。")

    lines.extend(["", "## 已追加到 .gitignore 的规则", ""])
    if result.gitignore_entries:
        for entry in result.gitignore_entries:
            lines.append(f"- `{entry}`")
    else:
        lines.append("没有新增 .gitignore 规则。")

    lines.extend(
        [
            "",
            "## 下一步",
            "",
            "请检查风险项、脱敏摘录和模板文件，确认真实敏感信息不会被提交后，再进入 GitHub 发布阶段。",
            "报告文件默认只保留在本地，并被 .gitignore 忽略。",
            "",
        ]
    )
    return "\n".join(lines)


def render_html(result: ScanResult) -> str:
    module_items = "".join(
        f"<li><code>{escape(item.path)}</code><span>{escape(item.type)}，标记文件：{escape(item.marker)}</span></li>"
        for item in result.modules
    ) or '<li class="empty">未识别到明确的项目模块。</li>'
    finding_cards = "".join(card(item) for item in result.findings) or '<p class="empty">未发现敏感风险。</p>'
    large_items = "".join(
        f"<li><code>{escape(item.path)}</code><span>{escape(translate_detail(item.detail))}</span></li>"
        for item in result.skipped_large_files
    ) or '<li class="empty">未发现大文件。</li>'
    generated_items = "".join(
        f"<li><code>{escape(item.path)}</code><span>{escape(translate_reason(item.reason))}</span></li>"
        for item in result.generated_files
    ) or '<li class="empty">没有生成模板文件。</li>'
    gitignore_items = "".join(f"<li><code>{escape(item)}</code></li>" for item in result.gitignore_entries) or '<li class="empty">没有新增规则。</li>'

    status_class = "blocked" if result.blocked() else "ok"
    status_text = "需要复查后再发布" if result.blocked() else "未发现高危风险"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GitHub 安全发布检查报告</title>
  <style>
    body {{ margin: 0; font-family: "Microsoft YaHei", Arial, sans-serif; background: #f5f7fb; color: #182033; }}
    header {{ background: #172033; color: white; padding: 28px 36px; }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 28px 20px 48px; }}
    h1 {{ margin: 0 0 10px; font-size: 28px; }}
    h2 {{ margin-top: 30px; font-size: 20px; }}
    code, pre {{ background: #eef2f8; border-radius: 4px; padding: 2px 6px; }}
    pre {{ padding: 12px; overflow-x: auto; }}
    .summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-top: 18px; }}
    .metric {{ background: white; border: 1px solid #dde4ef; border-radius: 8px; padding: 16px; }}
    .metric strong {{ display: block; font-size: 24px; margin-top: 6px; }}
    .status {{ display: inline-block; border-radius: 999px; padding: 6px 12px; font-weight: 700; }}
    .status.blocked {{ background: #ffe8e8; color: #9b1c1c; }}
    .status.ok {{ background: #e6f6eb; color: #176b35; }}
    .card {{ background: white; border-left: 5px solid #d94848; border-radius: 8px; padding: 16px; margin: 12px 0; box-shadow: 0 1px 2px rgba(12, 20, 33, .08); }}
    .card .label {{ color: #9b1c1c; font-weight: 700; }}
    ul {{ background: white; border: 1px solid #dde4ef; border-radius: 8px; padding: 16px 16px 16px 34px; }}
    li {{ margin: 8px 0; }}
    li span {{ margin-left: 8px; color: #4b5870; }}
    .empty {{ color: #6a7487; }}
  </style>
</head>
<body>
  <header>
    <h1>GitHub 安全发布检查报告</h1>
    <div>项目路径：<code>{escape(result.project_root)}</code></div>
  </header>
  <main>
    <span class="status {status_class}">{status_text}</span>
    <section class="summary">
      <div class="metric">项目类型<strong>{escape(", ".join(result.project_types))}</strong></div>
      <div class="metric">扫描文件数<strong>{result.scanned_files}</strong></div>
      <div class="metric">风险项<strong>{len(result.findings)}</strong></div>
      <div class="metric">模板文件<strong>{len(result.generated_files)}</strong></div>
    </section>
    <h2>项目模块</h2>
    <ul>{module_items}</ul>
    <h2>风险项</h2>
    {finding_cards}
    <h2>已生成的模板文件</h2>
    <ul>{generated_items}</ul>
    <h2>大文件</h2>
    <ul>{large_items}</ul>
    <h2>已追加到 .gitignore 的规则</h2>
    <ul>{gitignore_items}</ul>
  </main>
</body>
</html>
"""


def card(finding: Finding) -> str:
    excerpt = f"<pre>{escape(finding.excerpt)}</pre>" if finding.excerpt else ""
    return f"""
    <article class="card">
      <div class="label">{escape(severity_label(finding.severity))}：{escape(translate_title(finding.title))}</div>
      <p>文件：<code>{escape(finding.path)}</code></p>
      <p>位置：{escape(format_location(finding))}</p>
      <p>说明：{escape(translate_detail(finding.detail))}</p>
      <p>建议：{escape(translate_recommendation(finding.recommendation))}</p>
      {excerpt}
    </article>
    """


def format_location(finding: Finding) -> str:
    return "文件级风险，未定位到具体行" if finding.line is None else f"第 {finding.line} 行"


def escape(value: object) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def severity_label(severity: str) -> str:
    return {"high": "高危", "medium": "中危", "low": "低危"}.get(severity, severity)


def translate_title(title: str) -> str:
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
    return mapping.get(title, "疑似 " + title.removeprefix("Possible ") if title.startswith("Possible ") else title)


def translate_detail(detail: str) -> str:
    if detail.startswith("File size is "):
        return detail.replace("File size is ", "文件大小为 ")
    mapping = {
        "This file name or extension commonly contains secrets, credentials, sessions, or local data.": "该文件名或扩展名通常可能包含密钥、凭据、会话信息或本地数据。",
        "A value matching a known sensitive pattern was found.": "发现了匹配常见敏感信息格式的内容。",
    }
    return mapping.get(detail, detail)


def translate_recommendation(recommendation: str) -> str:
    mapping = {
        "Keep the real file local, add it to .gitignore, and provide a safe example/template file when needed.": "保留真实文件在本地，将其加入 .gitignore；如果项目运行需要配置，请提供安全的 example/template 文件。",
        "Move the value into a local-only config file and publish only a placeholder example.": "请把真实值放到本地配置文件中，公开仓库只保留占位符示例。",
        "Avoid committing large generated assets or data files. Consider Git LFS, Releases, or external storage.": "避免提交大型生成产物或数据文件，可考虑 Git LFS、GitHub Releases 或外部存储。",
    }
    return mapping.get(recommendation, recommendation)


def translate_reason(reason: str) -> str:
    return "用于替代真实配置文件：" + reason.removeprefix("Template for ") if reason.startswith("Template for ") else reason
