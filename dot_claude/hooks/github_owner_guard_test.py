import json
import pathlib
import subprocess
import tempfile
import unittest

from github_owner_guard.mcp import check_mcp
from github_owner_guard.owners import Blocked
from github_owner_guard.shell import Shell
from shell_commands import simple_commands

SCRIPT = pathlib.Path(__file__).with_name("executable_github-owner-guard.py")


class BashTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = pathlib.Path(directory.name)
        self.checkout("own", origin="git@github.com:alunduil/repo.git")
        self.checkout("other", origin="https://github.com/other/repo.git")
        self.checkout(
            "fork",
            origin="git@github.com:alunduil/repo.git",
            upstream="https://github.com/other/repo",
        )

    def checkout(self, name: str, **remotes: str) -> None:
        directory = self.root / name
        subprocess.run(["git", "init", "-q", directory], check=True)
        for remote, url in remotes.items():
            subprocess.run(
                ["git", "-C", directory, "remote", "add", remote, url], check=True
            )

    def reason(self, script: str, cwd: str = "own", gh_repo: str = "") -> str:
        shell = Shell(str(self.root / cwd), gh_repo)
        try:
            for words in simple_commands(script):
                shell.run(words)
        except Blocked as blocked:
            return str(blocked)
        return ""

    def assert_foreign(self, *scripts: str, cwd: str = "own") -> None:
        for script in scripts:
            with self.subTest(script):
                self.assertIn("owned by other", self.reason(script, cwd))

    def assert_unreadable(self, *scripts: str, cwd: str = "own") -> None:
        for script in scripts:
            with self.subTest(script):
                self.assertIn("can't tell", self.reason(script, cwd))

    def assert_allowed(self, *scripts: str, cwd: str = "own") -> None:
        for script in scripts:
            with self.subTest(script):
                self.assertEqual(self.reason(script, cwd), "")

    def test_blocks_subcommands_that_name_another_owner(self) -> None:
        self.assert_foreign(
            "gh issue create --repo other/repo --title x",
            "gh issue create -R other/repo -t x",
            "gh issue -R other/repo create",
            "gh -R other/repo issue create",
            "gh --repo=other/repo issue create",
            "gh issue create -F <(printf x) -R other/repo",
            "gh repo set-default other/repo && gh issue create -t x",
            "gh issue comment 5 --repo=github.com/other/repo -b x",
            "gh pr create -dRother/repo",
            "gh pr review -c https://github.com/other/repo/pull/5 -b x",
            "gh pr merge --squash https://github.com/other/repo/pull/5",
            "gh issue create -R alunduil/repo --parent https://github.com/other/repo/issues/1",
            "gh issue transfer 5 other/repo",
            "gh repo edit other/repo --description x",
            "gh repo create other/new --private",
            "gh repo fork alunduil/repo --org other",
            "gh secret set NAME --org other",
            "gh workflow run ci.yml -R other/repo",
            "GH_REPO=other/repo gh issue create -t x",
            "export GH_REPO=other/repo; gh issue create -t x",
        )

    def test_blocks_api_writes_to_another_owner(self) -> None:
        self.assert_foreign(
            "gh api repos/other/repo/issues -f title=x",
            "gh api /repos/other/repo/issues --raw-field=title=x",
            "gh api https://api.github.com/repos/other/repo/issues -Ftitle=x",
            "gh api -XPATCH repos/other/repo/issues/5",
            "gh api --method DELETE repos/other/repo/issues/comments/5",
            "gh api repos/other/repo/issues --input body.json",
            "gh api repos/other/$repo/issues -f title=x",
            "GH_REPO=other/repo gh api repos/{owner}/{repo}/issues -f title=x",
        )

    def test_finds_a_write_inside_a_longer_script(self) -> None:
        self.assert_foreign(
            "out=$(gh api repos/other/repo/issues -f title=x)",
            'echo "$(gh issue create -R other/repo)"',
            'read -r a <<<"$(gh api repos/other/repo/issues -f title=x)"',
            "true && timeout 5 gh issue create -R other/repo",
            "if ! gh issue create -R other/repo; then exit 1; fi",
            "for n in 1 2; do gh issue comment $n -R other/repo -b x; done",
            "gh issue create -R alunduil/repo; gh issue create -R other/repo",
            "cat <<'EOF' | gh issue create -R other/repo -F -\nbody\nEOF",
        )

    def test_blocks_a_write_without_a_readable_target(self) -> None:
        self.assert_unreadable(
            'gh issue create -R "$repo" -t x',
            'gh api "repos/$repo/issues" -f title=x',
            "gh api repos/${owner}/repo/issues -f title=x",
            'gh api "$endpoint" -X POST',
            'gh api -X "$method" "$endpoint"',
            "gh api repositories/5/issues -f title=x",
            'gh issue comment "$url" -b x',
            'gh issue comment --body-file body.md "$url"',
            "gh pr list | xargs -I{} gh issue comment {} -b x",
            "gh pr list | xargs gh issue comment -b x",
            "cd ~- && gh issue create -t x",
            'cd "$directory" && gh issue create -t x',
            "cd missing && gh issue create -t x",
            'git push "$remote" branch',
            'git -C "$directory" push',
            "git push missing branch",
        )

    def test_uses_the_checkout_when_the_command_names_no_repository(self) -> None:
        scripts = (
            "gh issue create -t x",
            "gh api repos/{owner}/{repo}/issues -f title=x",
            "gh api repos/:owner/:repo/issues -f title=x",
        )
        self.assert_allowed(*scripts, cwd="own")
        self.assert_foreign(*scripts, cwd="other")
        self.assert_foreign(*scripts, cwd="fork")
        self.assert_unreadable(*scripts, cwd=".")
        self.assert_foreign("cd ../other && gh issue create -t x")

    def configure(self, name: str, key: str, value: str) -> None:
        subprocess.run(
            ["git", "-C", self.root / name, "config", key, value], check=True
        )

    def test_respects_the_repository_chosen_with_gh_repo_set_default(self) -> None:
        self.configure("own", "remote.origin.gh-resolved", "other/repo")
        self.assert_foreign("gh issue create -t x")
        self.configure("fork", "remote.origin.gh-resolved", "base")
        self.assert_allowed("gh issue create -t x", cwd="fork")

    def test_respects_the_configured_push_remote(self) -> None:
        self.configure("fork", "remote.pushDefault", "upstream")
        self.assert_foreign("git push", cwd="fork")

    def test_uses_gh_repo_from_the_environment(self) -> None:
        self.assertIn("owned by other", self.reason("gh pr create", "own", "other/r"))

    def test_checks_the_remote_of_a_push(self) -> None:
        self.assert_foreign(
            "git push https://github.com/other/repo.git branch",
            "git push git@github.com:other/repo branch",
            "git -C ../other push -u origin branch",
            "git --git-dir ../other/.git push origin branch",
            "git -C ../fork push upstream branch",
            "cd ../other && git push",
            "git remote set-url origin https://github.com/other/repo && git push",
        )
        self.assert_allowed(
            "git push",
            "git push -u origin branch",
            "git -C ../fork push",
            "git -C ../fork push -o ci.skip origin branch",
            "git push ../mirror branch",
            "git remote add new git@github.com:alunduil/new.git && git push new branch",
            "git -C ../other fetch origin",
        )

    def test_allows_writes_to_the_operators_repositories(self) -> None:
        self.assert_allowed(
            "gh issue create -R alunduil/repo -t x",
            "gh issue create -R Dungeon-Studio/repo -t x",
            "gh issue comment https://github.com/qua-world/repo/issues/5 -b x",
            'gh issue comment "$n" -R alunduil/repo -b x',
            'gh api "repos/alunduil/$repo/issues" -f title=x',
            "gh issue create -R alunduil/repo -b https://github.com/other/repo/issues/5",
            "gh issue create -R alunduil/repo --blocked-by https://github.com/other/repo/issues/5",
            "gh issue close 5 -R alunduil/repo -c 'See https://github.com/other/repo/pull/5'",
            "gh pr merge 5 -R alunduil/repo --subject https://github.com/other/repo/pull/5",
            "gh pr create -R alunduil/repo --draft -b https://github.com/other/repo/pull/5",
            "gh pr list | xargs -I{} gh pr close {} -R alunduil/repo",
            "gh repo create new --private",
            "gh repo fork other/repo",
            "gh api user/repos -f name=new",
            cwd="other",
        )

    def test_allows_reads(self) -> None:
        self.assert_allowed(
            "gh issue view 5 -R other/repo",
            "gh issue develop 5 -R other/repo --list",
            "gh pr diff https://github.com/other/repo/pull/5",
            "gh repo clone other/repo",
            "gh repo deploy-key list -R other/repo",
            "gh search issues --repo other/repo text",
            "gh issue create -R other/repo --help",
            "gh api repos/other/repo/issues --jq '.[].title'",
            'gh api "repos/$repo/issues" --paginate',
            "gh api -X GET search/issues -f q=x",
            "grep -rn 'gh issue create -R other/repo' docs",
            "git commit -m 'Run gh issue create -R other/repo'",
            'git commit -m "Run \\`gh issue create -R other/repo\\`"',
            "gh issue create -R other/repo -h",
            "gh --version --verbose",
            "cd ~- && ls",
        )

    def test_allows_graphql_reads_and_blocked_by_edges(self) -> None:
        self.assert_allowed(
            """gh api graphql -f query='{ repository(owner: "other") { id } }'""",
            """gh api graphql -F n=5 -f query='query($n: Int!) { a: node(id: $n) { id } }'""",
            'gh api graphql -f query="query { repository(owner: \\"$o\\") { id } }"',
            """gh api graphql -f query='{ search(query: "mutation { addComment }") { id } }'""",
            'gh api graphql -f a="$A" -f query=\'mutation($a: ID!) {\n'
            "  x: addBlockedBy(input: {issueId: $a}) { issue { number } }\n"
            "  removeBlockedBy(input: {issueId: $a}) { issue { number } }\n}'",
        )

    def test_blocks_other_graphql_mutations(self) -> None:
        self.assert_unreadable(
            "gh api graphql -f query='mutation { createIssue(input: {}) { id } }'",
            "gh api graphql -f query='mutation query { addComment(input: {}) { id } }'",
            "gh api graphql -f query='mutation { addBlockedBy: addComment { id } }'",
            "gh api graphql -f query='mutation { addBlockedBy { id } addComment { id } }'",
            "gh api graphql -f query='query { a } mutation { addComment { id } }'",
            "gh api graphql -f query='mutation { ...F } fragment F on Mutation { a }'",
            "gh api graphql -f query='# query\nmutation { addComment { id } }'",
            'gh api graphql -f query="mutation { $fields }"',
        )

    def test_blocks_graphql_it_cannot_read(self) -> None:
        self.assert_unreadable(
            'gh api graphql -f query="$query"',
            "gh api graphql -F query=@query.graphql",
            "gh api graphql --input body.json",
        )


class McpTest(unittest.TestCase):
    def blocked(self, tool: str, **arguments: str) -> bool:
        try:
            check_mcp(tool, arguments)
        except Blocked:
            return True
        return False

    def test_blocks_writes_outside_the_allowed_owners(self) -> None:
        self.assertTrue(self.blocked("issue_write", owner="other"))
        self.assertTrue(self.blocked("issue_write"))
        self.assertTrue(
            self.blocked("issue_write", owner="alunduil", parent_owner="other")
        )
        self.assertTrue(self.blocked("create_repository", organization="other"))
        self.assertTrue(self.blocked("tool_added_later", owner="other"))

    def test_allows_the_operators_repositories(self) -> None:
        self.assertFalse(self.blocked("issue_write", owner="alunduil"))
        self.assertFalse(self.blocked("create_repository", name="new"))
        self.assertFalse(self.blocked("fork_repository", owner="other"))

    def test_allows_reads(self) -> None:
        for tool in ("issue_read", "get_me", "list_issues", "search_code"):
            with self.subTest(tool):
                self.assertFalse(self.blocked(tool, owner="other"))


class HookProtocolTest(unittest.TestCase):
    def run_hook(self, stdin: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python3", SCRIPT],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_denies_each_kind_of_tool(self) -> None:
        for tool, arguments in (
            ("Bash", {"command": "gh issue create -R other/repo"}),
            ("mcp__github__issue_write", {"owner": "other"}),
        ):
            with self.subTest(tool):
                call = {"tool_name": tool, "tool_input": arguments, "cwd": "/"}
                result = self.run_hook(json.dumps(call))
                output = json.loads(result.stdout)["hookSpecificOutput"]
                self.assertEqual(output["permissionDecision"], "deny")

    def test_fails_on_malformed_input(self) -> None:
        self.assertNotEqual(self.run_hook("not json").returncode, 0)


if __name__ == "__main__":
    unittest.main()
