import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from promptlint.cli import EXIT_FINDINGS, EXIT_OK, EXIT_USAGE, main
from promptlint.rules import (
    Document,
    check_duplicate_headings,
    check_empty_sections,
    check_long_lines,
    check_token_budget,
    lint_paths,
)


def write_prompt(directory: Path, name: str, body: str) -> Path:
    path = directory / name
    path.write_text(body, encoding="utf-8")
    return path


class RuleTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def load(self, body: str) -> Document:
        return Document.load(write_prompt(self.root, "prompt.md", body))


class EmptySectionTest(RuleTestCase):
    def test_flags_heading_without_body(self) -> None:
        document = self.load("# Role\n\n## Tone\n")
        findings = check_empty_sections(document)
        self.assertEqual([finding.rule for finding in findings], ["empty-section"])
        self.assertEqual(findings[0].line, 3)

    def test_allows_parent_heading_with_subsection(self) -> None:
        document = self.load("# Role\n\n## Tone\nBe direct.\n")
        self.assertEqual(check_empty_sections(document), [])

    def test_ignores_headings_inside_fences(self) -> None:
        document = self.load("# Role\n\n```\n## Not a heading\n```\n")
        self.assertEqual(check_empty_sections(document), [])


class DuplicateHeadingTest(RuleTestCase):
    def test_reports_second_occurrence(self) -> None:
        document = self.load("# Role\nText.\n\n## Tone\nText.\n\n## tone\nMore.\n")
        findings = check_duplicate_headings(document)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].line, 7)

    def test_ignores_headings_inside_fences(self) -> None:
        document = self.load("# Role\nText.\n\n```\n# Role\n```\n")
        self.assertEqual(check_duplicate_headings(document), [])


class LongLineTest(RuleTestCase):
    def test_flags_line_over_limit(self) -> None:
        document = self.load("# Role\n" + "x" * 40 + "\n")
        findings = check_long_lines(document, max_line=30)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "warning")

    def test_skips_fenced_lines(self) -> None:
        document = self.load("# Role\n\n```\n" + "y" * 90 + "\n```\n")
        self.assertEqual(check_long_lines(document, max_line=40), [])


class TokenBudgetTest(RuleTestCase):
    def test_estimates_four_characters_per_token(self) -> None:
        body = "word " * 40
        document = self.load(body)
        self.assertEqual(document.token_estimate(), len(body.strip()) // 4)

    def test_over_budget_is_reported(self) -> None:
        document = self.load("word " * 40)
        findings = check_token_budget(document, max_tokens=10)
        self.assertEqual([finding.rule for finding in findings], ["token-budget"])

    def test_under_budget_is_clean(self) -> None:
        document = self.load("# Role\nBe brief.\n")
        self.assertEqual(check_token_budget(document, max_tokens=100), [])


class LintPathsTest(RuleTestCase):
    def test_results_are_sorted_by_path_and_line(self) -> None:
        write_prompt(self.root, "b.md", "# Role\n")
        write_prompt(self.root, "a.md", "# Role\n\n## Tone\n")
        findings = lint_paths(sorted(self.root.glob("*.md")))
        self.assertTrue(findings[0].path.endswith("a.md"))
        self.assertEqual(
            findings,
            sorted(findings, key=lambda item: (item.path, item.line, item.rule)),
        )


class CommandLineTest(RuleTestCase):
    def run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_clean_file_exits_zero(self) -> None:
        path = write_prompt(self.root, "clean.md", "# Role\nBe brief.\n")
        code, out, _ = self.run_cli([str(path)])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("1 file checked", out)

    def test_empty_section_exits_one(self) -> None:
        path = write_prompt(self.root, "empty.md", "# Role\n\n## Tone\n")
        code, out, _ = self.run_cli([str(path)])
        self.assertEqual(code, EXIT_FINDINGS)
        self.assertIn("empty-section", out)

    def test_json_output_reports_summary(self) -> None:
        path = write_prompt(self.root, "empty.md", "# Role\n\n## Tone\n")
        code, out, _ = self.run_cli([str(path), "--format", "json"])
        self.assertEqual(code, EXIT_FINDINGS)
        self.assertIn('"summary"', out)

    def test_missing_file_exits_usage(self) -> None:
        code, _, err = self.run_cli([str(self.root / "absent.md")])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("no files matched", err)


if __name__ == "__main__":
    unittest.main()
