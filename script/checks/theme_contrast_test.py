import pathlib
import runpy
import unittest
from types import SimpleNamespace

tc = SimpleNamespace(
    **runpy.run_path(str(pathlib.Path(__file__).with_name("theme-contrast")))
)

RGB = tuple[int, int, int]
Blocks = dict[str, dict[str, RGB]]

WHITE: RGB = (255, 255, 255)
BLACK: RGB = (0, 0, 0)


def terminal(**overrides: RGB) -> dict[str, RGB]:
    """Sixteen distinct greys above 7:1 on black, each bright a step up."""
    colors = {
        slot: (170 + i + 50 * (i >= 8),) * 3 for i, slot in enumerate(tc.TERMINAL_SLOTS)
    }
    colors["black"] = (10, 10, 10)
    colors.update(overrides)
    return colors


def dark_theme(**terminal_overrides: RGB) -> Blocks:
    return {
        "text_unselected": {"base": WHITE, "background": BLACK},
        "terminal_colors": terminal(**terminal_overrides),
    }


class ParseTheme(unittest.TestCase):
    def test_reads_nested_blocks(self) -> None:
        text = "themes {\n    t {\n        text_unselected {\n            base 1 2 3\n            background 4 5 6\n        }\n    }\n}\n"
        self.assertEqual(
            tc.parse_theme(text),
            {"text_unselected": {"base": (1, 2, 3), "background": (4, 5, 6)}},
        )


def flagged(failures: list[str]) -> set[str]:
    """The keys named in failures, whichever viewing condition failed."""
    return {f.split(" is ")[0] for f in failures}


class UiFailures(unittest.TestCase):
    def test_flags_foreground_below_aaa_against_its_own_block(self) -> None:
        blocks = dark_theme()
        blocks["ribbon"] = {"base": (120, 120, 120), "background": (100, 100, 100)}
        self.assertEqual(flagged(tc.ui_failures(blocks)), {"ribbon.base"})

    def test_foreground_must_also_hold_under_night_light(self) -> None:
        blocks = dark_theme()
        # 9:1 on white, but nearly all its luminance is red. Night Light keeps
        # red and takes about half of white's.
        blocks["ribbon"] = {"base": (150, 0, 40), "background": WHITE}
        failures = tc.ui_failures(blocks)
        self.assertEqual(len(failures), 1)
        self.assertTrue(failures[0].endswith("under Night Light"))

    def test_block_without_background_is_measured_against_the_page(self) -> None:
        blocks = dark_theme()
        blocks["multiplayer_user_colors"] = {"player_1": (30, 30, 30)}
        self.assertIn("multiplayer_user_colors.player_1", tc.ui_failures(blocks)[0])


class TerminalFailures(unittest.TestCase):
    def test_passing_palette(self) -> None:
        self.assertEqual(tc.terminal_failures(dark_theme()), [])

    def test_background_role_slot_is_exempt_only_for_its_hue(self) -> None:
        self.assertEqual(tc.terminal_failures(dark_theme(black=BLACK)), [])
        self.assertEqual(
            flagged(tc.terminal_failures(dark_theme(white=(20, 20, 20)))),
            {"terminal_colors.white"},
        )

    def test_bright_too_close_to_its_normal_fails(self) -> None:
        failures = tc.terminal_failures(dark_theme(bright_cyan=(178, 172, 172)))
        self.assertEqual(flagged(failures), {"terminal_colors.bright_cyan"})

    def test_light_theme_needs_a_wider_bright_step(self) -> None:
        # Hard to tell apart on a light page, despite a 1.5:1 contrast ratio.
        pair = {"green": (15, 91, 0), "bright_green": (10, 61, 0)}
        step = tc.BRIGHT_STEP
        self.assertEqual(tc.bright_step_failures(pair, step["dark"]), [])
        self.assertEqual(
            flagged(tc.bright_step_failures(pair, step["light"])),
            {"terminal_colors.bright_green"},
        )

    def test_merged_slots_fail(self) -> None:
        failures = tc.terminal_failures(dark_theme(bright_red=terminal()["red"]))
        self.assertTrue(any("15 distinct" in f for f in failures))

    def test_missing_slot_fails(self) -> None:
        blocks = dark_theme()
        del blocks["terminal_colors"]["cyan"]
        self.assertTrue(any("lacks cyan" in f for f in tc.terminal_failures(blocks)))


class KittyFailures(unittest.TestCase):
    def kitty_for(self, blocks: Blocks) -> dict[str, RGB]:
        colors = {"foreground": WHITE, "background": BLACK}
        for i, slot in enumerate(tc.TERMINAL_SLOTS):
            colors[f"color{i}"] = blocks["terminal_colors"][slot]
        return colors

    def test_matching_kitty_passes(self) -> None:
        blocks = dark_theme()
        self.assertEqual(tc.kitty_failures(self.kitty_for(blocks), blocks), [])

    def test_drifted_slot_fails(self) -> None:
        blocks = dark_theme()
        kitty = self.kitty_for(blocks)
        kitty["color4"] = (1, 2, 3)
        self.assertEqual(
            tc.kitty_failures(kitty, blocks),
            ["kitty color4 differs from chromeos-dark"],
        )


class Contrast(unittest.TestCase):
    def test_grey_pair_is_unchanged_under_night_light(self) -> None:
        # A tint scales every grey equally, so their ratio holds.
        grey, light = (90, 90, 90), (230, 230, 230)
        self.assertAlmostEqual(
            tc.contrast(grey, light, tc.NIGHT_LIGHT), tc.contrast(grey, light)
        )


class ParseKitty(unittest.TestCase):
    def test_reads_hex(self) -> None:
        self.assertEqual(
            tc.parse_kitty("color4  #9ad3ff\nbackground #493544\n"),
            {"color4": (0x9A, 0xD3, 0xFF), "background": (0x49, 0x35, 0x44)},
        )
