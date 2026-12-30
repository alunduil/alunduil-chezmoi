import pathlib
import runpy
import unittest
from types import SimpleNamespace
from typing import Any

ui = SimpleNamespace(
    **runpy.run_path(str(pathlib.Path(__file__).with_name("unmanaged-inventory")))
)


def package(
    name: str, priority: str = "optional", provides: str = "", depends: str = ""
) -> str:
    """One dpkg-query line in the script's field order."""
    return f"{name}\tinstalled\t{priority}\t{provides}\t\t{depends}\t"


def packages(*lines: str) -> Any:
    return ui.parse_packages("\n".join(lines))


class ParsePackagesTest(unittest.TestCase):
    def test_strips_versions_and_architectures(self) -> None:
        parsed = packages(package("a", depends="b (>= 1.0), c:any, d | e"))
        self.assertEqual(
            parsed["a"].dependencies,
            (frozenset({"b"}), frozenset({"c"}), frozenset({"d", "e"})),
        )

    def test_skips_packages_not_installed(self) -> None:
        parsed = ui.parse_packages("gone\tconfig-files\toptional\t\t\t\t")
        self.assertEqual(parsed, {})


class KeptPackagesTest(unittest.TestCase):
    def test_follows_dependencies_transitively(self) -> None:
        installed = packages(
            package("a", depends="b"), package("b", depends="c"), package("c")
        )
        self.assertEqual(ui.kept_packages({"a"}, installed), {"a", "b", "c"})

    def test_resolves_virtual_packages_to_installed_providers(self) -> None:
        installed = packages(
            package("a", depends="mail-transport-agent"),
            package("postfix", provides="mail-transport-agent"),
        )
        self.assertEqual(ui.kept_packages({"a"}, installed), {"a", "postfix"})

    def test_keeps_every_installed_alternative(self) -> None:
        installed = packages(package("a", depends="b | c"), package("b"), package("c"))
        self.assertEqual(ui.kept_packages({"a"}, installed), {"a", "b", "c"})

    def test_roots_at_base_priorities(self) -> None:
        installed = packages(
            package("base", priority="required", depends="lib"), package("lib")
        )
        self.assertEqual(ui.kept_packages(set(), installed), {"base", "lib"})

    def test_leaves_out_unreached_packages(self) -> None:
        installed = packages(package("a"), package("stray"))
        self.assertEqual(ui.kept_packages({"a"}, installed), {"a"})

    def test_ignores_declared_packages_not_installed(self) -> None:
        self.assertEqual(ui.kept_packages({"missing"}, packages()), set())


class ParseOwnersTest(unittest.TestCase):
    def test_maps_unit_names_to_packages(self) -> None:
        output = (
            "openssh-server: /lib/systemd/system/ssh.service\n"
            "a:amd64, b: /usr/lib/systemd/user/x@.service\n"
            "diversion by foo from: /lib/systemd/system/y.service\n"
        )
        self.assertEqual(
            ui.parse_owners(output),
            {"ssh.service": {"openssh-server"}, "x@.service": {"a", "b"}},
        )


class UnmanagedUnitsTest(unittest.TestCase):
    def test_reports_only_units_neither_deployed_nor_kept(self) -> None:
        units = ui.unmanaged_units(
            enabled={
                "deployed.timer",
                "kept.service",
                "stray.service",
                "loose.service",
            },
            deployed={"deployed.timer"},
            owners={"kept.service": {"pkg"}, "stray.service": {"other"}},
            kept={"pkg"},
        )
        self.assertEqual(units, {"stray.service", "loose.service"})


class HomeEntriesTest(unittest.TestCase):
    def test_keeps_only_top_level_dot_and_config_entries(self) -> None:
        unmanaged = {
            ".cache",
            ".config/gcx",
            ".config/gcx/config.yaml",
            ".ssh/known_hosts",
            "Projects",
        }
        self.assertEqual(ui.home_entries(unmanaged), {".cache", ".config/gcx"})


class UndroppedTest(unittest.TestCase):
    dropped = ui.parse_dropped(
        """
        [[dropped]]
        kind = "package"
        patterns = ["gstreamer1.0-*"]
        reason = "one-off"
        """
    )

    def test_filters_matching_items_of_the_same_kind(self) -> None:
        items = {"gstreamer1.0-tools", "gdb"}
        self.assertEqual(ui.undropped("package", items, self.dropped), {"gdb"})

    def test_leaves_other_kinds_alone(self) -> None:
        items = {"gstreamer1.0-x"}
        self.assertEqual(ui.undropped("unit", items, self.dropped), items)


def dropped_entry(
    kind: str = "package", patterns: str = '["x"]', reason: str = "why"
) -> str:
    return f'[[dropped]]\nkind = "{kind}"\npatterns = {patterns}\nreason = "{reason}"\n'


class ParseDroppedTest(unittest.TestCase):
    def test_rejects_an_entry_without_patterns(self) -> None:
        with self.assertRaisesRegex(ValueError, "no patterns"):
            ui.parse_dropped(dropped_entry(patterns="[]"))

    def test_rejects_an_unknown_kind(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown kind"):
            ui.parse_dropped(dropped_entry(kind="pacakge"))

    def test_rejects_a_blank_reason(self) -> None:
        with self.assertRaisesRegex(ValueError, "no reason"):
            ui.parse_dropped(dropped_entry(reason=" "))

    def test_accepts_the_committed_list(self) -> None:
        ui.parse_dropped(ui.DROPPED.read_text())


if __name__ == "__main__":
    unittest.main()
