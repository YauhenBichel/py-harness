"""Issue #89 scoring: every kit skill has a task, and the matrix counts right.

Rows are made up here; no model runs.
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _load():
    spec = importlib.util.spec_from_file_location(
        "py_harness_probe_skills", ROOT / "scripts" / "measure" / "probe_skills.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ps = _load()


class CoverageTest(unittest.TestCase):
    def test_every_kit_skill_has_a_task(self) -> None:
        self.assertEqual(ps.missing_tasks(ps.kit_skills()), [])

    def test_every_task_names_a_real_fixture(self) -> None:
        for name, (_task, fixture) in ps.TASKS.items():
            self.assertTrue((ps.FIXTURES / fixture).is_dir(), name)

    def test_every_kit_skill_has_an_action_line(self) -> None:
        for name in ps.kit_skills():
            text = (ps.SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(ps.intended_action(text), name)

    def test_kit_skills_reads_folders_with_a_skill_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b-skill").mkdir()
            (root / "b-skill" / "SKILL.md").write_text("Action: done\n", encoding="utf-8")
            (root / "notes").mkdir()
            self.assertEqual(ps.kit_skills(root), ["b-skill"])


class IntendedTest(unittest.TestCase):
    def test_first_action_line_wins(self) -> None:
        text = "Say what you do.\n\nAction: patch\nPath: pkg/a.py\nLater: Action: edit\nAction: edit\n"
        self.assertEqual(ps.intended_action(text), "patch")

    def test_action_inside_prose_is_not_a_line(self) -> None:
        self.assertEqual(ps.intended_action("Use an Action: edit block."), "")


class SummaryTest(unittest.TestCase):
    def _row(self, skill: str, action: object, intended: str = "edit") -> dict[str, object]:
        return {"skill": skill, "intended": intended, "action": action, "picked": True}

    def test_two_of_three_is_kept(self) -> None:
        rows = [self._row("a", "edit"), self._row("a", "edit"), self._row("a", None)]
        cell = ps.summarise(rows)["a"]
        self.assertEqual((cell["runs"], cell["match"]), (3, 2))
        self.assertEqual(cell["got"], ["edit", "edit", None])
        self.assertEqual(cell["verdict"], "keep")

    def test_one_of_three_is_shortened(self) -> None:
        rows = [self._row("b", "edit"), self._row("b", "done"), self._row("b", "read")]
        self.assertEqual(ps.summarise(rows)["b"]["verdict"], "shorten the Action block")


class RunTest(unittest.TestCase):
    def test_each_row_loads_its_skill_alone(self) -> None:
        calls = []

        def probe(project, task, *, model="m", skills=(), max_tokens=0, make=None):
            calls.append((task, tuple(skills), make is not None))
            loaded = ["write-algorithm", "write-tests"] if make else list(skills)
            return {"action": "edit", "path": "pkg/a.py", "seconds": 0.0, "skills": loaded}

        rows = ps.run(("write-algorithm",), "m", 2, 50, probe=probe)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0]["picked"])
        self.assertEqual(rows[0]["intended"], "edit")
        model_calls = [c for c in calls if not c[2]]
        self.assertEqual({c[1] for c in model_calls}, {("write-algorithm",)})


if __name__ == "__main__":
    unittest.main()
