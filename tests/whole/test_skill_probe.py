"""`skill_probe.probe` measures the loop's first turn without a model.

A fake `make` stands in for the weights, so these run on CI. They pin
what a research script relies on: the fixture is never written, the
temporary folder never reaches a result, a skill override is what the
model is shown, and the Ollama call is capped at `max_tokens`.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
FIXTURE = ROOT / "eval" / "fixtures" / "add_feature_pkg"


def _skill_probe():
    spec = importlib.util.spec_from_file_location(
        "py_harness_skill_probe", ROOT / "scripts" / "measure" / "skill_probe.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sp = _skill_probe()


def _fixture_state() -> dict[str, bytes]:
    return {
        str(p.relative_to(FIXTURE)): p.read_bytes()
        for p in sorted(FIXTURE.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


class ProbeTest(unittest.TestCase):
    def _probe(self, reply: str, **kwargs):
        seen: dict[str, str] = {}

        def make(engine, max_tokens, model, system, memory):
            def generate(prompt: str) -> str:
                seen["prompt"] = prompt
                return reply.replace("{root}", prompt.split("\n")[0])

            return generate

        return sp.probe(FIXTURE, kwargs.pop("task", "add a function multiply(a, b)"), make=make, **kwargs), seen

    def test_parses_the_first_action(self) -> None:
        row, _ = self._probe("Action: patch\nPath: pkg/mathy.py\nAppend:\n```python\ndef multiply(a: int, b: int) -> int:\n    return a * b\n```\n")
        self.assertEqual(row["action"], "patch")
        self.assertEqual(row["path"], "pkg/mathy.py")
        self.assertTrue(row["append"])
        self.assertEqual(row["fixture"], "add_feature_pkg")

    def test_no_action_is_none_not_a_crash(self) -> None:
        row, _ = self._probe("I would add a function.")
        self.assertIsNone(row["action"])
        self.assertEqual(row["path"], "")

    def test_fixture_is_not_written(self) -> None:
        before = _fixture_state()
        self._probe("Action: edit\nPath: pkg/new.py\n```python\nx = 1\n```\n")
        self.assertEqual(before, _fixture_state())

    def test_temporary_folder_is_scrubbed(self) -> None:
        captured: dict[str, str] = {}

        def make(engine, max_tokens, model, system, memory):
            def generate(prompt: str) -> str:
                return "\n".join(line for line in prompt.splitlines() if "skill-probe-" in line) or "none"

            return generate

        row = sp.probe(FIXTURE, "add a function multiply(a, b)", make=make)
        captured["draft"] = str(row["draft"])
        self.assertNotIn("skill-probe-", captured["draft"])

    def test_skill_override_is_what_the_model_sees(self) -> None:
        body = "---\nname: add-feature\ndescription: Probe override body.\n---\n\nAction: patch\nPath: {{module}}\nMARKER-OVERRIDE\n"
        _, seen = self._probe("Action: done", skills=("add-feature",), skill_overrides={"add-feature": body})
        self.assertIn("MARKER-OVERRIDE", seen["prompt"])

    def test_scrub_replaces_every_form(self) -> None:
        root = Path("/tmp/skill-probe-abc/project")
        self.assertEqual(sp.scrub(f"open {root}/pkg/a.py", root), "open <project>/pkg/a.py")


class CappedOllamaTest(unittest.TestCase):
    def test_caps_the_reply_and_keeps_the_context(self) -> None:
        backend = sp.CappedOllama("llama3.1:8b", "system", 123)
        body = backend.body([{"role": "user", "content": "hi"}])
        self.assertEqual(body["options"]["num_predict"], 123)
        self.assertEqual(body["options"]["num_ctx"], sp.CONTEXT_TOKENS)
        self.assertEqual(backend.timeout, sp.PROBE_TIMEOUT)


if __name__ == "__main__":
    unittest.main()
