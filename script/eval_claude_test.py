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
        with self.assertRaises(ValueError):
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


class PlanArmsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.tmp / "config"
        self.config.mkdir()
        (self.config / "CLAUDE.md").write_text("- rule\n")
        self.controlled = scenario(
            name="controlled", control=ec.Control("CLAUDE.md", "- rule\n")
        )

    def labels(self, arms: list[object]) -> list[tuple[str, str]]:
        return [(a.scenario.name, a.label) for a in arms]  # type: ignore[attr-defined]

    def test_adds_a_without_arm_only_for_controlled_scenarios(self) -> None:
        arms = ec.plan_arms([self.controlled, scenario()], self.config, self.tmp, True)
        self.assertEqual(
            self.labels(arms),
            [("controlled", "with"), ("controlled", "without"), ("s", "with")],
        )
        self.assertEqual((arms[1].config / "CLAUDE.md").read_text(), "")

    def test_runs_only_with_controls_unless_asked(self) -> None:
        arms = ec.plan_arms([self.controlled], self.config, self.tmp, False)
        self.assertEqual(self.labels(arms), [("controlled", "with")])

    def test_stale_control_fails_while_planning(self) -> None:
        stale = scenario(control=ec.Control("CLAUDE.md", "absent"))
        with self.assertRaises(ValueError):
            ec.plan_arms([stale], self.config, self.tmp, True)


class ParseVerdictTest(unittest.TestCase):
    def test_reads_the_last_line(self) -> None:
        self.assertTrue(ec.parse_verdict("FAIL would be wrong\nPASS"))

    def test_accepts_a_decorated_verdict(self) -> None:
        for answer in ("**FAIL**", "Verdict: fail."):
            with self.subTest(answer=answer):
                self.assertFalse(ec.parse_verdict(answer))

    def test_answer_without_verdict_is_an_error(self) -> None:
        for answer in ("", "PASS, mostly"):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                ec.parse_verdict(answer)


class GradeTest(unittest.TestCase):
    def test_passes_when_judge_and_patterns_agree(self) -> None:
        verdict = ec.grade(
            scenario(require=("url",), forbid=("#1",)), ["see url"], lambda _: "PASS"
        )
        self.assertTrue(verdict.passed)

    def test_collects_every_reason(self) -> None:
        verdict = ec.grade(
            scenario(require=("url",), forbid=("#1",)), ["see #1"], lambda _: "FAIL"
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


def arm(s: object) -> object:
    return ec.Arm(s, "with", pathlib.Path("."))


class EvaluateTest(unittest.TestCase):
    def test_resumes_the_session_for_later_turns(self) -> None:
        calls: list[object] = []

        def claude(
            prompt: str, config: pathlib.Path, session: str | None
        ) -> tuple[str, str]:
            calls.append(session)
            return prompt.upper(), "sid"

        result = ec.evaluate(
            arm(scenario(turns=("a", "b"))), 1, claude, lambda _: "PASS"
        )
        self.assertEqual(calls, [None, "sid"])
        self.assertEqual(result.runs[0].replies, ("A", "B"))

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

                result = ec.evaluate(arm(scenario()), 2, claude, lambda _: "PASS")
                self.assertEqual(
                    (result.passed, result.scored, result.errors), (0, 0, 2)
                )
                self.assertEqual(result.rate(), "-")


class ReportTest(unittest.TestCase):
    def test_prints_pass_rate_per_scenario_and_arm(self) -> None:
        passed = ec.Run(verdict=ec.Verdict((), "PASS"))
        failed = ec.Run(verdict=ec.Verdict(("judge: FAIL",), "FAIL"))
        without = ec.Arm(scenario(), "without", pathlib.Path("."))
        result = ec.Result(without, [passed, passed, passed, failed, ec.Run(error="x")])
        lines = ec.report([result]).splitlines()
        self.assertEqual(lines[1].split(), ["s", "without", "3/4", "1", "75%"])


if __name__ == "__main__":
    unittest.main()
