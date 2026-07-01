"""Command line interface for promptlint."""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Sequence

from .rules import DEFAULT_MAX_LINE, DEFAULT_MAX_TOKENS, Finding, lint_paths

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2


def summarize(findings: Sequence[Finding]) -> dict[str, int]:
    """Count findings per severity."""
    counts = {"error": 0, "warning": 0}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def render_text(findings: Sequence[Finding], checked: int) -> str:
    """Render findings one per line plus a summary line."""
    lines = [
        f"{finding.path}:{finding.line}: {finding.severity} {finding.rule}: {finding.message}"
        for finding in findings
    ]
    counts = summarize(findings)
    noun = "file" if checked == 1 else "files"
    lines.append(f"{checked} {noun} checked, {counts['error']} errors, {counts['warning']} warnings")
    return "\n".join(lines)


def render_json(findings: Sequence[Finding], checked: int) -> str:
    """Render findings as one JSON object."""
    payload = {
        "checked": checked,
        "summary": summarize(findings),
        "findings": [finding.as_dict() for finding in findings],
    }
    return json.dumps(payload, indent=2, sort_keys=True)


def expand_paths(patterns: Sequence[str]) -> tuple[list[Path], list[str]]:
    """Expand glob patterns into files, tracking patterns with no match."""
    paths: list[Path] = []
    missing: list[str] = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern, recursive=True))
        files = [Path(match) for match in matches if Path(match).is_file()]
        if not files:
            missing.append(pattern)
        paths.extend(files)
    return paths, missing


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser used by main()."""
    parser = argparse.ArgumentParser(
        prog="promptlint",
        description="Check markdown prompt files for structural problems.",
    )
    parser.add_argument("paths", nargs="+", help="markdown files or glob patterns")
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=DEFAULT_MAX_TOKENS,
        help="token budget per file (default: 800)",
    )
    parser.add_argument(
        "--max-line",
        type=int,
        default=DEFAULT_MAX_LINE,
        help="maximum characters per line (default: 200)",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--warnings-as-errors",
        action="store_true",
        help="return 1 when only warnings are reported",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the linter and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_tokens < 1 or args.max_line < 1:
        parser.error("limits must be positive integers")
    paths, missing = expand_paths(args.paths)
    for pattern in missing:
        print(f"promptlint: no files matched {pattern}", file=sys.stderr)
    if not paths:
        return EXIT_USAGE
    findings = lint_paths(paths, max_line=args.max_line, max_tokens=args.max_tokens)
    render = render_json if args.format == "json" else render_text
    print(render(findings, len(paths)))
    errors = sum(1 for finding in findings if finding.severity == "error")
    warnings = sum(1 for finding in findings if finding.severity == "warning")
    if errors or (warnings and args.warnings_as_errors):
        return EXIT_FINDINGS
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
