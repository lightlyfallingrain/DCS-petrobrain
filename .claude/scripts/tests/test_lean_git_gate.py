import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path


gate = runpy.run_path(str(Path(__file__).resolve().parents[1] / "lean-git-gate.py"))
check = gate["check"]
heredoc_lines = gate["literal_heredoc_command_lines"]


class WorktreeStartTests(unittest.TestCase):
    def test_create_from_existing_branches(self):
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    repo,
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.com",
                    "commit",
                    "-qm",
                    "Initial commit",
                    "--allow-empty",
                ],
                check=True,
            )
            subprocess.run(
                ["git", "-C", repo, "branch", "feature/existing"], check=True
            )
            subprocess.run(
                ["git", "-C", repo, "update-ref", "refs/remotes/origin/other", "HEAD"],
                check=True,
            )
            subprocess.run(["git", "-C", repo, "tag", "release"], check=True)

            for start in ("main", "feature/existing", "origin/other"):
                with self.subTest(start=start):
                    command = f"git worktree add -b feature/new checkout {start}"
                    self.assertIsNone(
                        check({"cwd": repo, "tool_input": {"command": command}})
                    )

            for args in (
                "-b feature/new checkout release",
                "-b feature/new checkout missing",
                "-B feature/new checkout feature/existing",
                "--force -b feature/new checkout feature/existing",
            ):
                with self.subTest(args=args):
                    command = f"git worktree add {args}"
                    self.assertIsNotNone(
                        check({"cwd": repo, "tool_input": {"command": command}})
                    )


class QuotedHeredocTests(unittest.TestCase):
    preamble = (
        'set -e\n'
        'test "$(git status --porcelain)" = ""\n'
        'git show HEAD:plans/git-hook-heredoc/dod-check.md\n'
    )
    write = (
        "cat > note.md <<'EOF'\n"
        "Three's slot leaves room.\n"
        "git commit -a\n"
        "EOF\n"
    )

    def test_redirected_markdown_after_git_queries(self):
        command = self.preamble + self.write + "git diff --check\ngit add -- note.md"
        self.assertIsNone(check({"tool_input": {"command": command}}))

    def test_git_policy_applies_on_each_side(self):
        for command in (
            self.preamble + "git push origin other\n" + self.write,
            self.preamble + self.write + "git diff --check\ngit push origin other",
        ):
            with self.subTest(command=command):
                self.assertEqual(
                    check({"tool_input": {"command": command}}),
                    "Only git push origin main from that branch is allowed.",
                )

    def test_candidate_inside_open_shell_syntax_is_not_a_heredoc(self):
        for prefix in ("echo '\n", "if true; then\n", "cat <<OUTER\n", "echo \\\n"):
            with self.subTest(prefix=prefix):
                self.assertIsNone(heredoc_lines(prefix + self.write))

    def test_tab_stripping_and_missing_terminator(self):
        self.assertEqual(
            heredoc_lines('cat <<-"EOF"\n\tIt\'s literal.\n\tEOF\ngit status'),
            ["cat", "git status"],
        )
        with self.assertRaisesRegex(ValueError, "Unterminated quoted heredoc"):
            heredoc_lines(self.preamble + self.write.removesuffix("EOF\n"))


if __name__ == "__main__":
    unittest.main()
