"""Issue #90 scoring: parse, naming, and the verdict rule.

Rows are made up here; no model runs.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _load():
    spec = importlib.util.spec_from_file_location(
        "py_harness_probe_algorithm", ROOT / "scripts" / "measure" / "probe_algorithm.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pa = _load()


class GenericBodyTest(unittest.TestCase):
    def test_one_action_and_no_baked_function(self) -> None:
        self.assertEqual(pa.GENERIC.count("Action:"), 1)
        self.assertNotIn("index_of", pa.GENERIC)
        self.assertNotIn("while low <= high", pa.GENERIC)

    def test_control_is_the_kit_skill(self) -> None:
        self.assertEqual(pa.VARIANTS["control"], {})
        self.assertIn("index_of", (ROOT / "skills" / "write-algorithm" / "SKILL.md").read_text(encoding="utf-8"))


class NamedTest(unittest.TestCase):
    def test_stack_named_index_of_is_wrong(self) -> None:
        row = {"path": "pkg/index_of.py", "draft": "def index_of(items, target):\n"}
        self.assertFalse(pa.named_ok(row, pa.TASKS["stack"][1]))

    def test_stack_class_is_right(self) -> None:
        row = {"path": "pkg/structures.py", "draft": "class Stack:\n    def push(self, item):\n"}
        self.assertTrue(pa.named_ok(row, pa.TASKS["stack"][1]))


class VerdictTest(unittest.TestCase):
    def _cells(self, parsed: int) -> dict:
        return {
            "control": {"search": {"runs": 3, "parsed": 3}},
            "generic": {"search": {"runs": 3, "parsed": 3}, "stack": {"runs": 3, "parsed": parsed}},
        }

    def test_generic_that_parses_retargets(self) -> None:
        self.assertIn("generic skill still parses", pa.verdict(self._cells(2)))

    def test_generic_that_drops_parse_keeps_the_baked_skill(self) -> None:
        self.assertIn("keep the baked", pa.verdict(self._cells(1)))


class RunTest(unittest.TestCase):
    def test_generic_rows_carry_the_override(self) -> None:
        seen = []

        def probe(project, task, *, model, skills, max_tokens, skill_overrides):
            seen.append((tuple(skills), bool(skill_overrides)))
            return {"action": "edit", "path": "pkg/stack.py", "draft": "class Stack:\n"}

        rows = pa.run("m", 1, 50, probe=probe)
        self.assertEqual(len(rows), 4)
        self.assertEqual({s for s, _ in seen}, {("write-algorithm",)})
        self.assertEqual([o for _, o in seen], [False, False, True, True])
        self.assertEqual(pa.summarise(rows)["generic"]["stack"]["parsed"], 1)


if __name__ == "__main__":
    unittest.main()
