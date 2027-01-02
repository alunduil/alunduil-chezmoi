import pathlib
import runpy
import tempfile
import unittest
from types import SimpleNamespace

ec = SimpleNamespace(
    **runpy.run_path(str(pathlib.Path(__file__).with_name("eval-claude")))
)

CONTROLS = ec.EVAL_DIR / "controls.toml"


class ControlsTest(unittest.TestCase):
    def test_every_control_is_in_its_source_file(self) -> None:
        for control in ec.load_controls(CONTROLS):
            with self.subTest(scenario=control.scenario):
                source = ec.ROOT / "dot_claude" / control.file
                self.assertIn(control.text, source.read_text())

    def test_every_control_names_a_scenario(self) -> None:
        scenarios = {p.stem for p in (ec.EVAL_DIR / "scenarios").glob("*.yaml")}
        for control in ec.load_controls(CONTROLS):
            with self.subTest(scenario=control.scenario):
                self.assertIn(control.scenario, scenarios)


class AblateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.tmp / "config"
        self.config.mkdir()
        (self.config / "CLAUDE.md").write_text("keep\n- one\n- two\nkeep\n")

    def control(self, text: str) -> object:
        return ec.Control("s", "CLAUDE.md", text)

    def test_removes_every_control_from_the_copy_only(self) -> None:
        controls = [self.control("- one\n"), self.control("- two\n")]
        ec.ablate(self.config, controls, self.tmp / "out")
        self.assertEqual((self.tmp / "out/CLAUDE.md").read_text(), "keep\nkeep\n")
        self.assertIn("- one", (self.config / "CLAUDE.md").read_text())

    def test_missing_control_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            ec.ablate(self.config, [self.control("absent")], self.tmp / "out")


class PassRatesTest(unittest.TestCase):
    def test_tabulates_each_scenario_and_provider(self) -> None:
        def group(name: str, label: str, passed: int) -> dict[str, object]:
            return {
                "description": name,
                "provider": {"label": label},
                "passed": passed,
                "failed": 4 - passed,
                "errors": 1,
            }

        output = {
            "results": {
                "repeatStability": {
                    "groups": [group("b", "with", 1), group("a", "without", 3)]
                }
            }
        }
        self.assertEqual(
            ec.pass_rates(output).splitlines()[2:],
            ["| a | without | 3/4 | 1 |", "| b | with | 1/4 | 1 |"],
        )


if __name__ == "__main__":
    unittest.main()
