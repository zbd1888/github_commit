from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SecretRule:
    name: str
    pattern: re.Pattern[str]
    placeholder: str


SECRET_RULES = [
    SecretRule("OpenAI API key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"), "your_openai_api_key_here"),
    SecretRule("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "your_github_token_here"),
    SecretRule("Stripe live secret key", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}\b"), "your_stripe_secret_key_here"),
    SecretRule("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "your_aws_access_key_id_here"),
    SecretRule("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "your_private_key_here"),
    SecretRule("Database URL", re.compile(r"\b(?:postgres|postgresql|mysql|mongodb|redis)://[^\s\"']+"), "your_database_url_here"),
]


SENSITIVE_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".npmrc",
    ".pypirc",
    "id_rsa",
    "id_ed25519",
    "cookies.txt",
    "session.json",
}


SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".sqlite",
    ".db",
}


TEXT_SUFFIXES = {
    ".env",
    ".txt",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".properties",
    ".xml",
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".less",
    ".sql",
    ".gradle",
    ".kts",
    ".cmake",
    ".bat",
    ".cmd",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".m",
    ".mm",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".vue",
    ".svelte",
    ".py",
    ".go",
    ".java",
    ".kt",
    ".scala",
    ".swift",
    ".dart",
    ".cs",
    ".php",
    ".rb",
    ".rs",
    ".lua",
    ".pl",
    ".r",
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
}


TEXT_FILENAMES = {
    "Dockerfile",
    "Makefile",
    "CMakeLists.txt",
    "build.gradle",
    "settings.gradle",
    "gradlew",
    "mvnw",
}
