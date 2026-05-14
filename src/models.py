from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Finding:
    severity: str
    path: str
    title: str
    detail: str
    recommendation: str
    line: int | None = None
    excerpt: str | None = None


@dataclass
class GeneratedFile:
    path: str
    reason: str


@dataclass
class ProjectModule:
    path: str
    type: str
    marker: str


@dataclass
class TemplatePlan:
    source: str
    target: str
    reason: str
    preview: str = ""


@dataclass
class PublishPlan:
    project_root: str
    project_types: list[str] = field(default_factory=list)
    modules: list[ProjectModule] = field(default_factory=list)
    scanned_files: int = 0
    findings: list[Finding] = field(default_factory=list)
    large_files: list[Finding] = field(default_factory=list)
    templates_to_create: list[TemplatePlan] = field(default_factory=list)
    sensitive_sources_to_ignore: list[str] = field(default_factory=list)
    gitignore_entries_to_add: list[str] = field(default_factory=list)
    readme_will_update: bool = False
    gitignore_preview: str = ""
    readme_preview: str = ""

    def blocked(self) -> bool:
        return any(f.severity == "high" for f in self.findings)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["blocked"] = self.blocked()
        return data


@dataclass
class GitPreflightResult:
    project_root: str
    is_git_repo: bool = False
    git_available: bool = True
    status_lines: list[str] = field(default_factory=list)
    tracked_sensitive_sources: list[str] = field(default_factory=list)
    not_ignored_sensitive_sources: list[str] = field(default_factory=list)
    ignored_sensitive_sources: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    def ok(self) -> bool:
        return self.git_available and not self.tracked_sensitive_sources and not self.not_ignored_sensitive_sources

    def to_text(self) -> str:
        lines = [
            "Git 提交前检查",
            "",
            f"项目路径：{self.project_root}",
            f"Git 可用：{'是' if self.git_available else '否'}",
            f"是否 Git 仓库：{'是' if self.is_git_repo else '否'}",
            f"检查结论：{'通过' if self.ok() else '需要处理'}",
            "",
        ]
        if self.messages:
            lines.append("说明：")
            lines.extend(f"- {item}" for item in self.messages)
            lines.append("")
        if self.tracked_sensitive_sources:
            lines.append("已经被 Git 跟踪的敏感源文件：")
            lines.extend(f"- {item}" for item in self.tracked_sensitive_sources)
            lines.append("")
        if self.not_ignored_sensitive_sources:
            lines.append("尚未被 .gitignore 忽略的敏感源文件：")
            lines.extend(f"- {item}" for item in self.not_ignored_sensitive_sources)
            lines.append("")
        if self.ignored_sensitive_sources:
            lines.append("已被 .gitignore 忽略的敏感源文件：")
            lines.extend(f"- {item}" for item in self.ignored_sensitive_sources)
            lines.append("")
        if self.status_lines:
            lines.append("git status --short：")
            lines.extend(self.status_lines)
        return "\n".join(lines).rstrip() + "\n"


@dataclass
class ScanResult:
    project_root: str
    project_types: list[str] = field(default_factory=list)
    modules: list[ProjectModule] = field(default_factory=list)
    scanned_files: int = 0
    skipped_large_files: list[Finding] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    generated_files: list[GeneratedFile] = field(default_factory=list)
    gitignore_entries: list[str] = field(default_factory=list)
    readme_updated: bool = False

    def blocked(self) -> bool:
        return any(f.severity == "high" for f in self.findings)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["blocked"] = self.blocked()
        return data
