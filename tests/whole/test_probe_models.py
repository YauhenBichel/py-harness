"""Issue #91 scoring: first Action, right file, and the verdict rule.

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
        "py_harness_probe_models", ROOT / "scripts" / "measure" / "probe_models.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # a dataclass looks its module up
    spec.loader.exec_module(module)
    return module


pm = _load()
CASES = {case.key: case for case in pm.CASES}


def row(**fields):
    base = {"model": "llama3.1:8b", "action": None, "path": "", "find": False, "append": False}
    return {**base, **fields}


class ActionTest(unittest.TestCase):
    def test_question_wants_done(self) -> None:
        self.assertTrue(pm.action_ok(CASES["question"], row(action="done")))
        self.assertFalse(pm.action_ok(CASES["question"], row(action="read", path="pkg/mathy.py")))

    def test_add_needs_an_append_block(self) -> None:
        self.assertTrue(pm.action_ok(CASES["add"], row(action="patch", append=True)))
        self.assertFalse(pm.action_ok(CASES["add"], row(action="patch")))
        self.assertFalse(pm.action_ok(CASES["add"], row(action="edit", append=True)))

    def test_rename_needs_a_find_block(self) -> None:
        self.assertTrue(pm.action_ok(CASES["rename"], row(action="patch", find=True)))
        self.assertFalse(pm.action_ok(CASES["rename"], row(action="patch", append=True)))

    def test_no_action_scores_zero(self) -> None:
        for case in pm.CASES:
            self.assertFalse(pm.action_ok(case, row()))


class FileTest(unittest.TestCase):
    def test_exact_file(self) -> None:
        self.assertTrue(pm.file_ok(CASES["add"], row(path="pkg/mathy.py")))
        self.assertTrue(pm.file_ok(CASES["add"], row(path="<project>/pkg/mathy.py")))
        self.assertFalse(pm.file_ok(CASES["add"], row(path="tests/test_mathy.py")))

    def test_folder_takes_a_module_not_a_test(self) -> None:
        self.assertTrue(pm.file_ok(CASES["http"], row(path="pkg/http_client.py")))
        self.assertFalse(pm.file_ok(CASES["http"], row(path="pkg/test_http.py")))
        self.assertFalse(pm.file_ok(CASES["search"], row(path="search.py")))

    def test_question_names_no_file(self) -> None:
        self.assertTrue(pm.file_ok(CASES["question"], row(action="done")))
        self.assertFalse(pm.file_ok(CASES["question"], row(path="pkg/mathy.py")))


class VerdictTest(unittest.TestCase):
    def _rows(self, wins: dict[str, tuple[bool, bool]]):
        out = []
        for model, (action, file) in wins.items():
            out.append({"case": "add", "model": model, "action_ok": action, "file_ok": file})
        return out

    def test_challenger_must_win_both(self) -> None:
        cells = pm.table(self._rows({"llama3.1:8b": (False, False), "qwen2.5-coder:7b": (True, True)}))
        self.assertIn("qwen2.5-coder:7b wins", pm.verdict(cells, "qwen2.5-coder:7b"))

    def test_action_alone_keeps_the_baseline(self) -> None:
        rows = [
            {"case": "add", "model": "llama3.1:8b", "action_ok": False, "file_ok": True},
            {"case": "http", "model": "llama3.1:8b", "action_ok": True, "file_ok": True},
            {"case": "add", "model": "qwen2.5-coder:7b", "action_ok": True, "file_ok": False},
            {"case": "http", "model": "qwen2.5-coder:7b", "action_ok": True, "file_ok": False},
        ]
        self.assertEqual(pm.verdict(pm.table(rows), "qwen2.5-coder:7b"), "keep llama3.1:8b")

    def test_tie_keeps_the_baseline(self) -> None:
        cells = pm.table(self._rows({"llama3.1:8b": (True, True), "qwen2.5-coder:7b": (True, True)}))
        self.assertEqual(pm.verdict(cells, "qwen2.5-coder:7b"), "keep llama3.1:8b")

    def test_table_counts_repeats(self) -> None:
        rows = [{"case": "add", "model": "m", "action_ok": ok, "file_ok": True} for ok in (True, False, True)]
        self.assertEqual(pm.table(rows)["add"]["m"], {"runs": 3, "action": 2, "both": 2})


class RunTest(unittest.TestCase):
    def test_run_uses_the_probe_for_every_case_model_and_repeat(self) -> None:
        calls = []

        def probe(project, task, *, model, max_tokens):
            calls.append((project.name, task, model))
            return row(model=model, task=task, action="done", seconds=0.0)

        rows = pm.run(("a", "b"), 2, 50, probe=probe)
        self.assertEqual(len(rows), len(pm.CASES) * 2 * 2)
        self.assertIn(("smell_pkg", CASES["rename"].task, "b"), calls)
        self.assertTrue(all("action_ok" in r and "file_ok" in r for r in rows))


if __name__ == "__main__":
    unittest.main()
