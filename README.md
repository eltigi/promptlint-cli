# promptlint-cli

A structural linter for markdown prompt files. It flags empty sections, duplicate headings, overlong lines and files that overshoot a rough token budget, so a shared prompt library stays reviewable.

## Quick start

Point it at a directory of prompts and set the budget you care about:

```console
$ python -m promptlint.cli 'prompts/*.md' --max-tokens 800
prompts/support.md:12: error empty-section: section 'Escalation' has no content
prompts/support.md:19: error duplicate-heading: heading 'Tone' repeats line 6
prompts/support.md:41: warning long-line: line is 233 characters (limit 200)
3 files checked, 2 errors, 1 warning
```

The exit status is 1 when an error is reported, so the command fits a pre-commit hook or a CI step without extra glue.

## How it works

Each file is read as UTF-8 and split into lines. Text inside fenced code blocks (three backticks or three tildes) is skipped, so examples inside a prompt never trip the heading or line rules.

- empty-section — a heading with no prose before the next heading of the same or higher level, or before the end of the file.
- duplicate-heading — heading text repeats after case folding and whitespace collapsing.
- long-line — a line outside a fence is longer than --max-line characters.
- token-budget — the whole file exceeds --max-tokens, estimated as characters divided by four.

Findings are sorted by path, line and rule before printing, so repeated runs diff cleanly.

## Options

| Flag | Default | Meaning |
| --- | --- | --- |
| --max-tokens N | 800 | Per-file token budget |
| --max-line N | 200 | Maximum characters on one line |
| --format text\|json | text | Output format |
| --warnings-as-errors | off | Return 1 when only warnings remain |

Exit codes: 0 clean, 1 findings, 2 usage error or no matching files.

## JSON output

--format json prints one object for other tools to consume:

```json
{
  "checked": 3,
  "summary": {"error": 2, "warning": 1},
  "findings": [
    {"path": "prompts/support.md", "line": 12, "rule": "empty-section",
     "severity": "error", "message": "section 'Escalation' has no content"}
  ]
}
```

## Project layout

```
promptlint/rules.py   document model and the four checks
promptlint/cli.py     argument parsing, rendering and exit codes
tests/test_rules.py   unittest coverage for every rule
```

## Development

```console
$ python -m unittest discover -s tests -t .
$ python -m py_compile promptlint/*.py
```

## Limitations

The token estimate is a character heuristic, not a tokenizer; treat it as a budget guardrail rather than a billing number. Only ATX headings are recognised, and setext headings are ignored.

MIT licensed. Source: https://github.com/eltigi/promptlint-cli
