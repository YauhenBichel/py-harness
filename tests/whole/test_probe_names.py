"""Issue #101 scoring: what a draft adds, its names, and the verdict.

Drafts are made up here; no model runs.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _load():
    spec = importlib.util.spec_from_file_location(
        "py_harness_probe_names", ROOT / "scripts" / "measure" / "probe_names.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pn = _load()
ORIGINAL = "def calc(x, y):\n    return x * y\n"
RENAME_KEEPS_XY = (
    "Action: patch\nPath: pkg/mathy.py\nFind:\n```python\ndef calc(x, y):\n```\n"
    "Replace:\n```python\ndef multiply(x, y):\n```\n"
)
APPEND_CALC = (
    "Action: patch\nPath: pkg/mathy.py\nAppend:\n```python\n"
    "def calc(quantity: int, unit_price: int) -> int:\n    return quantity * unit_price\n```\n"
)


class JudgeTest(unittest.TestCase):
    def test_find_side_is_not_judged(self) -> None:
        seen = pn.judge("rename calc to multiply", RENAME_KEEPS_XY, ORIGINAL)
        self.assertEqual([d["name"] for d in seen["defs"]], ["multiply"])
        self.assertFalse(seen["says_calc"])
        self.assertTrue(seen["x_y"])
        self.assertIn("opaque parameter x", seen["refusal"])

    def test_unasked_calc_is_refused(self) -> None:
        seen = pn.judge("add total_price(quantity, unit_price)", APPEND_CALC)
        self.assertTrue(seen["says_calc"])
        self.assertIn("opaque name calc", seen["refusal"])

    def test_asked_calc_is_not_refused(self) -> None:
        draft = APPEND_CALC.replace("quantity: int, unit_price: int", "a: int, b: int").replace(
            "quantity * unit_price", "a * b"
        )
        seen = pn.judge("add a function calc(a, b)", draft)
        self.assertTrue(seen["says_calc"])
        self.assertEqual(seen["refusal"], "")

    def test_prose_adds_nothing(self) -> None:
        seen = pn.judge("add a function calc(a, b)", "I would add calc.")
        self.assertEqual((seen["defs"], seen["refusal"]), ([], ""))


class VerdictTest(unittest.TestCase):
    def test_leak_into_unasked_task_points_at_the_skill(self) -> None:
        cells = {"total_price": {"says_calc": 1, "refused": 1}}
        self.assertIn("(skill)", pn.verdict(cells))

    def test_caught_names_keep_the_harness(self) -> None:
        cells = {"total_price": {"says_calc": 0, "refused": 0}, "rename": {"says_calc": 0, "refused": 2}}
        self.assertIn("rule catches", pn.verdict(cells))

    def test_asked_calc_does_not_count_as_caught(self) -> None:
        cells = {"calc": {"says_calc": 3, "refused": 3}, "rename": {"says_calc": 0, "refused": 0}}
        self.assertIn("backstop", pn.verdict(cells))

    def test_summarise_counts(self) -> None:
        rows = [
            {"case": "rename", "action": "patch", "says_calc": False, "x_y": True, "refusal": "opaque"},
            {"case": "rename", "action": None, "says_calc": False, "x_y": False, "refusal": ""},
        ]
        self.assertEqual(
            pn.summarise(rows)["rename"], {"runs": 2, "parsed": 1, "says_calc": 0, "x_y": 1, "refused": 1}
        )


class RunTest(unittest.TestCase):
    def test_run_reads_the_original_file_for_added_lines(self) -> None:
        def probe(project, task, *, model, max_tokens):
            draft = RENAME_KEEPS_XY if project.name == "smell_pkg" else "Action: done\nSummary: ok\n"
            action = "patch" if project.name == "smell_pkg" else "done"
            path = "pkg/mathy.py" if action == "patch" else ""
            return {"action": action, "path": path, "draft": draft}

        rows = pn.run("m", 1, 50, probe=probe)
        self.assertEqual([r["case"] for r in rows], list(pn.CASES))
        rename = rows[-1]
        self.assertTrue(rename["x_y"])


if __name__ == "__main__":
    unittest.main()
