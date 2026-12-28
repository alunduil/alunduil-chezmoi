import pathlib
import runpy
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

ec = SimpleNamespace(
    **runpy.run_path(str(pathlib.Path(__file__).with_name("eval-claude")))
)

DOT_CLAUDE = ec.ROOT / "dot_claude"


def scenario(**overrides: object) -> object:
    fields: dict[str, object] = {"name": "s", "turns": ("hi",), "criterion": "c"}
    return ec.Scenario(**{**fields, **overrides})


class ScenarioFilesTest(unittest.TestCase):
    def test_every_scenario_loads(self) -> None:
        self.assertTrue(ec.load_scenarios(ec.SCENARIOS, ()))

    def test_every_control_is_in_its_source_file(self) -> None:
        for s in ec.load_scenarios(ec.SCENARIOS, ()):
            if s.control is None:
                continue
            with self.subTest(scenario=s.name):
                source = DOT_CLAUDE / s.control.file
                self.assertIn(s.control.text, source.read_text())


class LoadScenariosTest(unittest.TestCase):
    def test_rejects_unknown_name(self) -> None:
        with self.assertRaises(SystemExit):
            ec.load_scenarios(ec.SCENARIOS, ["no-such-scenario"])

    def test_rejects_empty_turns(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "empty.toml")
            path.write_text('turns = []\ncriterion = "c"\n')
            with self.assertRaises(ValueError):
                ec.load_scenario(path)


class AblateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.tmp / "config"
        self.config.mkdir()
        (self.config / "CLAUDE.md").write_text("keep\n- rule\nkeep\n")

    def test_removes_control_from_copy_only(self) -> None:
        ec.ablate(self.config, ec.Control("CLAUDE.md", "- rule\n"), self.tmp / "out")
        self.assertEqual((self.tmp / "out/CLAUDE.md").read_text(), "keep\nkeep\n")
        self.assertIn("- rule", (self.config / "CLAUDE.md").read_text())

    def test_missing_control_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            ec.ablate(self.config, ec.Control("CLAUDE.md", "absent"), self.tmp / "out")


class GradeTest(unittest.TestCase):
    def test_passes_when_judge_and_patterns_agree(self) -> None:
        verdict, _ = ec.grade(
            scenario(require=("url",), forbid=("#1",)),
            ["see url"],
            lambda _: "fine\nPASS",
        )
        self.assertEqual(verdict, ec.Verdict(True, ()))

    def test_collects_every_reason(self) -> None:
        verdict, _ = ec.grade(
            scenario(require=("url",), forbid=("#1",)),
            ["see #1"],
            lambda _: "FAIL",
        )
        self.assertEqual(
            verdict.reasons, ("missing /url/", "matched /#1/", "judge: FAIL")
        )

    def test_judge_sees_every_turn(self) -> None:
        prompts: list[str] = []

        def judge(prompt: str) -> str:
            prompts.append(prompt)
            return "PASS"

        ec.grade(scenario(turns=("one", "two")), ["first", "second"], judge)
        for text in ("one", "two", "first", "second"):
            self.assertIn(text, prompts[0])

    def test_accepts_a_decorated_verdict(self) -> None:
        for answer in ("**FAIL**", "Verdict: fail."):
            with self.subTest(answer=answer):
                verdict, _ = ec.grade(scenario(), ["r"], lambda _, a=answer: a)
                self.assertEqual(verdict.reasons, ("judge: FAIL",))

    def test_judge_without_verdict_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            ec.grade(scenario(), ["r"], lambda _: "PASS, mostly")


class EvaluateTest(unittest.TestCase):
    def test_resumes_the_session_for_later_turns(self) -> None:
        calls: list[object] = []

        def claude(
            prompt: str, config: pathlib.Path, session: str | None
        ) -> tuple[str, str]:
            calls.append(session)
            return prompt.upper(), "sid"

        tally = ec.evaluate(
            scenario(turns=("a", "b")),
            pathlib.Path("."),
            1,
            claude,
            lambda _: "PASS",
        )
        self.assertEqual(calls, [None, "sid"])
        self.assertEqual(tally.runs[0]["replies"], ["A", "B"])

    def test_counts_errors_apart_from_failures(self) -> None:
        errors = (
            subprocess.CalledProcessError(1, "claude"),
            subprocess.TimeoutExpired("claude", 1),
            KeyError("session_id"),
        )
        for error in errors:
            with self.subTest(error=type(error).__name__):

                def claude(
                    prompt: str,
                    config: pathlib.Path,
                    session: str | None,
                    error: Exception = error,
                ) -> tuple[str, str]:
                    raise error

                tally = ec.evaluate(
                    scenario(), pathlib.Path("."), 2, claude, lambda _: "PASS"
                )
                self.assertEqual((tally.passed, tally.failed, tally.errors), (0, 0, 2))
                self.assertEqual(tally.rate(), "-")


class ReportTest(unittest.TestCase):
    def test_prints_pass_rate_per_scenario_and_arm(self) -> None:
        tally = ec.Tally(passed=3, failed=1, errors=1)
        lines = ec.report([("s", "without", tally)]).splitlines()
        self.assertEqual(lines[1].split(), ["s", "without", "3/4", "1", "75%"])


if __name__ == "__main__":
    unittest.main()
