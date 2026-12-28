import json
import pathlib
import runpy
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

SCRIPT = pathlib.Path(__file__).with_name("executable_git-global-options-guard.py")
guard = SimpleNamespace(**runpy.run_path(str(SCRIPT)))

PERMISSIONS = {
    "allow": ["Bash(git:*)"],
    "deny": ["Bash(git push*--force*)", "Bash(git push*main*)", "Read(/secret)"],
    "ask": [
        "Bash(git checkout -- *)",
        "Bash(git config*)",
        "Bash(git push* :*)",
        "Bash(git push* --delete*)",
        "Bash(git reset --hard*)",
        "Bash(rm:*)",
    ],
}


def decision(script: str) -> str | None:
    result = guard.decide(script, PERMISSIONS)
    return result[0] if result else None


class DecideTest(unittest.TestCase):
    def assert_decisions(self, expected: str | None, scripts: list[str]) -> None:
        for script in scripts:
            with self.subTest(script):
                self.assertEqual(decision(script), expected)

    def test_looks_past_each_form_of_global_option(self) -> None:
        self.assert_decisions(
            "deny",
            [
                "git -C dir push origin main",
                "git -c key=value push origin main",
                "git --git-dir dir/.git push origin main",
                "git --git-dir=dir/.git --no-pager push origin main",
                'git -C "a dir" -c user.name="A B" push origin main',
                "git -C a\\ dir push --force",
                'git -C "$(dirname "$file")" push origin main',
                "git -C $(git rev-parse --show-toplevel) push origin main",
                "git -C dir \\\n  push origin main",
            ],
        )

    def test_finds_git_anywhere_in_the_script(self) -> None:
        self.assert_decisions(
            "deny",
            [
                "cd dir && git -C . push origin main",
                "git -C dir status; git -C dir push origin main",
                "git status\ngit -C dir push origin main",
                "if true; then git -C dir push origin main; fi",
                "(git -C dir push origin main)",
                'echo "$(git -C dir push origin main)"',
                "echo `git -C dir push origin main`",
                'read -r out <<<"$(git -C dir push origin main)"',
                "GIT_TRACE=1 timeout 5 /usr/bin/git -C dir push origin main",
                "git -C dir push 2>&1 origin main",
                "# don't\ngit -C dir push origin main",
                "cat <<EOF\ndon't\nEOF\ngit -C dir push origin main",
            ],
        )

    def test_reads_nested_substitutions(self) -> None:
        script = "git -C dir push origin main"
        for _ in range(3):
            script = f'echo "$({script})"'
        self.assert_decisions("deny", [script])

    def test_asks_for_ask_rules(self) -> None:
        self.assert_decisions(
            "ask",
            [
                "git -C dir checkout -- file",
                "git -C dir config user.name",
                "git -C dir push origin :branch",
                "git -C dir push origin --delete branch",
                "git -c key=value reset --hard",
            ],
        )

    def test_deny_wins_over_an_earlier_ask(self) -> None:
        self.assertEqual(
            decision("git -C dir reset --hard && git -C dir push origin main"), "deny"
        )

    def test_ignores_uncovered_commands(self) -> None:
        self.assert_decisions(
            None,
            [
                "git -C dir status",
                "git -C dir push origin branch",
                "git -C push log main",
                "git -C dir push origin branch && git -C dir log main",
                "git -C dir push origin branch > main.log",
                "git --version",
                "git -C dir",
                "",
            ],
        )

    def test_ignores_commands_quoted_as_text(self) -> None:
        self.assert_decisions(
            None,
            [
                'git -C dir commit -m "Block git -C dir push origin main"',
                "git -C dir commit -m 'Block $(git -C dir push origin main)'",
                "git -C dir commit -F - <<'EOF'\ngit -C dir push origin main\nEOF",
                "true # git -C dir push origin main",
            ],
        )

    def test_leaves_commands_without_global_options_to_claude_code(self) -> None:
        self.assertIsNone(decision("git push origin main"))


class MatchesTest(unittest.TestCase):
    def test_trailing_wildcard_also_matches_the_bare_command(self) -> None:
        for rule in ("Bash(git gc:*)", "Bash(git gc *)"):
            with self.subTest(rule):
                self.assertTrue(guard.matches(rule, "git gc"))
                self.assertTrue(guard.matches(rule, "git gc --prune"))
                self.assertFalse(guard.matches(rule, "git gcx"))


class HookProtocolTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = pathlib.Path(directory.name)
        (root / "settings.json").write_text(json.dumps({"permissions": PERMISSIONS}))
        (root / "hooks").mkdir()
        self.hook = root / "hooks" / "guard.py"
        shutil.copy(SCRIPT, self.hook)
        for module in ("git_options.py", "shell_commands.py"):
            shutil.copy(SCRIPT.with_name(module), root / "hooks")

    def run_hook(self, stdin: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self.hook], input=stdin, capture_output=True, text=True, check=False
        )

    def test_reads_rules_from_settings_json(self) -> None:
        result = self.run_hook(
            json.dumps({"tool_input": {"command": "git -C dir push origin main"}})
        )
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn("Bash(git push*main*)", output["permissionDecisionReason"])

    def test_fails_on_malformed_input(self) -> None:
        self.assertNotEqual(self.run_hook("not json").returncode, 0)


if __name__ == "__main__":
    unittest.main()
