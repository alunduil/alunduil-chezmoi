import pathlib
import runpy
import unittest
from types import SimpleNamespace

dfv = SimpleNamespace(
    **runpy.run_path(str(pathlib.Path(__file__).with_name("data-flow-views")))
)

LEVEL0 = """flowchart TB
  user[Operator]
  subgraph acct[User account: the operator]
    sign(1.0 Sign)
    key[(D1 Key)]
    subgraph inner[Inner: the operator]
      send(2.0 Send)
    end
  end
  remote[Remote]
  user -->|request| sign
  key -->|key| sign
  sign -->|signature| key
  sign -->|signed request| send
  send -->|signed request| remote
  remote -->|reply| send
  send -->|reply| user
  send -->|status| user
"""


def page(level0: str = LEVEL0, views: str = "") -> str:
    return (
        "# Page\n\n"
        + views
        + "<!-- data-flow: level-0 -->\n```mermaid\n"
        + level0
        + "```\n"
    )


def view(name: str) -> str:
    return f"<!-- data-flow: {name} -->\n```mermaid\nstale\n```\n\n"


class Problems(unittest.TestCase):
    def test_a_valid_diagram_has_none(self) -> None:
        self.assertEqual(dfv.problems(dfv.parse(LEVEL0)), [])

    def test_a_flow_between_two_passive_elements(self) -> None:
        d = dfv.parse(LEVEL0 + "  user -->|leak| key\n")
        self.assertIn("leak: user to key skips a process", dfv.problems(d))

    def test_a_process_without_an_output(self) -> None:
        d = dfv.parse(LEVEL0 + "  idle(3.0 Idle)\n  user -->|poke| idle\n")
        self.assertIn("idle: no output", dfv.problems(d))

    def test_a_repeated_flow(self) -> None:
        d = dfv.parse(LEVEL0 + "  key -->|key| sign\n")
        self.assertIn("key: key to sign repeats", dfv.problems(d))

    def test_a_flow_to_an_undeclared_node(self) -> None:
        d = dfv.parse(LEVEL0 + "  sign -->|lost| nowhere\n")
        self.assertIn("lost: no node nowhere", dfv.problems(d))


class Context(unittest.TestCase):
    def test_flows_to_one_entity_share_an_edge_per_direction(self) -> None:
        text = dfv.context(dfv.parse(LEVEL0))
        self.assertIn('  system -->|"reply<br>status"| user', text)
        self.assertIn('  user -->|"request"| system', text)

    def test_internal_flows_are_left_out(self) -> None:
        self.assertNotIn("signature", dfv.context(dfv.parse(LEVEL0)))


class Boundary(unittest.TestCase):
    def test_only_flows_that_cross_it_are_drawn(self) -> None:
        text = dfv.boundary(dfv.parse(LEVEL0), "inner")
        self.assertIn('  sign -->|"signed request"| send', text)
        self.assertIn('  remote -->|"reply"| send', text)
        self.assertNotIn("signature", text)
        self.assertNotIn("key[(", text)

    def test_its_members_sit_inside_the_subgraph(self) -> None:
        text = dfv.boundary(dfv.parse(LEVEL0), "inner")
        self.assertIn(
            "  subgraph inner[Inner: the operator]\n    send(2.0 Send)\n  end", text
        )

    def test_an_unknown_boundary(self) -> None:
        with self.assertRaises(ValueError):
            dfv.boundary(dfv.parse(LEVEL0), "missing")


class Rewrite(unittest.TestCase):
    def test_views_are_redrawn_and_settle(self) -> None:
        once, found = dfv.rewrite(page(views=view("context") + view("boundary inner")))
        self.assertEqual(found, [])
        self.assertNotIn("stale", once)
        self.assertEqual(dfv.rewrite(once), (once, []))

    def test_a_broken_level0_leaves_the_page_alone(self) -> None:
        before = page(LEVEL0 + "  user -->|leak| key\n", view("context"))
        after, found = dfv.rewrite(before)
        self.assertEqual(after, before)
        self.assertTrue(found)

    def test_a_page_without_a_source(self) -> None:
        _, found = dfv.rewrite("# Page\n\n" + view("context"))
        self.assertEqual(found, ["want one level-0 block, found 0"])

    def test_an_unknown_view_is_reported(self) -> None:
        _, found = dfv.rewrite(page(views=view("boundary missing")))
        self.assertEqual(found, ["no boundary missing"])


if __name__ == "__main__":
    unittest.main()
