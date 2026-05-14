from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from models import GeneratedFile, ScanResult, TemplatePlan
from project_context import ProjectContext
from secret_rules import SECRET_RULES, TEXT_FILENAMES, TEXT_SUFFIXES


ENV_NAMES = {".env", ".env.local", ".env.production", ".env.development"}
CONFIG_SUFFIXES = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties"}
REPORT_NAMES = {"safe-publish-report.json", "safe-publish-report.md", "safe-publish-report.html"}


def placeholder_for_key(key: str) -> str:
    lower = key.lower()
    if "openai" in lower:
        return "your_openai_api_key_here"
    if "github" in lower or "token" in lower:
        return "your_token_here"
    if "stripe" in lower:
        return "your_stripe_secret_key_here"
    if "database" in lower or "db_" in lower or lower.endswith("_url"):
        return "your_database_url_here"
    if "password" in lower or "secret" in lower:
        return "your_secret_here"
    if "port" in lower:
        return "3000"
    return f"your_{re.sub(r'[^a-z0-9]+', '_', lower).strip('_') or 'value'}_here"


def sanitize_value(key: str, value: str) -> str:
    stripped = value.strip()
    if not stripped:
        return stripped
    for rule in SECRET_RULES:
        if rule.pattern.search(stripped):
            return rule.placeholder
    if any(word in key.lower() for word in ("key", "token", "secret", "password", "database_url", "db_url")):
        return placeholder_for_key(key)
    return stripped


def env_example_text(path: Path) -> str:
    return sanitize_text_file(path)


def example_name(path: Path) -> str:
    if path.name == ".env":
        return ".env.example"
    if path.name.startswith(".env."):
        return f"{path.name}.example"
    if path.suffix:
        return f"{path.stem}.example{path.suffix}"
    return f"{path.name}.example"


def template_target_path(ctx: ProjectContext, path: Path) -> Path:
    return ctx.safe_path(path.with_name(example_name(path)).relative_to(ctx.root))


def is_template_candidate(path: Path) -> bool:
    lowered_name = path.name.lower()
    if lowered_name in REPORT_NAMES or lowered_name.endswith(".example"):
        return False
    if lowered_name in ENV_NAMES or lowered_name.startswith(".env"):
        return True
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_FILENAMES


def text_contains_secret(text: str) -> bool:
    return any(rule.pattern.search(text) for rule in SECRET_RULES)


def sanitize_text(text: str) -> str:
    for rule in SECRET_RULES:
        text = rule.pattern.sub(rule.placeholder, text)
    return text


def sanitize_text_file(path: Path) -> str:
    return sanitize_text(path.read_text(encoding="utf-8", errors="ignore"))


def sanitize_json(data: Any) -> Any:
    if isinstance(data, dict):
        return {key: sanitize_json_value(str(key), value) for key, value in data.items()}
    if isinstance(data, list):
        return [sanitize_json(item) for item in data]
    return data


def sanitize_json_value(key: str, value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_value(key, value)
    if isinstance(value, dict) or isinstance(value, list):
        return sanitize_json(value)
    return value


def config_example_text(path: Path) -> str:
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
            return json.dumps(sanitize_json(data), indent=2, ensure_ascii=False) + "\n"
        except json.JSONDecodeError:
            pass

    return sanitize_text_file(path)


def generate_safe_templates(ctx: ProjectContext, result: ScanResult) -> set[str]:
    ignored: set[str] = set()
    for path in ctx.iter_files():
        rel = ctx.relative(path)
        if path.stat().st_size > ctx.max_text_scan_bytes or not is_template_candidate(path):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if text_contains_secret(text):
            target = template_target_path(ctx, path)
            target.write_text(template_text(path), encoding="utf-8")
            result.generated_files.append(GeneratedFile(path=ctx.relative(target), reason=f"Template for {rel}"))
            ignored.add(rel)

    return ignored


def build_template_plans(ctx: ProjectContext) -> list[TemplatePlan]:
    plans: list[TemplatePlan] = []
    for path in ctx.iter_files():
        rel = ctx.relative(path)
        if path.stat().st_size > ctx.max_text_scan_bytes or not is_template_candidate(path):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if text_contains_secret(text):
            target = template_target_path(ctx, path)
            preview = template_text(path)
            plans.append(
                TemplatePlan(
                    source=rel,
                    target=ctx.relative(target),
                    reason="文件包含疑似敏感值，将生成保留原结构的占位符模板",
                    preview=preview,
                )
            )
    return plans


def apply_template_plans(ctx: ProjectContext, plans: list[TemplatePlan]) -> list[GeneratedFile]:
    generated: list[GeneratedFile] = []
    for plan in plans:
        source = ctx.safe_path(plan.source)
        target = ctx.safe_path(plan.target)
        target.write_text(template_text(source), encoding="utf-8")
        generated.append(GeneratedFile(path=ctx.relative(target), reason=f"Template for {ctx.relative(source)}"))
    return generated


def template_text(path: Path) -> str:
    return sanitize_text_file(path)
