"""Document model and structural checks used by promptlint."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]*(```|~~~)")

DEFAULT_MAX_LINE = 200
DEFAULT_MAX_TOKENS = 800
TOKEN_CHARS = 4


@dataclass(frozen=True)
class Finding:
    """A single rule violation tied to a file and a line number."""

    path: str
    line: int
    rule: str
    severity: str
    message: str

    def as_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "line": self.line,
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
        }


@dataclass(frozen=True)
class Heading:
    """An ATX heading found outside a fenced code block."""

    line: int
    level: int
    text: str

    @property
    def key(self) -> str:
        return " ".join(self.text.casefold().split())


@dataclass
class Document:
    """A markdown file split into lines, with fence aware helpers."""

    path: Path
    lines: list[str]

    @classmethod
    def load(cls, path: Path) -> "Document":
        text = path.read_text(encoding="utf-8", errors="replace")
        return cls(path=path, lines=text.splitlines())

    @property
    def name(self) -> str:
        return str(self.path)

    def prose_lines(self) -> Iterator[tuple[int, str]]:
        """Yield line number and text for every line outside a fence."""
        fence: str | None = None
        for number, line in enumerate(self.lines, start=1):
            match = FENCE_RE.match(line)
            if match:
                marker = match.group(1)
                if fence is None:
                    fence = marker
                elif fence == marker:
                    fence = None
                continue
            if fence is None:
                yield number, line

    def headings(self) -> list[Heading]:
        found: list[Heading] = []
        for number, line in self.prose_lines():
            match = HEADING_RE.match(line)
            if match:
                found.append(Heading(number, len(match.group(1)), match.group(2)))
        return found

    def token_estimate(self) -> int:
        text = "\n".join(self.lines).strip()
        if not text:
            return 0
        return max(1, len(text) // TOKEN_CHARS)


def check_empty_sections(document: Document) -> list[Finding]:
    """Report headings whose section holds no prose."""
    findings: list[Finding] = []
    headings = document.headings()
    for index, heading in enumerate(headings):
        following = headings[index + 1] if index + 1 < len(headings) else None
        if following is not None and following.level > heading.level:
            continue
        stop = following.line if following is not None else len(document.lines) + 1
        content = [line.strip() for line in document.lines[heading.line:stop - 1]]
        if any(content):
            continue
        findings.append(
            Finding(
                document.name,
                heading.line,
                "empty-section",
                "error",
                f"section '{heading.text}' has no content",
            )
        )
    return findings


def check_duplicate_headings(document: Document) -> list[Finding]:
    """Report heading text that appears more than once."""
    findings: list[Finding] = []
    seen: dict[str, int] = {}
    for heading in document.headings():
        key = heading.key
        if key in seen:
            findings.append(
                Finding(
                    document.name,
                    heading.line,
                    "duplicate-heading",
                    "error",
                    f"heading '{heading.text}' repeats line {seen[key]}",
                )
            )
        else:
            seen[key] = heading.line
    return findings


def check_long_lines(document: Document, max_line: int = DEFAULT_MAX_LINE) -> list[Finding]:
    """Report lines longer than max_line characters."""
    findings: list[Finding] = []
    for number, line in document.prose_lines():
        if len(line) > max_line:
            findings.append(
                Finding(
                    document.name,
                    number,
                    "long-line",
                    "warning",
                    f"line is {len(line)} characters (limit {max_line})",
                )
            )
    return findings


def check_token_budget(document: Document, max_tokens: int = DEFAULT_MAX_TOKENS) -> list[Finding]:
    """Report files whose estimated token count exceeds max_tokens."""
    estimate = document.token_estimate()
    if estimate <= max_tokens:
        return []
    return [
        Finding(
            document.name,
            1,
            "token-budget",
            "error",
            f"estimated {estimate} tokens (limit {max_tokens})",
        )
    ]


def sort_findings(findings: Iterable[Finding]) -> list[Finding]:
    """Order findings by path, line and rule for stable output."""
    return sorted(findings, key=lambda item: (item.path, item.line, item.rule))


def run_rules(
    document: Document,
    *,
    max_line: int = DEFAULT_MAX_LINE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> list[Finding]:
    """Run every check against one document."""
    findings: list[Finding] = []
    findings.extend(check_empty_sections(document))
    findings.extend(check_duplicate_headings(document))
    findings.extend(check_long_lines(document, max_line))
    findings.extend(check_token_budget(document, max_tokens))
    return sort_findings(findings)


def lint_paths(
    paths: Iterable[Path],
    *,
    max_line: int = DEFAULT_MAX_LINE,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> list[Finding]:
    """Load and check several files, returning one sorted list."""
    findings: list[Finding] = []
    for path in paths:
        findings.extend(run_rules(Document.load(path), max_line=max_line, max_tokens=max_tokens))
    return sort_findings(findings)
